"""Exercise the Tkinter controls with a clock that can jump forward."""

from collections import Counter
import json
import csv
from datetime import date, datetime, timedelta
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk

from history import StudyHistory, StudySession
from main import FocusTimeApp
from pomodoro import PomodoroCycle
from preferences import Preferences
from tests.test_pomodoro import FakeClock
from tests.test_sleep import FakeClocks
import ui

REAL_PLAY_ALERT = ui.play_alert


class AppTestCase(unittest.TestCase):
    """Open a hidden FocusTime window with a fake clock and temporary files."""

    def setUp(self):
        try:
            self.root = ctk.CTk()
        except tk.TclError as error:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail(f"Tk window required in CI: {error}")
            self.skipTest(f"Tk window unavailable: {error}")
        self.root.withdraw()
        # Keep the test run quiet: record alert sounds instead of playing them.
        sound = patch("ui.play_alert")
        self.play_alert = sound.start()
        self.addCleanup(sound.stop)
        self.clock = FakeClock()
        cycle = PomodoroCycle(clock=self.clock, study_minutes=1,
                              short_break_minutes=2, long_break_minutes=3)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.history = StudyHistory(Path(folder.name) / "history")
        self.settings_file = Path(folder.name) / "preferences.json"
        self.app = FocusTimeApp(self.root, cycle, self.history, self.settings_file)
        self.addCleanup(self.app.close)

    def wait_for_refresh(self):
        # Let Tk process events until the scheduled refresh has run.
        done = tk.BooleanVar(self.root, value=False)
        self.root.after(130, done.set, True)
        self.root.wait_variable(done)

    def give_keyboard_focus(self, widget=None):
        """Show the window and wait until the desktop gives it keyboard focus.

        Tk drops key events while its window has no keyboard focus, and a
        desktop can refuse or delay focus, for example while you type in
        another window. Then the test is skipped locally, but fails in CI.
        """
        self.wait_for_focus((widget or self.root).focus_force)

    def focus_control(self, control):
        """Give keyboard focus to the exact Tk window that the Tab key stops on.

        Buttons, switches and dropdowns take focus on their own frame, where
        FocusTime binds their keys. CustomTkinter's focus_set() and
        focus_force() would pick a label inside them instead.
        """
        def request_focus():
            # Only ask the desktop when the window has lost the focus: asking
            # again and again can make it refuse for a while.
            if self.root.focus_get() is None:
                tk.Misc.focus_force(control)
            else:
                tk.Misc.focus_set(control)
        self.wait_for_focus(request_focus, control)

    def wait_for_focus(self, request_focus, expected=None):
        """Ask for focus until the window (or the expected widget) has it."""
        self.show_window()

        def has_focus():
            focused = self.root.focus_get()
            if focused is not None and (expected is None or focused is expected):
                return True
            request_focus()
            return False

        request_focus()
        self.wait_until(has_focus, "The test window did not get keyboard focus from the desktop.")

    def show_window(self):
        """Show the window and wait until the desktop has put it on the screen."""
        # Only show a hidden or minimised window: on Windows, deiconify() on a
        # window that is already shown moves the focus to the window itself.
        if self.root.state() in ("withdrawn", "iconic"):
            self.root.deiconify()
        self.wait_until(self.root.winfo_viewable, "The desktop did not show the test window.")

    def wait_until(self, ready, message):
        """Let Tk run until ready() is true, for up to 2 seconds.

        If it never is, the desktop is in the way, for example while you use
        another window: skip the test locally, but fail on GitHub Actions so
        that window tests can't silently stop running.
        """
        deadline = time.perf_counter() + 2
        while True:
            self.root.update()
            if ready():
                return
            if time.perf_counter() > deadline:
                break
            time.sleep(0.02)
        if os.environ.get("GITHUB_ACTIONS") == "true":
            self.fail(message)
        self.skipTest(message)

    def send_key(self, sequence):
        """Press a key in the focused widget, the way a person would."""
        focused = self.root.focus_get()
        if focused is None:
            # The desktop took the focus away: give it back to the same widget.
            focused = self.root.focus_lastfor()
            self.focus_control(focused)
        # No update() between the focus check and the key, so the focus
        # can't change in between.
        focused.event_generate(sequence)
        self.root.update()

    def tab_stops(self):
        """The controls that the Tab key visits on the page shown, in order."""
        self.show_window()
        stops, widget = [], self.root
        while True:
            widget = widget.tk_focusNext()
            if widget is None or widget is self.root or widget in stops:
                break
            stops.append(widget)
        # The sidebar alone has four, so an empty list means Tab found nothing.
        self.assertGreaterEqual(len(stops), 4, "the Tab key found no controls")
        return stops


class TestFocusTimeApp(AppTestCase):
    def test_study_controls_and_single_scheduled_callback(self):
        app = self.app
        self.assertEqual(app.countdown.cget("text"), "01:00")
        self.assertEqual(app.pause_button.cget("state"), "disabled")
        self.assertEqual(app.resume_button.cget("state"), "disabled")
        app.start_button.invoke()
        self.assertEqual(app.status.cget("text"), "Enter a subject name.")
        app.subject.set("Python")
        scheduled = app.update_id
        callbacks = self.root.tk.call("after", "info")
        app.start_button.invoke()
        self.assertEqual(app.start_button.cget("state"), "disabled")
        self.clock.advance(10)
        app.start_button.invoke()
        app.pause_button.invoke()
        self.assertEqual(app.resume_button.cget("state"), "normal")
        self.assertEqual(app.countdown.cget("text"), "00:50")
        self.clock.advance(100)
        app.refresh()
        self.assertEqual(app.countdown.cget("text"), "00:50")
        app.resume_button.invoke()
        app.resume_button.invoke()
        self.assertEqual(app.update_id, scheduled)
        self.assertEqual(self.root.tk.call("after", "info"), callbacks)
        self.clock.advance(5)
        self.wait_for_refresh()
        self.assertEqual(app.countdown.cget("text"), "00:45")
        self.assertAlmostEqual(app.progress.fraction, 0.25)
        app.reset_button.invoke()
        self.assertEqual(app.countdown.cget("text"), "01:00")
        self.assertEqual(app.cycle.completed_in_cycle, 0)
        self.assertEqual(self.history.load(), [])

    def test_scheduled_refresh_offers_breaks_and_counts_each_study_once(self):
        app = self.app
        app.subject.set("Maths")
        for number in range(1, 5):
            app.start_button.invoke()
            self.clock.advance(60)
            self.wait_for_refresh()
            self.assertEqual(app.cycle_label.cget("text"),
                             f"{number} of 4 study sessions complete")
            app.refresh()
            self.assertEqual(app.cycle.completed_in_cycle, number)
            self.assertEqual(app.start_button.cget("text"), "Start break")
            if number == 1:
                self.assertEqual(app.countdown.cget("text"), "02:00")
                app.start_button.invoke()
                self.assertEqual(app.mode_label.cget("text"), "Short break")
                self.clock.advance(10)
                app.reset_button.invoke()
                self.assertEqual(app.countdown.cget("text"), "02:00")
                app.start_button.invoke()
                self.clock.advance(120)
                self.wait_for_refresh()
                self.assertEqual(app.cycle.completed_in_cycle, 1)
            elif number < 4:
                app.skip_button.invoke()

        self.assertEqual(app.countdown.cget("text"), "03:00")
        app.start_button.invoke()
        self.assertEqual(app.mode_label.cget("text"), "Long break")
        self.clock.advance(180)
        self.wait_for_refresh()
        self.assertEqual(app.mode_label.cget("text"), "Study")
        self.assertEqual(app.cycle.completed_in_cycle, 0)
        self.assertEqual(self.history.load(), [StudySession("Maths", 1, date.today())] * 4)

    def test_apply_validates_durations_and_updates_countdown(self):
        app = self.app
        entry = app.duration_entries[0]
        entry.delete(0, "end")
        entry.insert(0, "0")
        app.apply_button.invoke()
        self.assertIn("greater than zero", app.settings_status.cget("text"))
        self.assertEqual(app.countdown.cget("text"), "01:00")
        entry.delete(0, "end")
        entry.insert(0, "10")
        app.apply_button.invoke()
        self.assertEqual(app.countdown.cget("text"), "10:00")
        app.subject.set("Maths")
        app.start_button.invoke()
        self.assertEqual(app.apply_button.cget("state"), "disabled")

    def test_close_cancels_scheduled_refresh(self):
        scheduled = self.app.update_id
        self.app.close()
        self.assertNotIn(scheduled, self.root.tk.call("after", "info"))

    def test_visible_actions_follow_the_current_timer_state(self):
        app = self.app
        controls = (app.start_button, app.pause_button, app.resume_button, app.reset_button, app.skip_button)

        def visible():
            return [widget.cget("text") for widget in controls if widget.winfo_manager()]

        self.assertEqual(visible(), ["Start study"])
        app.subject.set("Maths")
        app.start_button.invoke()
        self.assertEqual(visible(), ["Pause", "Reset"])
        app.pause_button.invoke()
        self.assertEqual(visible(), ["Resume", "Reset"])
        app.resume_button.invoke()
        self.clock.advance(60)
        app.refresh()
        self.assertEqual(visible(), ["Start break", "Skip break"])
        app.start_button.invoke()
        self.assertEqual(visible(), ["Pause", "Reset", "Skip break"])
        app.skip_button.invoke()
        self.assertEqual(visible(), ["Start study"])

    def test_timer_link_tracks_session_and_break_while_browsing(self):
        app = self.app
        app.show_page("History")
        self.assertFalse(app.timer_link.winfo_manager())
        app.show_page("Dashboard")
        app.subject.set("Maths")
        app.start_button.invoke()
        app.show_page("Analytics")
        self.assertTrue(app.timer_link.winfo_manager())
        self.clock.advance(20)
        self.wait_for_refresh()
        self.assertIn("00:40", app.timer_link.cget("text"))
        app.timer_link.invoke()
        self.assertEqual(app.current_page, "Dashboard")
        self.assertFalse(app.timer_link.winfo_manager())
        app.pause_button.invoke()
        app.show_page("Settings")
        self.assertIn("Paused study", app.timer_link.cget("text"))
        app.timer_link.invoke()
        app.resume_button.invoke()
        app.show_page("History")
        self.clock.advance(40)
        self.wait_for_refresh()
        self.assertIn("Short break suggested", app.timer_link.cget("text"))
        self.assertEqual(len(self.history.load()), 1)

    def test_jump_to_current_period_preserves_subject_and_inactive_period(self):
        self.history.save("a", StudySession("Maths", 12, date.today()))
        self.app.reload_history()
        view = self.app.analytics
        view.filter.set("Subject · Maths")
        view.previous.invoke()
        prior_day = view.day
        view.set_mode("Monthly")
        view.previous.invoke()
        self.assertEqual(view.current_period.cget("text"), "This month")
        view.current_period.invoke()
        self.assertEqual(view.month, date.today().replace(day=1))
        self.assertEqual(view.day, prior_day)
        view.set_mode("Daily")
        view.current_period.invoke()
        self.assertEqual(view.day, date.today())
        self.assertEqual(view.filter.get(), "Subject · Maths")
        self.assertIn("12 min", view.summary.cget("text"))

    def test_recent_subject_reuses_full_name_and_preserves_an_active_session(self):
        name = "International Business and Economics"
        self.history.save("one", StudySession(name, 25, date.today()))
        self.history.save("two", StudySession(name, 15, date.today()))
        self.app.reload_history()
        self.assertEqual(len(self.app.recent_subjects.buttons), 1)
        choice = self.app.recent_subjects.buttons[0]
        choice.invoke()
        self.assertEqual(self.app.subject.get(), name)
        self.assertEqual(self.app.cycle.phase, "ready")
        self.app.subject.set("Maths")
        self.app.start_button.invoke()
        choice.invoke()
        self.assertEqual(self.app.subject.get(), "Maths")
        self.assertEqual(choice.cget("state"), "disabled")
        self.app.reset_button.invoke()
        self.assertEqual(choice.cget("state"), "normal")

    def test_analytics_updates_after_session_and_filters_both_charts(self):
        self.app.subject.set("Maths")
        self.app.start_button.invoke()
        self.clock.advance(60)
        self.wait_for_refresh()
        view = self.app.analytics
        self.assertEqual(view.trend.bars[-1][1], 1)
        self.history.save("another", StudySession("Python", 15, date.today()))
        self.history.save("prior", StudySession("Maths", 20, date.today() - timedelta(days=1)))
        self.app.reload_history()
        self.assertEqual(view.trend.bars[-1][1], 16)
        self.assertEqual(view.comparison.bars, [("Python", 15), ("Maths", 1)])
        view.filter.set("Subject · Python")
        view.select_subject("Subject · Python")
        self.assertEqual(view.trend.bars[-1][1], 15)
        self.assertEqual(view.comparison.bars, [("Python", 15)])
        view.previous.invoke()
        self.assertEqual(view.trend.bars[-1][1], 0)
        view.next.invoke()
        self.assertEqual(view.trend.bars[-1][1], 15)
        view.set_mode("Monthly")
        self.assertEqual(view.trend.bars[-1][1], 15)
        self.assertEqual(view.next.cget("state"), "disabled")
        view.previous.invoke()
        self.assertEqual(view.trend.bars[-1][1], 0)
        view.period_entry.delete(0, "end")
        view.period_entry.insert(0, "invalid")
        view.select_period()
        self.assertIn("YYYY-MM", view.error.cget("text"))
        view.period_entry.delete(0, "end")
        view.period_entry.insert(0, date.today().isoformat()[:7])
        view.select_period()
        self.assertEqual(view.trend.bars[-1][1], 15)

    def test_session_completion_preserves_the_analytics_date_being_edited(self):
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        app.show_page("Analytics")
        view = app.analytics
        initial_day = view.day
        prior_day = initial_day - timedelta(days=1)
        view.period_entry.delete(0, "end")
        view.period_entry.insert(0, prior_day.isoformat())

        self.clock.advance(60)
        self.wait_for_refresh()

        self.assertEqual(view.day, initial_day)
        self.assertEqual(view.trend.bars[-1][1], 1)
        self.assertEqual(view.period_entry.get(), prior_day.isoformat())
        view.select_period()
        self.assertEqual(view.day, prior_day)
        self.assertEqual(view.trend.bars[-1][1], 0)

    def test_session_completion_preserves_a_partial_month_filter(self):
        current_day = date(2024, 3, 15)
        previous_session = StudySession("Python", 25, date(2024, 2, 29))
        completed_session = StudySession("Maths", 1, current_day)

        class CalendarDate(date):
            @classmethod
            def today(cls):
                return current_day

        self.history.save("previous", previous_session)
        app = self.app
        view = app.analytics
        with patch("main.date", CalendarDate), patch("analytics.date", CalendarDate):
            app.reload_history()
            app.subject.set("Maths")
            app.start_button.invoke()
            app.show_page("Analytics")
            view.set_mode("Monthly")
            self.assertEqual(view.period_entry.get(), "2024-03")
            self.assertEqual(view.trend.bars[-1][1], 0)
            self.assertEqual(view.comparison.bars, [])

            view.period_entry.delete(0, "end")
            view.period_entry.insert(0, "2024-0")
            self.clock.advance(60)
            self.wait_for_refresh()

            self.assertEqual(view.period_entry.get(), "2024-0")
            self.assertEqual(view.trend.bars[-1][1], 1)
            self.assertEqual(view.comparison.bars, [("Maths", 1)])

            view.period_entry.insert("end", "2")
            view.select_period()
            self.assertEqual(view.month, date(2024, 2, 1))
            self.assertEqual(view.trend.bars[-1][1], 25)
            self.assertEqual(view.comparison.bars, [("Python", 25)])

            self.wait_for_refresh()
            self.assertCountEqual(self.history.load(), [previous_session, completed_session])

    def test_month_rollover_preserves_draft_and_updates_analytics_totals(self):
        current_day = date(2024, 2, 29)

        class CalendarDate(date):
            @classmethod
            def today(cls):
                return current_day

        self.history.save("jan", StudySession("Maths", 7, date(2024, 1, 31)))
        self.history.save("feb", StudySession("Maths", 20, current_day))
        self.history.save("mar", StudySession("Maths", 15, date(2024, 3, 1)))
        self.history.save("future", StudySession("Maths", 40, date(2024, 3, 2)))
        app = self.app
        view = app.analytics
        app.show_page("Analytics")

        with patch("main.date", CalendarDate), patch("analytics.date", CalendarDate):
            app.reload_history()
            view.set_mode("Monthly")
            self.assertEqual(view.period_entry.get(), "2024-02")
            self.assertEqual(view.comparison.bars, [("Maths", 20)])
            view.period_entry.delete(0, "end")
            view.period_entry.insert(0, "2024-01")

            current_day = date(2024, 3, 1)
            self.wait_for_refresh()

            self.assertEqual(view.day, current_day)
            self.assertEqual(view.month, current_day)
            self.assertEqual(view.comparison.bars, [("Maths", 15)])
            self.assertEqual([minutes for _, minutes in view.trend.bars[-3:]], [7, 20, 15])
            self.assertEqual(view.period_entry.get(), "2024-01")
            view.select_period()
            self.assertEqual(view.month, date(2024, 1, 1))
            self.assertEqual(view.comparison.bars, [("Maths", 7)])

    def test_study_time_across_subjects_in_history_analytics_and_export(self):
        class CalendarDate(date):
            @classmethod
            def today(cls):
                return date(2026, 12, 8)

        app = self.app
        view = app.analytics
        today = CalendarDate.today()
        samples = [("Maths", 25), ("Python", 15), ("Biology", 40), ("Maths", 10)]

        with patch("main.date", CalendarDate), patch("analytics.date", CalendarDate):
            app.reload_history()
            for subject, minutes in samples:
                field = app.duration_entries[0]
                field.delete(0, "end")
                field.insert(0, str(minutes))
                app.apply_button.invoke()
                app.subject.set(subject)
                app.start_button.invoke()
                self.assertEqual(app.cycle.phase, "studying")
                if minutes == 25:
                    self.clock.advance(60)
                    app.pause_button.invoke()
                    self.clock.advance(120)
                    self.wait_for_refresh()
                    self.assertEqual(app.cycle.display(), "24:00")
                    self.assertEqual(self.history.load(), [])
                    app.resume_button.invoke()
                    self.clock.advance(24 * 60)
                else:
                    self.clock.advance(minutes * 60)
                self.wait_for_refresh()
                self.assertEqual(app.cycle.phase, "break_suggested")
                if subject == "Python":
                    app.start_button.invoke()
                    self.assertEqual(app.cycle.phase, "on_break")
                    self.clock.advance(app.cycle.short_break_minutes * 60)
                    self.wait_for_refresh()
                else:
                    app.skip_button.invoke()
                self.assertEqual(app.cycle.phase, "ready")

            app.subject.set("Chemistry")
            app.start_button.invoke()
            self.assertEqual(app.cycle.phase, "studying")
            self.clock.advance(120)
            with patch("main.messagebox.askyesno", return_value=True):
                app.reset_button.invoke()
            saved = StudyHistory(self.history.folder).load()
            self.assertEqual(
                Counter((row.subject, row.minutes, row.completed_on) for row in saved),
                Counter((subject, minutes, today) for subject, minutes in samples),
            )
            self.assertEqual(app.daily_goal_card.time.cget("text"), "1h 30m")
            self.assertIn("4 sessions", app.daily_goal_card.sessions.cget("text"))

            self.history.save("earlier-maths", StudySession("Maths", 20, date(2026, 12, 7)))
            self.history.save("november-python", StudySession("Python", 30, date(2026, 11, 30)))
            app.reload_history()
            for mode, totals in (
                ("Daily", {"Biology": 40, "Maths": 35, "Python": 15}),
                ("Monthly", {"Maths": 55, "Biology": 40, "Python": 15}),
            ):
                view.set_mode(mode)
                self.assertEqual(dict(view.comparison.bars), totals)
                self.assertEqual(view.trend.bars[-1][1], sum(totals.values()))
                for label, subject in view.subject_options.items():
                    if subject is None:
                        continue
                    view.filter.set(label)
                    view.select_subject(label)
                    self.assertEqual(view.comparison.bars, [(subject, totals[subject])])
                    self.assertEqual(view.trend.bars[-1][1], totals[subject])
                view.filter.set("All Subjects")
                view.select_subject("All Subjects")

            view.previous.invoke()
            self.assertEqual(view.comparison.bars, [("Python", 30)])
            output = self.settings_file.with_name("export.csv")
            with patch("main.filedialog.asksaveasfilename", return_value=str(output)):
                app.export_history()
            with output.open(encoding="utf-8-sig", newline="") as stream:
                exported = list(csv.DictReader(stream))
            self.assertEqual(len(exported), 6)
            self.assertEqual(sum(int(row["Minutes"]) for row in exported), 140)
            self.assertEqual(exported[0], {"Date": "2026-11-30", "Subject": "Python", "Minutes": "30"})

    def test_dashboard_history_and_goal_use_the_saved_sessions(self):
        self.history.save("today", StudySession("Maths", 30, date.today()))
        self.history.save("old", StudySession("Python", 15, date(2025, 1, 1)))
        self.app.reload_history()
        self.assertEqual(self.app.daily_goal_card.time.cget("text"), "30 min")
        self.assertEqual(self.app.daily_goal_card.sessions.cget("text"), "1 session completed today")
        self.assertEqual(self.app.history_view.total.cget("text"), "45 min")
        self.assertEqual(self.app.history_view.entries[0][1].cget("text"), "Maths")
        self.app.goal_entry.delete(0, "end")
        self.app.goal_entry.insert(0, "60")
        self.app.goal_button.invoke()
        self.assertAlmostEqual(self.app.daily_goal_card.progress.get(), 0.5)
        self.app.set_theme("Light")
        preferences, error = Preferences.load(self.settings_file)
        self.assertFalse(error)
        self.assertEqual((preferences.theme, preferences.daily_goal), ("Light", 60))

    def test_weekly_target_persists_and_tracks_progress(self):
        self.history.save("one", StudySession("Art", 30, date.today()))
        self.app.reload_history()
        for value in ("60", "0"):
            self.app.weekly_entry.delete(0, "end")
            self.app.weekly_entry.insert(0, value)
            self.app.apply_weekly_goal()
            self.assertEqual(self.app.preferences.weekly_goal, 60)
        self.assertIn("50% of weekly goal", self.app.progress_stats.tiles["week"][1].cget("text"))
        self.assertEqual(json.loads(self.settings_file.read_text())["weekly_goal"], 60)

    def test_invalid_daily_goal_keeps_the_previous_goal(self):
        self.app.goal_entry.delete(0, "end")
        self.app.goal_entry.insert(0, "-5")
        self.app.goal_button.invoke()
        self.assertEqual(self.app.preferences.daily_goal, 90)
        self.assertIn("positive", self.app.goal_status.cget("text"))

    def test_timer_tick_does_not_render_charts_and_theme_change_does(self):
        analytics = self.app.analytics
        dark = analytics.trend.figure.get_facecolor()
        with patch.object(analytics, "render", wraps=analytics.render) as render:
            self.wait_for_refresh()
            render.assert_not_called()
            self.app.set_theme("Light")
            render.assert_called_once()
        self.assertNotEqual(analytics.trend.figure.get_facecolor(), dark)

    def test_scaling_does_not_restore_hidden_pages(self):
        self.app.show_page("Settings")
        self.app.show_page("Dashboard")
        try:
            ctk.set_widget_scaling(1.25)
            self.root.update()
            visible = [name for name, page in self.app.pages.items() if page.winfo_manager()]
            self.assertEqual(visible, ["Dashboard"])
        finally:
            ctk.set_widget_scaling(1.0)


class TestFocusTimeFeatures(AppTestCase):
    """Alerts, automatic starts, shortcuts and the dashboard and history tools."""

    def finish_study(self, subject="Maths"):
        self.app.subject.set(subject)
        self.app.start_button.invoke()
        self.clock.advance(60)
        self.app.refresh()

    def test_finished_countdowns_alert_and_can_start_the_next_one(self):
        app = self.app
        self.finish_study()
        self.assertEqual(self.play_alert.call_count, 1)
        self.assertEqual(app.cycle.phase, "break_suggested")
        app.skip_button.invoke()
        for name in ("auto_start_breaks", "auto_start_study", "sound"):
            app.behaviour_switches[name].toggle()
        self.finish_study()
        self.assertEqual((app.cycle.phase, app.cycle.timer_state), ("on_break", "running"))
        self.assertEqual(self.play_alert.call_count, 1)
        self.clock.advance(120)
        app.refresh()
        self.assertEqual((app.cycle.phase, app.cycle.timer_state), ("studying", "running"))
        self.assertEqual(app.cycle.subject, "Maths")
        saved, error = Preferences.load(self.settings_file)
        self.assertFalse(error)
        self.assertEqual((saved.sound, saved.auto_start_breaks, saved.auto_start_study),
                         (False, True, True))

    def test_skipping_a_break_does_not_alert_or_auto_start_study(self):
        self.app.behaviour_switches["auto_start_study"].toggle()
        self.finish_study()
        self.app.start_button.invoke()
        self.app.skip_button.invoke()
        self.assertEqual(self.app.cycle.phase, "ready")
        self.assertEqual(self.play_alert.call_count, 1)

    def test_window_title_ring_and_cycle_follow_the_countdown(self):
        app = self.app
        self.assertEqual(self.root.title(), "FocusTime")
        app.subject.set("Maths")
        app.start_button.invoke()
        self.clock.advance(15)
        app.refresh()
        self.assertEqual(self.root.title(), "00:45 · Study — FocusTime")
        self.assertEqual(app.segments[0].cget("fg_color"), ui.SELECTED)
        app.pause_button.invoke()
        self.assertEqual(self.root.title(), "00:45 · Paused — FocusTime")
        self.assertEqual(app.progress.ink, ui.ACCENT)
        app.resume_button.invoke()
        self.clock.advance(45)
        app.refresh()
        self.assertEqual(self.root.title(), "Short break suggested — FocusTime")
        self.assertEqual(app.progress.ink, ui.BREAK)
        self.assertEqual(app.mode_label.cget("fg_color"), ui.BREAK_SOFT)
        self.assertEqual(app.segments[0].cget("text"), "✓")
        app.skip_button.invoke()
        self.assertEqual(app.progress.ink, ui.ACCENT)

    def test_keyboard_shortcuts_control_the_timer_but_not_while_typing(self):
        app = self.app
        app.subject.set("Maths")
        typing = SimpleNamespace(widget=app.subject_entry._entry)
        self.assertIsNone(app.press_primary(typing))
        self.assertEqual(app.cycle.phase, "ready")
        elsewhere = SimpleNamespace(widget=self.root)
        self.assertEqual(app.press_primary(elsewhere), "break")
        self.assertEqual(app.cycle.timer_state, "running")
        app.press_primary(elsewhere)
        self.assertEqual(app.cycle.timer_state, "paused")
        app.press_primary(elsewhere)
        self.assertEqual(app.cycle.timer_state, "running")
        self.assertFalse(app.press(app.skip_button))
        self.assertTrue(app.press(app.reset_button))
        self.assertEqual(app.cycle.phase, "ready")
        for number in range(1, 5):
            self.assertTrue(self.root.bind(f"<Control-Key-{number}>"))
        self.assertTrue(self.root.bind("<Control-r>"))
        self.assertTrue(self.root.bind("<Control-s>"))

    def test_shortcuts_focus_subject_and_confirm_lost_study(self):
        app = self.app
        app.cycle.set_durations(5, 2, 3)
        app.subject.set("Music theory")
        app.show_page("Settings")
        self.give_keyboard_focus()

        self.send_key("<Control-l>")
        self.assertEqual(app.current_page, "Dashboard")
        # Tk's own record of the window's focus does not depend on the desktop.
        self.assertIs(self.root.focus_lastfor(), app.subject_entry._entry)
        with patch("main.messagebox.askyesno", return_value=False) as confirm:
            self.send_key("<Control-r>")
            self.assertEqual(app.subject.get(), "Music theory")
            app.start_button.invoke()
            self.clock.advance(60)
            app.reset_button.invoke()
            self.assertEqual(app.cycle.phase, "ready")
            confirm.assert_not_called()

            app.start_button.invoke()
            self.clock.advance(61)
            app.pause_button.invoke()
            self.clock.advance(120)
            self.send_key("<Control-r>")
            confirm.assert_called_once()
            self.assertEqual(app.cycle.timer_state, "paused")
            confirm.return_value = True
            app.reset_button.invoke()
            self.assertEqual(confirm.call_count, 2)
            self.assertEqual(app.cycle.phase, "ready")
            self.assertEqual(self.history.load(), [])

    def test_shortcut_hints_follow_visible_controls(self):
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        hints = app.reset_button.master.grid_slaves(row=1)
        self.assertCountEqual([hint.cget("text") for hint in hints], ["Space", "Ctrl+R"])
        self.clock.advance(60)
        app.refresh()
        hints = app.skip_button.master.grid_slaves(row=1)
        self.assertCountEqual([hint.cget("text") for hint in hints], ["Space", "Ctrl+S"])

    def test_presets_fill_apply_and_lock_during_a_countdown(self):
        app = self.app
        deep_work = app.preset_buttons[(50, 10, 30)]
        deep_work.invoke()
        self.assertEqual(app.countdown.cget("text"), "50:00")
        self.assertEqual([field.get() for field in app.duration_entries], ["50", "10", "30"])
        self.assertEqual(deep_work.cget("fg_color"), ui.SELECTED)
        saved, _ = Preferences.load(self.settings_file)
        self.assertEqual((saved.study, saved.short_break, saved.long_break), (50, 10, 30))
        app.subject.set("Maths")
        app.start_button.invoke()
        self.assertEqual(app.preset_buttons[(25, 5, 15)].cget("state"), "disabled")

    def test_keyboard_focus_follows_timer_actions_in_the_window(self):
        app = self.app
        self.give_keyboard_focus(app.subject_entry)

        app.subject.set("Maths")
        self.send_key("<space>")
        self.assertEqual(app.subject.get().strip(), "Maths")
        self.assertIn(" ", app.subject.get())
        self.assertEqual(app.cycle.phase, "ready")
        self.send_key("<Return>")
        self.assertEqual(app.cycle.timer_state, "running")
        self.send_key("<space>")
        self.assertEqual(app.cycle.timer_state, "paused")
        self.send_key("<Return>")
        self.assertEqual(app.cycle.timer_state, "running")
        self.clock.advance(60)
        app.refresh()
        self.root.update()
        self.send_key("<Return>")
        self.assertEqual(app.cycle.phase, "on_break")
        tk.Misc.focus_set(app.skip_button)
        self.send_key("<Return>")
        self.assertEqual(app.cycle.phase, "ready")
        app.subject.set("")
        tk.Misc.focus_set(app.recent_subjects.buttons[0])
        self.send_key("<Return>")
        self.assertEqual(app.subject.get(), "Maths")
        self.send_key("<Return>")
        self.assertEqual(app.cycle.phase, "studying")

    def test_streak_reminder_only_until_first_session_today(self):
        today = date.today()
        self.history.save("prior", StudySession("Art", 20, today - timedelta(days=1)))
        self.app.reload_history()
        detail = self.app.progress_stats.tiles["streak"][1]
        self.assertIn("Study today to keep it", detail.cget("text"))
        self.history.save("now", StudySession("Art", 20, today))
        self.app.reload_history()
        self.assertNotIn("Study today", detail.cget("text"))

    def test_progress_tiles_show_streak_week_and_total(self):
        today = date.today()
        self.history.save("today", StudySession("Maths", 30, today))
        self.history.save("yesterday", StudySession("Python", 45, today - timedelta(days=1)))
        self.history.save("old", StudySession("Python", 15, today - timedelta(days=30)))
        self.app.reload_history()
        streak, best = self.app.progress_stats.tiles["streak"]
        self.assertEqual(streak.cget("text"), "2 days")
        self.assertEqual(best.cget("text"), "Best · 2 days")
        total, count = self.app.progress_stats.tiles["total"]
        self.assertEqual((total.cget("text"), count.cget("text")), ("1h 30m", "3 sessions"))

    def test_weekly_subject_filter_is_independent_of_analytics(self):
        for name, minutes in (("Art", 15), ("Art history", 30)):
            self.history.save(name, StudySession(name, minutes, date.today()))
        self.app.reload_history()
        view = self.app.history_view
        view.weekly_subject.set("Subject: Art")
        with patch("main.messagebox.showinfo") as info:
            view.report_button.invoke()
        self.assertIn("Art", info.call_args.args[0])
        self.assertNotIn("Weekly goal", info.call_args.args[1])
        self.assertIn("Week to date: 15 min", info.call_args.args[1])
        self.assertEqual(self.app.analytics.filter.get(), "All Subjects")

    def test_daily_backup_is_opt_in_and_preserves_first_snapshot(self):
        folder = self.history.folder.parent / "daily-backups"
        self.history.save("first", StudySession("Art", 15, date.today()))
        self.app.reload_history()
        self.assertFalse(folder.exists())
        self.app.behaviour_switches["daily_backup"].toggle()
        self.assertTrue(Preferences.load(self.settings_file)[0].daily_backup)
        path = next(folder.glob("*.json"))
        original = path.read_bytes()
        self.history.save("second", StudySession("Art", 30, date.today()))
        self.history.daily_snapshot(date.today())
        self.assertEqual(path.read_bytes(), original)
        tomorrow = date.today() + timedelta(days=1)
        self.app.check_daily_backup(tomorrow)
        self.assertEqual(len(list(folder.glob("*.json"))), 2)
        restored = StudyHistory(folder.parent / "restored")
        self.assertEqual(restored.restore(path), 1)

    def test_yearly_comparison_handles_leap_day(self):
        from analytics import yearly_report
        rows = [StudySession("Art", 20, date(2023, 2, 28)),
                StudySession("Art", 60, date(2023, 3, 1)),
                StudySession("Art", 25, date(2024, 2, 29))]
        report = yearly_report(iter(rows), date(2024, 2, 29))
        self.assertIn("20 min (change: +5 min)", report)
        self.assertNotIn("Prior year", yearly_report([], date.min))

    def test_yearly_streak_counts_distinct_days_inside_report_period(self):
        from analytics import yearly_report
        days = [date(2024, 12, 31), date(2025, 1, 2), date(2025, 1, 1),
                date(2025, 1, 2), date(2025, 1, 3)]
        rows = (StudySession("Art", 10, day) for day in days)
        self.assertIn("Longest streak: 2 days", yearly_report(rows, date(2025, 1, 2)))
        self.assertIn("Longest streak: 0 days", yearly_report([], date.min))

    def test_yearly_records_sum_sessions_and_break_ties_by_date(self):
        from analytics import yearly_report
        rows = [StudySession("Math", 25, date(2025, 1, 3))]
        rows.extend([StudySession("Art", 5, date(2025, 1, 2))] * 5)
        rows.extend([StudySession("Music", 1, date(2025, 1, 4))] * 4)
        report = yearly_report(rows, date(2025, 1, 4))
        self.assertIn("Best day: 2025-01-02 | 25 min", report)
        self.assertIn("Session milestones reached: 10\n", report)
        self.assertNotIn("milestones", yearly_report(rows[:-1], date(2025, 1, 4)))

    def test_yearly_export_previous_december(self):
        year = date.today().year - 1
        self.history.save("one", StudySession("Art", 25, date(year, 12, 31)))
        self.app.reload_history()
        view = self.app.history_view
        view.report_year.set(str(year))
        path = self.settings_file.parent / "prior.txt"
        with patch("main.filedialog.asksaveasfilename", return_value=str(path)) as save:
            view.export_year_button.invoke()
        self.assertEqual(save.call_args.kwargs["initialfile"], f"FocusTime-{year}.txt")
        self.assertIn(f"{year}-12 | 25 min | 1 | 1", path.read_text(encoding="utf8"))

    def test_yearly_export_includes_empty_months_and_excludes_outside_dates(self):
        from analytics import yearly_report

        rows = [StudySession("A", 10, day) for day in
                (date(2025, 12, 31), date(2026, 1, 2), date(2026, 1, 2), date(2026, 3, 5))]
        report = yearly_report(iter(rows), date(2026, 3, 4))
        self.assertIn("Sessions: 2 | Active days: 1", report)
        self.assertIn("2026-02 | 0 min | 0 | 0", report)
        path = self.settings_file.parent / "year.txt"
        self.history.save("one", StudySession("Art", 25, date.today()))
        with patch("main.filedialog.asksaveasfilename", return_value=str(path)):
            self.app.history_view.export_year_button.invoke()
        self.assertIn("Study time: 25 min", path.read_text(encoding="utf8"))

    def test_monthly_export_matches_dialog_and_protects_history(self):
        self.history.save("one", StudySession("Fran\u00e7ais", 20, date.today()))
        view = self.app.history_view
        with patch("main.messagebox.showinfo") as info:
            view.monthly_button.invoke()
        path = self.settings_file.parent / "month.txt"
        blocked = self.history.folder / "month.txt"
        with patch("main.filedialog.asksaveasfilename", side_effect=[str(path), str(blocked), ""]):
            for _ in range(3):
                view.export_month_button.invoke()
        self.assertEqual(path.read_text(encoding="utf-8").strip(), info.call_args.args[1])
        self.assertFalse(blocked.exists())

    def test_month_report_reads_latest_sessions(self):
        self.history.save("one", StudySession("Art", 25, date.today()))
        with patch("main.messagebox.showinfo") as info:
            self.app.history_view.monthly_button.invoke()
        self.assertIn("Art: 25 min", info.call_args.args[1])

    def test_calendar_png_uses_selected_month_and_subject(self):
        from PIL import Image

        self.history.save("one", StudySession("Art", 65, date(2024, 2, 29)))
        self.history.save("two", StudySession("Math", 10, date(2024, 2, 29)))
        self.app.reload_history()
        calendar = self.app.history_view.open_calendar()
        path = self.settings_file.parent / "calendar.png"
        try:
            calendar.subject.set("Subject: Math")
            calendar.render("2024-02")
            with patch("study_views.filedialog.asksaveasfilename", return_value=str(path)):
                calendar.export_png()
            with Image.open(path) as image:
                self.assertEqual(image.size, (1120, 920))
                self.assertEqual(image.getpixel((42 + 3 * 148 + 80, 194 + 4 * 110 + 20)), (234, 229, 255))
        finally:
            calendar.destroy()

    def test_calendar_shortcuts_skip_gaps_and_preserve_subject(self):
        from study_views import StudyCalendar

        calendar = StudyCalendar(self.root, [StudySession("Art", 20, date(2025, 10, 1))], date(2026, 1, 1))
        try:
            calendar.subject.set("Subject: Art")
            for key in ("<Prior>", "<Next>", "<Home>"):
                self.assertTrue(calendar.bind(key))
            for step, month in [(1, "2025-10"), (1, "2025-10"), (-1, "2026-01"),
                                (-1, "2026-01"), (1, "2025-10"), (0, "2026-01")]:
                self.assertEqual(calendar.shift_month(step), "break")
                self.assertEqual(calendar.month.get(), month)
                self.assertEqual(calendar.subject.get(), "Subject: Art")
        finally:
            calendar.destroy()

    def test_calendar_comparison_respects_subject_and_current_month_cutoff(self):
        from study_views import StudyCalendar

        rows = [StudySession("Art", 10, date(2025, 12, 3)),
                StudySession("Art", 60, date(2025, 12, 4)),
                StudySession("Math", 30, date(2025, 12, 2)),
                StudySession("Art", 20, date(2026, 1, 1))]
        calendar = StudyCalendar(self.root, rows, date(2026, 1, 3))
        try:
            self.assertIn("20 min less", calendar.comparison.cget("text"))
            calendar.subject.set("Subject: Art")
            calendar.render("2026-01")
            self.assertIn("10 min more", calendar.comparison.cget("text"))
        finally:
            calendar.destroy()

    def test_calendar_subject_is_exact_and_independent_of_history(self):
        for key, name in enumerate(("Art", "Art history", "All subjects")):
            self.history.save(str(key), StudySession(name, 10, date.today()))
        self.app.reload_history()
        view = self.app.history_view
        calendar = view.open_calendar()
        try:
            for choice, minutes in [("Subject: Art", 10), ("Subject: All subjects", 10), ("All subjects", 30)]:
                calendar.subject.set(choice)
                calendar.render(calendar.month.get())
                self.assertIn(f"{minutes} min", calendar.summary.cget("text"))
                self.assertEqual(view.query, "")
        finally:
            calendar.destroy()

    def test_study_calendar_sums_sessions_and_places_leap_day(self):
        for key in ("one", "two"):
            self.history.save(key, StudySession("Art", 20, date(2024, 2, 29)))
        self.app.reload_history()
        calendar = self.app.history_view.open_calendar()
        try:
            calendar.render("2024-02")
            self.assertEqual(len(calendar.cells), 29)
            self.assertEqual(calendar.cells[29].cget("text"), "29\n40")
            self.assertEqual(int(calendar.cells[29].grid_info()["column"]), 3)
            self.assertIn("40 min", calendar.summary.cget("text"))
        finally:
            calendar.destroy()

    def test_csv_diagnostics_report_line_and_field_without_private_data(self):
        path = self.settings_file.parent / "invalid.csv"
        for row, hint in [("bad,Private,3", "YYYY-MM-DD"), ("2001-01-01,Private,0", "minutes"),
                          ("2001-01-01,,5", "subject"), ("Private", "columns")]:
            path.write_text("Date,Subject,Minutes\n2001-01-01,Art,5\n" + row, encoding="utf8")
            with patch("main.filedialog.askopenfilename", return_value=str(path)), \
                    patch.object(self.app.history_view, "set_message") as message:
                self.app.restore_history()
            diagnostic = message.call_args.args[0]
            self.assertIn("CSV row 3", diagnostic)
            self.assertIn(hint, diagnostic)
            self.assertNotIn("Private", diagnostic)
            self.assertFalse(self.history.load())

    def test_csv_import_validates_before_writing_and_matches_repeated_rows(self):
        path = self.settings_file.parent / "data.csv"
        row = f'{date.today()},"Art, design",15\n'
        valid = "Date,Subject,Minutes\n" + row * 2
        path.write_text(valid + "bad,row,0", encoding="utf-8-sig")
        with patch("main.filedialog.askopenfilename", return_value=str(path)), \
                patch("main.messagebox.askyesno", return_value=True) as confirm:
            self.app.restore_history()
            confirm.assert_not_called()
            self.assertFalse(self.history.load())
            path.write_text(valid, encoding="utf-8-sig")
            self.app.restore_history()
            self.app.restore_history()
            self.assertIn("Already saved: 2", confirm.call_args.args[1])
            self.assertEqual([s.subject for s in self.history.load()], ["Art, design"] * 2)

    def test_restore_preview_can_cancel_before_writing(self):
        path = self.settings_file.parent / "backup.json"
        for key in ("one", "two"):
            self.history.save(key, StudySession("Art", 10, date.today()))
        self.history.backup(path)
        self.history.delete("two")
        with patch("main.filedialog.askopenfilename", return_value=str(path)), \
                patch("main.messagebox.askyesno", return_value=False) as confirm:
            self.app.restore_history()
        self.assertIn("New sessions: 1", confirm.call_args.args[1])
        self.assertIn("New study time: 10 min", confirm.call_args.args[1])
        self.assertIn(f"Dates: {date.today()} to {date.today()}", confirm.call_args.args[1])
        self.assertIn("Already saved: 1", confirm.call_args.args[1])
        self.assertFalse(self.history.record_path("two").exists())

    def test_history_tools_round_trip_and_report_saved_sessions(self):
        self.history.save("one", StudySession("Maths", 12, date.today()))
        self.app.show_page("History")
        view = self.app.history_view
        path = self.history.folder.parent / "backup.json"
        with patch("main.filedialog.asksaveasfilename", return_value=str(path)):
            view.backup_button.invoke()
        self.history.delete("one")
        with patch("main.filedialog.askopenfilename", return_value=str(path)), \
                patch("main.messagebox.askyesno", return_value=True):
            view.restore_button.invoke()
            view.restore_button.invoke()
        self.assertEqual(len(view.entries), 1)
        with patch("main.messagebox.showinfo") as info:
            view.report_button.invoke()
        self.assertIn("Week to date: 12 min", info.call_args.args[1])

    def test_export_cannot_replace_preferences_or_session_records(self):
        self.history.save("one", StudySession("Python", 20, date.today()))
        self.settings_file.write_text("{}")
        inside = self.history.folder / "saved.csv"
        inside.write_text("keep")
        for target in (self.settings_file, self.history.record_path("one"), inside):
            original = target.read_bytes()
            with self.subTest(target=target), patch("main.filedialog.asksaveasfilename", return_value=str(target)):
                self.app.export_history()
                self.assertEqual(target.read_bytes(), original)

    def test_conflicting_undo_keeps_earlier_removal_reachable(self):
        for name in ("One", "Two"):
            self.history.save(name, StudySession(name, 10, date.today()))
        self.app.reload_history()
        with patch("main.messagebox.askyesno", return_value=True):
            for name in ("One", "Two"):
                self.app.remove_session(next(s for s in self.app.sessions if s.subject == name))
        self.history.save("Two", StudySession("Replacement", 30, date.today()))
        self.app.undo_remove()
        self.assertEqual([s.subject for s in self.app.sessions], ["Replacement"])
        self.app.undo_remove()
        self.assertEqual({s.subject for s in self.app.sessions}, {"One", "Replacement"})
        self.assertEqual(self.app.removals[-1].subject, "Two")

    def test_undo_multiple_removals_in_reverse_order(self):
        for key in ("first", "second"):
            self.history.save(key, StudySession(key, 15, date.today()))
        self.app.reload_history()
        with patch("main.messagebox.askyesno", return_value=True):
            for key in ("first", "second"):
                self.app.remove_session(next(s for s in self.app.sessions if s.session_id == key))
        button = self.app.history_view.undo_button
        self.assertEqual(button.cget("text"), "Undo removal (2)")
        self.app.undo_remove()
        self.assertEqual(button.cget("text"), "Undo removal (1)")
        self.assertEqual([s.session_id for s in self.app.sessions], ["second"])
        self.app.undo_remove()
        self.assertEqual({s.session_id for s in self.app.sessions}, {"first", "second"})
        self.assertFalse(self.app.removals)

    def test_undo_removal_preserves_id_and_never_replaces_a_record(self):
        original = StudySession("Maths", 30, date.today())
        self.history.save("one", original)
        self.app.reload_history()
        with patch("main.messagebox.askyesno", return_value=True):
            self.app.remove_session(self.app.sessions[0])
        other = StudySession("Art", 5, date.today())
        self.history.save("one", other)
        self.app.history_view.undo_button.invoke()
        self.assertEqual(self.history.load(), [other])
        self.history.delete("one")
        self.app.history_view.undo_button.invoke()
        self.app.undo_remove()
        self.assertEqual(self.app.sessions, [original])
        self.assertEqual(self.app.sessions[0].session_id, "one")

    def test_remove_preserves_a_changed_session_and_refreshes_history(self):
        today = date.today()
        self.history.save("one", StudySession("Maths", 10, today))
        self.app.reload_history()
        old = self.app.sessions[0]
        updated = StudySession("Python", 30, today)
        self.history.save("one", updated)
        with patch("main.messagebox.askyesno", return_value=True):
            self.app.remove_session(old)
        self.assertEqual(self.history.load(), [updated])
        self.assertEqual(self.app.sessions, [updated])

    def test_filtered_csv_includes_every_matching_page(self):
        for key in range(3):
            self.history.save(str(key), StudySession("Art", 10, date.today()))
        self.history.save("extra", StudySession("Music", 10, date.today()))
        self.app.reload_history()
        view = self.app.history_view
        view.PAGE_SIZE = 1
        view.search.insert(0, "Art")
        target = self.settings_file.parent / "matches.csv"
        with patch("main.filedialog.asksaveasfilename", return_value=str(target)):
            view.export_matches.invoke()
        with target.open(encoding="utf-8-sig") as stream:
            self.assertEqual([row["Subject"] for row in csv.DictReader(stream)], ["Art"] * 3)

    def test_edit_session_validates_and_preserves_identity(self):
        self.history.save("one", StudySession("Art", 10, date.today()))
        self.app.reload_history()
        old = self.app.sessions[0]
        for fields in [(" ", "10", "2024-01-01"), ("Art", "0", "2024-01-01"),
                       ("Art", "30", "2024-02-30"), ("Art", "20", "9999-01-01")]:
            with self.assertRaises(ValueError):
                self.app.correct_session(old, *fields)
        self.assertEqual(self.history.load(), [old])
        self.app.correct_session(old, "Music", "25", "2024-02-29")
        self.assertEqual(self.app.sessions, [StudySession("Music", 25, date(2024, 2, 29))])
        self.assertEqual(self.app.sessions[0].session_id, "one")
        with self.assertRaises(ValueError):
            self.app.correct_session(old, "Old", "10", "2024-01-01")

    def test_history_dates_combine_with_search_and_reject_reversed_range(self):
        for key, day in enumerate((28, 29)):
            self.history.save(str(key), StudySession("Art", 20, date(2024, 2, day)))
        self.history.save("other", StudySession("Music", 10, date(2024, 2, 29)))
        self.app.reload_history()
        view = self.app.history_view
        view.search.insert(0, "art")
        view.bounds[0].insert(0, "2024-02-29")
        self.assertTrue(view.apply_dates())
        self.assertEqual(len(view.entries), 1)
        view.bounds[1].insert(0, "2024-02-28")
        self.assertFalse(view.apply_dates())
        self.assertEqual(len(view.entries), 1)
        view.clear_dates()
        self.assertEqual(len(view.entries), 2)

    def test_history_search_remove_and_export(self):
        today = date.today()
        self.history.save("maths", StudySession("Maths", 30, today))
        self.history.save("python", StudySession("Python", 15, today))
        self.history.save("old", StudySession("Python basics", 20, today - timedelta(days=3)))
        self.app.reload_history()
        view = self.app.history_view
        self.assertEqual(len(view.entries), 3)
        view.search.insert(0, "PYTH")
        view.run_search()
        self.assertEqual(sorted(session.subject for session, *_ in view.entries),
                         ["Python", "Python basics"])
        self.assertEqual(view.shown.cget("text"), "2 matching sessions")

        python = next(entry for entry in view.entries if entry[0].subject == "Python")
        with patch("main.messagebox.askyesno", return_value=False):
            python[2].invoke()
        self.assertEqual(len(self.history.load()), 3)
        with patch("main.messagebox.askyesno", return_value=True):
            python[2].invoke()
        self.assertEqual(sorted(session.subject for session in self.history.load()),
                         ["Maths", "Python basics"])
        self.assertIn("Removed Python", view.message.cget("text"))
        self.assertEqual([session.subject for session, *_ in view.entries], ["Python basics"])

        target = self.settings_file.parent / "export.csv"
        with patch("main.filedialog.asksaveasfilename", return_value=str(target)):
            view.export_button.invoke()
        self.assertTrue(target.read_text(encoding="utf-8-sig").startswith("Date,Subject,Minutes"))
        self.assertEqual(view.message.cget("text"), "Exported 2 sessions to export.csv.")
        with patch("main.filedialog.asksaveasfilename", return_value=""):
            view.export_button.invoke()
        self.assertEqual(view.message.cget("text"), "Exported 2 sessions to export.csv.")

    def test_refresh_updates_remove_after_a_history_record_is_replaced(self):
        self.history.save("original", StudySession("Maths", 25, date.today()))
        self.app.reload_history()
        self.history.record_path("original").rename(self.history.record_path("replacement"))
        self.app.reload_history()
        view = self.app.history_view
        with patch("main.messagebox.askyesno", return_value=True):
            view.entries[0][2].invoke()
        self.assertEqual(self.history.load(), [])
        self.assertEqual(view.total.cget("text"), "0 min")

    def test_history_can_browse_past_fifty_sessions_in_date_order(self):
        today = date.today()
        for age in range(51):
            self.history.save(str(age), StudySession("Biology", 1, today - timedelta(days=age)))
        self.app.reload_history()
        view = self.app.history_view
        def visible_dates():
            return [session.completed_on for session, *_ in view.entries]

        first_page = [today - timedelta(days=age) for age in range(50)]
        self.assertEqual(visible_dates(), first_page)
        self.assertEqual(view.shown.cget("text"), "Showing 1–50 of 51")
        self.assertEqual(view.newer.cget("state"), "disabled")
        view.older.invoke()
        self.assertEqual(visible_dates(), [today - timedelta(days=50)])
        self.assertEqual(view.shown.cget("text"), "Showing 51 of 51")
        self.assertEqual(view.older.cget("state"), "disabled")
        self.assertEqual(view.total.cget("text"), "51 min")
        view.newer.invoke()
        self.assertEqual(visible_dates(), first_page)

    def test_history_search_and_deletion_keep_the_page_in_range(self):
        view = self.app.history_view
        today = date.today()
        with patch.object(view, "PAGE_SIZE", 2):
            for age, name in enumerate(["Music", "Maths", "Music", "Maths", "Maths"]):
                self.history.save(str(age), StudySession(name, 10, today - timedelta(days=age)))
            self.app.reload_history()
            view.older.invoke()
            view.older.invoke()
            view.search.insert(0, "math")
            view.run_search()
            self.assertEqual(view.shown.cget("text"), "Showing 1–2 of 3")
            view.older.invoke()
            self.assertEqual([session.session_id for session, *_ in view.entries], ["4"])
            with patch("main.messagebox.askyesno", return_value=True):
                view.entries[0][2].invoke()
            self.assertEqual([session.session_id for session, *_ in view.entries], ["1", "3"])
            self.assertEqual(view.shown.cget("text"), "2 matching sessions")
            self.assertFalse(view.pager.winfo_manager())
            self.assertEqual(view.total.cget("text"), "40 min")

    def test_unreadable_history_shows_unavailable_until_refresh_succeeds(self):
        view = self.app.history_view
        self.assertEqual(view.total.cget("text"), "0 min")
        self.history.folder.touch()
        self.app.reload_history()
        self.assertEqual(view.total.cget("text"), "Unavailable")
        self.assertEqual(self.app.analytics.summary.cget("text"), "History unavailable")
        self.history.folder.unlink()
        self.history.save("recovered", StudySession("Maths", 25, date.today()))
        self.app.reload_history()
        self.assertEqual(view.total.cget("text"), "25 min")
        self.assertIn("25 min", self.app.analytics.summary.cget("text"))


class TestKeyboardAccess(AppTestCase):
    """Every control works from the keyboard, and the focus stays where you can see it."""

    def add_sessions(self, *subjects):
        for index, subject in enumerate(subjects):
            self.history.save(f"session-{index}", StudySession(subject, 25, date.today()))
        self.app.reload_history()

    def let_tk_run(self, milliseconds=50):
        """Process events and short timers, such as CustomTkinter's refocus on Windows."""
        done = tk.BooleanVar(self.root, value=False)
        self.root.after(milliseconds, done.set, True)
        self.root.wait_variable(done)

    def assertShown(self, widget):
        """Fail unless the whole widget is inside its page's scrolled view."""
        canvas = ui.scroll_area(widget)
        self.assertIsInstance(canvas, tk.Canvas)
        top = widget.winfo_rooty() - canvas.winfo_rooty()
        self.assertGreaterEqual(top, 0, "the widget is above the visible part of the page")
        self.assertLessEqual(top + widget.winfo_height(), canvas.winfo_height(),
                             "the widget is below the visible part of the page")

    def test_dropdowns_and_view_switch_are_tab_stops_but_charts_are_not(self):
        app = self.app
        app.show_page("Settings")
        self.assertIn(app.theme_menu, self.tab_stops())
        app.show_page("Analytics")
        stops = self.tab_stops()
        self.assertIn(app.analytics.mode_switch, stops)
        self.assertIn(app.analytics.filter, stops)
        charts = (app.analytics.trend.widget, app.analytics.comparison.widget)
        self.assertEqual([stop for stop in stops if stop in charts], [])

    def test_dropdown_keys_choose_items_and_open_the_list(self):
        app = self.app
        app.subject.set("Maths")  # Space on the window would start studying.
        app.theme_menu.set("Dark")
        app.set_theme("Dark")
        app.show_page("Settings")
        self.focus_control(app.theme_menu)
        self.send_key("<Down>")
        self.assertEqual((app.theme_menu.get(), ctk.get_appearance_mode()), ("Light", "Light"))
        # On Windows, CustomTkinter hides and shows the window to recolour the
        # title bar, then focuses a label inside the dropdown. Windows may not
        # activate the window again by itself, so give it the focus back, as a
        # click on the window would.
        def focus_back():
            if self.root.focus_get() is None:
                tk.Misc.focus_force(self.root.focus_lastfor())
        self.wait_for_focus(focus_back)
        self.let_tk_run(100)
        self.assertIs(self.root.focus_lastfor(), app.theme_menu)
        saved, _ = Preferences.load(self.settings_file)
        self.assertEqual(saved.theme, "Light")
        self.send_key("<Down>")
        self.assertEqual(app.theme_menu.get(), "Light")
        self.send_key("<Up>")
        self.assertEqual((app.theme_menu.get(), ctk.get_appearance_mode()), ("Dark", "Dark"))
        with patch.object(ctk.CTkOptionMenu, "_open_dropdown_menu") as open_list:
            for key in ("<space>", "<Return>", "<Alt-Down>"):
                self.send_key(key)
        self.assertEqual(open_list.call_count, 3)
        self.assertEqual(app.cycle.timer_state, "ready")

        self.add_sessions("Maths", "Python")
        app.show_page("Analytics")
        self.focus_control(app.analytics.filter)
        self.send_key("<Down>")
        self.assertEqual(app.analytics.filter.get(), "Subject · Maths")
        self.assertIn("25 min  ·  1 session", app.analytics.summary.cget("text"))

    def test_arrow_keys_switch_between_daily_and_monthly(self):
        app = self.app
        analytics = app.analytics
        app.subject.set("Maths")
        app.show_page("Analytics")
        self.focus_control(analytics.mode_switch)
        self.send_key("<Right>")
        self.assertEqual((analytics.mode, analytics.mode_switch.get()), ("Monthly", "Monthly"))
        self.assertEqual(analytics.period_label.cget("text"), "Month (YYYY-MM)")
        self.send_key("<Right>")
        self.assertEqual(analytics.mode, "Monthly")
        self.send_key("<Left>")
        self.assertEqual((analytics.mode, analytics.mode_switch.get()), ("Daily", "Daily"))
        self.send_key("<space>")
        self.assertEqual(analytics.mode, "Monthly")
        self.assertEqual(app.cycle.timer_state, "ready")

    def test_tab_skips_greyed_out_controls(self):
        app = self.app
        self.add_sessions("Maths")
        app.subject.set("Maths")
        app.start_button.invoke()
        for page in app.pages:
            app.show_page(page)
            greyed = [stop for stop in self.tab_stops() if stop.cget("state") == "disabled"]
            self.assertEqual(greyed, [], page)
        app.reset_button.invoke()
        app.show_page("Settings")
        self.assertIn(app.apply_button, self.tab_stops())
        app.show_page("Dashboard")
        self.assertIn(app.recent_subjects.buttons[0], self.tab_stops())

    def test_keys_do_not_reach_a_field_on_a_hidden_page(self):
        app = self.app
        self.give_keyboard_focus(app.subject_entry)
        # A mouse click on the sidebar runs the same command.
        app.nav_buttons["Settings"].invoke()
        self.assertIs(self.root.focus_lastfor(), app.nav_buttons["Settings"])
        self.send_key("<KeyPress-x>")
        self.assertEqual(app.subject.get(), "")

        app.show_page("Dashboard")
        app.subject_entry.focus_set()
        self.root.update()
        self.send_key("<Control-Key-3>")
        self.assertEqual(app.current_page, "History")
        self.assertIs(self.root.focus_lastfor(), app.nav_buttons["History"])
        self.send_key("<KeyPress-x>")
        self.assertEqual(app.subject.get(), "")

    def test_space_still_works_after_the_timer_link_hides(self):
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        app.show_page("History")
        self.focus_control(app.timer_link)
        self.send_key("<Return>")
        self.assertEqual(app.current_page, "Dashboard")
        self.assertIs(self.root.focus_lastfor(), app.pause_button)
        self.send_key("<space>")
        self.assertEqual(app.cycle.timer_state, "paused")

        # A break that ends while you browse hides the link on that page.
        app.resume_button.invoke()
        self.clock.advance(60)
        app.refresh()
        app.start_button.invoke()
        app.show_page("History")
        self.focus_control(app.timer_link)
        self.clock.advance(120)
        app.refresh()
        self.assertEqual(app.cycle.phase, "ready")
        self.assertFalse(app.timer_link.winfo_manager())
        self.assertIs(self.root.focus_lastfor(), app.nav_buttons["History"])

    def test_page_follows_keyboard_focus_and_page_down_reaches_the_charts(self):
        app = self.app
        self.add_sessions(*(f"Subject {number}" for number in range(8)))
        self.root.geometry("790x460")  # The smallest window.
        for page in ("Settings", "History", "Dashboard"):
            app.show_page(page)
            for stop in self.tab_stops():
                if ui.scroll_area(stop) is not None:  # The sidebar does not scroll.
                    self.focus_control(stop)
                    self.assertShown(stop)

        app.show_page("Analytics")
        self.focus_control(app.analytics.current_period)
        chart = app.analytics.comparison.frame
        with self.assertRaises(AssertionError):
            self.assertShown(chart)
        canvas = ui.scroll_area(chart)
        for _ in range(5):
            self.send_key("<Next>")
        self.assertEqual(canvas.yview()[1], 1.0)
        self.assertShown(chart)
        for _ in range(5):
            self.send_key("<Prior>")
        self.assertEqual(canvas.yview()[0], 0.0)
        self.assertShown(app.analytics.current_period)

    def test_page_stays_put_when_the_window_gets_the_focus_back(self):
        app = self.app
        self.root.geometry("790x460")
        app.show_page("Settings")
        self.focus_control(app.goal_button)
        canvas = ui.scroll_area(app.goal_button)
        canvas.yview_moveto(0)  # The student scrolls back up with the mouse wheel.
        self.root.update()
        # A dialog takes the focus, closes, and the same control gets it back.
        dialog = tk.Toplevel(self.root)
        ok = tk.Button(dialog, text="OK")
        ok.pack()
        self.wait_for_focus(ok.focus_force, ok)
        dialog.destroy()
        # Windows gives the focus to the window itself first.
        self.wait_for_focus(self.root.focus_force, self.root)
        self.focus_control(app.goal_button)
        self.assertEqual(canvas.yview()[0], 0.0)
        # Moving to another control still scrolls to it.
        self.focus_control(app.goal_entry._entry)
        self.assertShown(app.goal_entry)

    def test_focus_on_a_label_inside_a_control_moves_to_the_control(self):
        # CustomTkinter's focus() picks a label inside the control, as it does
        # by itself on Windows after a theme change. The keys are on the control.
        app = self.app
        app.show_page("Settings")
        for control in (app.theme_menu, app.apply_button, app.behaviour_switches["sound"]):
            def focus_inner_label(control=control):
                if self.root.focus_get() is None:
                    self.root.focus_force()
                control.focus()
            self.wait_for_focus(focus_inner_label)
            self.assertIs(self.root.focus_lastfor(), control)

    def test_focus_stays_in_the_history_list_after_remove(self):
        app = self.app
        view = app.history_view
        self.add_sessions("Maths", "Python", "Music")
        app.show_page("History")
        self.focus_control(view.remove_buttons()[1])
        with patch("main.messagebox.askyesno", return_value=True):
            self.send_key("<Return>")
            self.assertEqual(len(self.history.load()), 2)
            self.assertIs(self.root.focus_lastfor(), view.remove_buttons()[1])
            self.send_key("<Return>")
            self.assertIs(self.root.focus_lastfor(), view.remove_buttons()[0])
            self.send_key("<Return>")
        self.assertEqual(self.history.load(), [])
        self.assertIs(self.root.focus_lastfor().master, view.search)


class TestErrorLogging(AppTestCase):
    """Failures the app handles are written to the FocusTime log, without study details."""

    def test_settings_that_cannot_be_saved_are_logged(self):
        self.app.goal_entry.delete(0, "end")
        self.app.goal_entry.insert(0, "60")
        denied = PermissionError(13, "Permission denied")
        with patch("main.write_json", side_effect=denied), \
                self.assertLogs("focustime.app", "ERROR") as captured:
            self.app.goal_button.invoke()
        self.assertIn("Settings could not be saved", captured.output[0])
        self.assertIn("PermissionError", captured.output[0])
        self.assertIn("Settings could not be saved", self.app.goal_status.cget("text"))

    def test_a_session_that_cannot_be_saved_is_logged_and_kept_for_retry(self):
        self.app.subject.set("Organic chemistry")
        self.app.start_button.invoke()
        self.clock.advance(60)
        with patch.object(self.history, "save", side_effect=OSError(28, "No space left on device")), \
                self.assertLogs("focustime.app", "ERROR") as captured:
            self.app.refresh()
        self.assertEqual(len(self.app.pending_sessions), 1)
        self.assertIn("kept for Retry history", captured.output[0])
        self.assertNotIn("Organic chemistry", "\n".join(captured.output))
        self.app.retry_button.invoke()
        self.assertEqual(len(self.history.load()), 1)

    def test_unreadable_history_logs_the_record_and_the_consequence(self):
        self.history.folder.mkdir(parents=True, exist_ok=True)
        (self.history.folder / "broken.json").write_text("{", encoding="utf-8")
        with self.assertLogs("focustime", "ERROR") as captured:
            self.app.reload_history()
        self.assertTrue(self.app.history_error)
        output = "\n".join(captured.output)
        self.assertIn("broken.json", output)
        self.assertIn("History unavailable", output)
        # The timer refreshes every 100 ms. That must not repeat the error in the log.
        with self.assertNoLogs("focustime", "WARNING"):
            for _ in range(3):
                self.wait_for_refresh()

    def test_failed_export_and_remove_are_logged(self):
        self.history.save("one", StudySession("Maths", 25, date.today()))
        self.app.reload_history()
        target = Path(self.settings_file).parent / "export.csv"
        with patch("main.filedialog.asksaveasfilename", return_value=str(target)), \
                patch("main.export_csv", side_effect=PermissionError(13, "Permission denied")), \
                self.assertLogs("focustime.app", "ERROR") as exported:
            self.app.export_history()
        self.assertIn("export.csv", exported.output[0])
        session = self.app.sessions[0]
        with patch("main.messagebox.askyesno", return_value=True), \
                patch.object(self.history, "delete", side_effect=OSError(5, "Access is denied")), \
                self.assertLogs("focustime.app", "ERROR") as removed:
            self.app.remove_session(session)
        self.assertIn("one", removed.output[0])
        self.assertNotIn("Maths", removed.output[0])
        self.assertEqual(self.app.history_view.message.cget("text"), "The session could not be removed.")

    def test_a_failed_alert_sound_falls_back_to_the_bell_and_is_logged(self):
        # setUp replaces ui.play_alert with a mock, so call the real function.
        silent = SimpleNamespace(SND_ALIAS=1, SND_ASYNC=2,
                                 PlaySound=Mock(side_effect=RuntimeError("no device")))
        window = Mock()
        with patch.dict("sys.modules", {"winsound": silent}), \
                self.assertLogs("focustime.ui", "WARNING") as captured:
            REAL_PLAY_ALERT(window)
        window.bell.assert_called_once()
        self.assertIn("RuntimeError: no device", captured.output[0])


class TestSleepHandling(unittest.TestCase):
    """The app with clocks that can sleep: Option A from issue #15.

    The dates are far from today, so a session dated with date.today()
    instead of its real completion time cannot pass by coincidence.
    """

    def setUp(self):
        try:
            self.root = ctk.CTk()
        except tk.TclError as error:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail(f"Tk window required in CI: {error}")
            self.skipTest(f"Tk window unavailable: {error}")
        self.root.withdraw()
        sound = patch("ui.play_alert")
        self.play_alert = sound.start()
        self.addCleanup(sound.stop)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.history = StudyHistory(self.folder / "history")
        self.open_app(datetime(2031, 3, 14, 9, 0))

    def open_app(self, start, root=None):
        self.fake = FakeClocks(start)
        cycle = PomodoroCycle(clocks=self.fake, study_minutes=1, short_break_minutes=2,
                              long_break_minutes=3)
        self.app = FocusTimeApp(root or self.root, cycle, self.history,
                                self.folder / "preferences.json")
        self.addCleanup(self.app.close)

    def stay_awake(self, seconds, step=10):
        while seconds > 0:
            self.fake.advance(min(step, seconds))
            seconds -= step
            self.app.refresh()

    def test_waking_leaves_the_session_paused_and_says_why(self):
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        self.stay_awake(20)
        self.fake.sleep(3 * 3600)
        app.refresh()
        self.assertEqual(app.cycle.timer_state, "paused")
        self.assertIn("asleep", app.status.cget("text"))
        self.assertTrue(app.resume_button.winfo_manager())
        self.assertEqual(self.root.title(), "00:40 · Paused — FocusTime")
        self.assertEqual(self.history.load(), [])
        self.stay_awake(300)
        self.assertEqual(app.countdown.cget("text"), "00:40")
        app.resume_button.invoke()
        self.stay_awake(40)
        self.assertEqual(self.history.load(), [StudySession("Maths", 1, date(2031, 3, 14))])

    def test_nothing_starts_by_itself_just_after_waking(self):
        app = self.app
        for name in ("auto_start_breaks", "auto_start_study"):
            app.behaviour_switches[name].toggle()
        app.subject.set("Maths")
        app.start_button.invoke()
        self.stay_awake(60)
        self.assertEqual(app.cycle.phase, "on_break")  # Started automatically while awake.
        self.fake.sleep(3600)  # The 2-minute break ends during the sleep.
        app.refresh()
        self.assertEqual(app.cycle.phase, "ready")
        self.assertEqual(app.cycle.timer_state, "ready")

    def test_a_session_ending_before_a_sleep_over_midnight_is_saved_once_with_its_date(self):
        self.app.close()
        self.open_app(datetime(2031, 3, 14, 23, 58, 30), root=self.new_root())
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        self.stay_awake(55)
        self.fake.advance(5.5)  # The countdown ends at 23:59:30, before the next refresh.
        self.fake.sleep(8 * 3600)
        for _ in range(3):
            app.refresh()
        self.assertEqual(app.cycle.phase, "break_suggested")
        app.close()
        self.assertEqual(self.history.load(), [StudySession("Maths", 1, date(2031, 3, 14))])

    def test_restarting_keeps_one_record_and_does_not_report_a_sleep(self):
        app = self.app
        app.subject.set("Maths")
        app.start_button.invoke()
        self.stay_awake(20)
        self.fake.sleep(3600)
        self.stay_awake(10)
        app.resume_button.invoke()
        self.stay_awake(40)
        app.close()
        self.open_app(datetime(2031, 3, 15, 8, 0), root=self.new_root())
        self.app.refresh()
        self.assertEqual(self.app.feedback, "")
        self.assertEqual(self.app.cycle.check_sleep(), (0.0, False))
        self.assertEqual([(s.subject, s.minutes, s.completed_on) for s in self.app.sessions],
                         [("Maths", 1, date(2031, 3, 14))])

    def new_root(self):
        root = ctk.CTk()
        root.withdraw()
        return root
