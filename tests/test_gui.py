"""Exercise the Tkinter controls with a clock that can jump forward."""

from datetime import date
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest

import customtkinter as ctk

from history import StudyHistory, StudySession
from main import FocusTimeApp
from pomodoro import PomodoroCycle
from tests.test_pomodoro import FakeClock


class TestFocusTimeApp(unittest.TestCase):
    def setUp(self):
        try:
            self.root = ctk.CTk()
        except tk.TclError as error:
            self.skipTest(f"Tk window unavailable: {error}")
        self.root.withdraw()
        self.clock = FakeClock()
        cycle = PomodoroCycle(clock=self.clock, study_minutes=1,
                              short_break_minutes=2, long_break_minutes=3)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.history = StudyHistory(folder.name)
        self.app = FocusTimeApp(self.root, cycle, self.history)
        self.addCleanup(self.app.close)

    def wait_for_refresh(self):
        # Run the real Tk event loop long enough for its scheduled refresh.
        self.root.after(130, self.root.quit)
        self.root.mainloop()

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

    def test_analytics_updates_after_session_and_filters_both_charts(self):
        self.app.subject.set("Maths")
        self.app.start_button.invoke()
        self.clock.advance(60)
        self.wait_for_refresh()
        view = self.app.analytics
        self.assertEqual(view.daily.bars[-1][1], 1)
        self.history.save("another", StudySession("Python", 15, date.today()))
        view.reload()
        self.assertEqual(view.daily.bars[-1][1], 16)
        view.filter.current(2)
        view.filter.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(view.daily.bars[-1][1], 15)
        self.assertEqual(view.monthly.bars[-1][1], 15)
        self.assertEqual(len(view.comparison.get_children()), 2)
