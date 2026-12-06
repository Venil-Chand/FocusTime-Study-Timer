"""Connect the FocusTime desktop views to the study and break countdown."""

from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from uuid import uuid4

import customtkinter as ctk

from analytics import AnalyticsView
from history import StudyHistory, StudySession, write_json
from pomodoro import PomodoroCycle, parse_minutes
from preferences import Preferences
from study_views import DailyGoalCard, HistoryView, RecentSubjects
from timer import format_mmss
import ui


class FocusTimeApp:
    def __init__(self, root, cycle=None, history=None, settings_file=None):
        self.root = root
        self.settings_file = settings_file
        self.preferences, self.settings_feedback = Preferences.load(settings_file)
        self.cycle = cycle if cycle is not None else PomodoroCycle(
            study_minutes=self.preferences.study,
            short_break_minutes=self.preferences.short_break,
            long_break_minutes=self.preferences.long_break,
        )
        self.history = history
        self.feedback = ""
        self.last_phase = self.cycle.phase
        self.pending_sessions = {}
        self.sessions = []
        self.history_error = False
        self.loaded_on = None
        if history is not None:
            self.cycle.on_study_completed = self.record_session

        ctk.set_appearance_mode(self.preferences.theme)
        root.title("FocusTime")
        root.configure(fg_color=ui.BACKGROUND)
        ui.size_window(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(0, weight=1)
        self.subject = tk.StringVar(root, value=self.cycle.subject)
        self.build_navigation()
        self.build_dashboard()
        self.analytics = AnalyticsView(self.scroll_page("Analytics"), self.reload_history)
        self.history_view = HistoryView(self.scroll_page("History"), self.reload_history)
        self.build_settings()
        self.reload_history()
        self.show_page("Dashboard")
        self.tick()

    def build_navigation(self):
        self.sidebar = ctk.CTkFrame(self.root, fg_color=ui.SIDEBAR, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_columnconfigure(0, weight=1, minsize=160)
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(24, 32))
        mark = ui.label(brand, "FT", 12, True, ui.ON_ACCENT, width=30, height=30,
                        fg_color=ui.ACCENT, corner_radius=8)
        mark.pack(side="left", padx=(0, 8))
        ui.label(brand, "FocusTime", 18, True).pack(side="left")

        self.workspace = ctk.CTkFrame(self.root, fg_color="transparent")
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=(22, 20), pady=(20, 15))
        self.workspace.grid_columnconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(1, weight=1)
        self.heading = ui.label(self.workspace, size=30, bold=True)
        self.heading.grid(row=0, column=0, sticky="w", padx=3, pady=(0, 14))
        self.timer_link = ui.button(self.workspace, "", lambda: self.show_page("Dashboard"),
                                    width=146)
        self.pages = {}
        self.nav_buttons = {}

    def add_page(self, name):
        page = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.pages[name] = page
        nav = ctk.CTkButton(
            self.sidebar, text=name, image=ui.navigation_icon(name), compound="left",
            anchor="w", height=39, corner_radius=8,
            font=("Segoe UI", 14, "bold"), text_color=ui.MUTED,
            fg_color="transparent", hover_color=ui.FIELD,
            command=lambda: self.show_page(name),
        )
        ui.keyboard_button(nav)
        nav.grid(row=len(self.pages), column=0, sticky="ew", padx=12, pady=3)
        self.nav_buttons[name] = nav
        return page

    def show_page(self, name):
        for key, page in self.pages.items():
            nav = self.nav_buttons[key]
            if key == name:
                page.grid(row=1, column=0, sticky="nsew")
                nav.configure(fg_color=ui.SELECTED, text_color=ui.ACCENT)
            else:
                # Forget its saved grid placement so CustomTkinter will not show
                # the hidden page again when the display scaling changes.
                page.grid_forget()
                nav.configure(fg_color="transparent", text_color=ui.MUTED)
        self.heading.configure(text=name)
        self.current_page = name
        self.refresh()

    def scroll_page(self, name):
        page = self.add_page(name)
        content = ctk.CTkScrollableFrame(page, fg_color="transparent",
                                        scrollbar_button_color=ui.BORDER,
                                        scrollbar_button_hover_color=ui.MUTED)
        content.pack(fill="both", expand=True)
        return content

    def build_dashboard(self):
        content = self.scroll_page("Dashboard")
        content.grid_columnconfigure(0, weight=3, minsize=326, uniform="dashboard")
        content.grid_columnconfigure(1, weight=2, minsize=216, uniform="dashboard")
        timer_card = ui.card(content)
        timer_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(0, 6))
        right = ctk.CTkFrame(content, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", pady=(0, 6))
        self.daily_goal_card = DailyGoalCard(right)
        self.daily_goal_card.pack(fill="x", pady=(0, 12))

        title = ctk.CTkFrame(timer_card, fg_color="transparent")
        title.pack(fill="x", padx=16, pady=(14, 0))
        ui.label(title, "Focus timer", 19, True).pack(side="left")
        self.mode_label = ui.label(title, size=12, bold=True, colour_pair=ui.ACCENT,
                                   fg_color=ui.SELECTED, corner_radius=9, padx=10)
        self.mode_label.pack(side="right")
        face = ctk.CTkFrame(timer_card, height=246, fg_color="transparent")
        face.pack(fill="x", padx=10)
        self.progress = ui.TimerRing(face)
        self.progress.place(relwidth=1, relheight=1)
        self.state_label = ui.label(face, size=13, bold=True, colour_pair=ui.MUTED,
                                    fg_color=ui.SURFACE)
        self.state_label.place(relx=0.5, rely=0.64, anchor="center")
        self.clock_font = ctk.CTkFont(family="Consolas", size=49, weight="bold")
        self.countdown = ctk.CTkLabel(face, font=self.clock_font,
                                      text_color=ui.TEXT, fg_color=ui.SURFACE)
        self.countdown.place(relx=0.5, rely=0.45, anchor="center")
        self.timer_face = face
        self.root.bind("<Configure>", self.resize_timer, add="+")

        subject_row = ctk.CTkFrame(timer_card, fg_color="transparent")
        subject_row.pack(fill="x", padx=16, pady=(0, 8))
        ui.label(subject_row, "Subject", 13, colour_pair=ui.MUTED).pack(side="left", padx=(0, 8))
        self.subject_entry = ui.entry(subject_row, textvariable=self.subject)
        self.subject_entry.pack(side="left", fill="x", expand=True)
        self.subject_entry.bind("<Return>", self.start_with_subject)
        controls = ctk.CTkFrame(timer_card, fg_color="transparent")
        controls.pack(fill="x", padx=16)
        controls.grid_columnconfigure(0, weight=1)
        self.start_button = ui.button(controls, "Start study", self.start, primary=True, width=88)
        self.pause_button = ui.button(controls, "Pause", lambda: self.run_action(self.cycle.pause),
                                      primary=True, width=88)
        self.resume_button = ui.button(controls, "Resume", lambda: self.run_action(self.cycle.resume),
                                       primary=True, width=88)
        self.reset_button = ui.button(controls, "Reset", lambda: self.run_action(self.cycle.reset), width=65)
        self.skip_button = ui.button(controls, "Skip break", lambda: self.run_action(self.cycle.skip_break),
                                     width=85)
        self.status = ui.label(timer_card, size=13, colour_pair=ui.MUTED,
                               wraplength=285, justify="center", height=42)
        self.status.pack(fill="x", padx=12, pady=(1, 9))
        self.retry_button = ui.button(timer_card, "Retry history", self.retry_history)

        session = ui.card(right)
        session.pack(fill="x")
        ui.label(session, "Pomodoro cycle", 17, True).pack(anchor="w", padx=16, pady=(13, 5))
        segments = ctk.CTkFrame(session, fg_color="transparent")
        segments.pack(fill="x", padx=14, pady=(4, 0))
        self.segments = []
        for index in range(4):
            segments.grid_columnconfigure(index, weight=1)
            block = ui.label(segments, str(index + 1), 13, True, ui.MUTED,
                             height=25, width=26, corner_radius=6, fg_color=ui.FIELD)
            block.grid(row=0, column=index, sticky="ew", padx=2)
            self.segments.append(block)
        self.cycle_label = ui.label(session, size=12, colour_pair=ui.MUTED)
        self.cycle_label.pack(anchor="w", padx=16, pady=(2, 12))
        self.last_count = None
        self.recent_subjects = RecentSubjects(right, self.choose_subject)
        self.recent_subjects.pack(fill="x", pady=(12, 0))

    def resize_timer(self, event):
        if event.widget is self.root:
            scale = ctk.ScalingTracker.get_window_scaling(self.root)
            height = max(158, min(294, round(event.height / scale) - 290))
            if self.timer_face.cget("height") != height:
                self.timer_face.configure(height=height)
                self.fit_countdown(self.countdown.cget("text"))

    def fit_countdown(self, display):
        height = self.timer_face.cget("height")
        size = max(12, min(56, int(height / max(5, len(display)))))
        if self.clock_font.cget("size") != size:
            self.clock_font.configure(size=size)

    def choose_subject(self, subject):
        if self.cycle.phase == "ready":
            self.subject.set(subject)
            self.feedback = ""
            self.refresh()
            self.start_button.focus_set()

    def build_settings(self):
        content = self.scroll_page("Settings")
        settings = ui.card(content)
        settings.pack(fill="x", pady=(0, 12))
        ui.label(settings, "Session durations", 17, True).pack(anchor="w", padx=19, pady=(14, 8))
        fields = ctk.CTkFrame(settings, fg_color="transparent")
        fields.pack(fill="x", padx=19)
        self.duration_entries = []
        durations = (
            ("Study minutes", self.cycle.study_minutes),
            ("Short break minutes", self.cycle.short_break_minutes),
            ("Long break minutes", self.cycle.long_break_minutes),
        )
        for row, (caption, minutes) in enumerate(durations):
            ui.label(fields, caption).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=4)
            field = ui.entry(fields, width=96)
            field.insert(0, str(minutes))
            field.grid(row=row, column=1, sticky="w", pady=4)
            self.duration_entries.append(field)
        self.apply_button = ui.button(settings, "Apply durations", self.apply_durations,
                                      primary=True)
        self.apply_button.pack(anchor="w", padx=19, pady=(12, 3))
        self.settings_status = ui.label(settings, size=13, colour_pair=ui.MUTED,
                                        wraplength=470, justify="left", height=32)
        self.settings_status.pack(anchor="w", padx=19, pady=(0, 10))

        appearance = ui.card(content)
        appearance.pack(fill="x", pady=(0, 6))
        ui.label(appearance, "Appearance", 17, True).pack(anchor="w", padx=19, pady=(14, 4))
        self.theme_menu = ui.dropdown(appearance, ["Dark", "Light"], self.set_theme, width=145)
        self.theme_menu.set(self.preferences.theme)
        self.theme_menu.pack(anchor="w", padx=19, pady=(4, 5))
        self.appearance_status = ui.label(appearance, size=13, colour_pair=ui.MUTED)
        self.appearance_status.pack(anchor="w", padx=19, pady=(0, 8))

        goal = ui.card(content)
        goal.pack(fill="x", pady=(6, 6))
        ui.label(goal, "Daily goal", 17, True).pack(anchor="w", padx=19, pady=(12, 2))
        goal_row = ctk.CTkFrame(goal, fg_color="transparent")
        goal_row.pack(anchor="w", padx=19, pady=(3, 5))
        ui.label(goal_row, "Study minutes").pack(side="left", padx=(0, 12))
        self.goal_entry = ui.entry(goal_row, width=85)
        self.goal_entry.insert(0, str(self.preferences.daily_goal))
        self.goal_entry.pack(side="left", padx=(0, 10))
        self.goal_button = ui.button(goal_row, "Apply goal", self.apply_goal, width=96)
        self.goal_button.pack(side="left")
        self.goal_status = ui.label(goal, size=13, colour_pair=ui.MUTED)
        self.goal_status.pack(anchor="w", padx=19, pady=(0, 8))

    def set_theme(self, theme):
        self.preferences = replace(self.preferences, theme=theme)
        ctk.set_appearance_mode(theme)
        self.progress.draw()
        self.analytics.render()
        self.appearance_status.configure(text=self.save_preferences("Theme saved."))

    def apply_goal(self):
        try:
            goal = parse_minutes(self.goal_entry.get())
            float(goal)
        except (ValueError, OverflowError):
            message = "Enter a valid positive number of minutes."
        else:
            self.preferences = replace(self.preferences, daily_goal=goal)
            self.update_daily_goal()
            message = self.save_preferences("Daily goal saved.")
        self.goal_status.configure(text=message)

    def save_preferences(self, message):
        if self.settings_file is not None:
            try:
                write_json(self.settings_file, asdict(self.preferences))
            except OSError:
                return "Applied for this run. Settings could not be saved."
        return message

    def run_action(self, action):
        self.feedback = ""
        action()
        self.refresh()

    def start_with_subject(self, event):
        if self.cycle.phase == "ready":
            self.start()

    def start(self):
        self.feedback = ""
        try:
            if self.cycle.phase == "ready":
                self.cycle.set_subject(self.subject.get())
                self.cycle.start_study()
            else:
                self.cycle.start_break()
        except ValueError as error:
            self.feedback = str(error)
            self.subject_entry.focus_set()
        self.refresh()

    def apply_durations(self):
        try:
            study, short, long = [parse_minutes(field.get()) for field in self.duration_entries]
            for minutes in (study, short, long):
                float(minutes * 60)
            self.cycle.set_durations(study, short, long)
        except ValueError as error:
            self.settings_feedback = str(error)
        except OverflowError:
            self.settings_feedback = "Enter a smaller number of minutes."
        else:
            self.preferences = replace(self.preferences, study=study,
                                       short_break=short, long_break=long)
            self.settings_feedback = self.save_preferences("Durations applied.")
        self.refresh()

    def refresh(self):
        phase = self.cycle.phase
        state = self.cycle.timer_state
        timer = self.cycle.timer
        remaining = timer.seconds_left()
        display = format_mmss(remaining)
        if self.countdown.cget("text") != display:
            self.countdown.configure(text=display)
            self.fit_countdown(display)
        state_text = {"running": "In progress", "paused": "Paused"}.get(state, "Ready")
        if self.state_label.cget("text") != state_text:
            self.state_label.configure(text=state_text)
        self.progress.show(1 - remaining / timer.duration_seconds)
        mode = self.cycle.mode_label
        if mode != self.mode_label.cget("text"):
            self.mode_label.configure(text=mode)
        if self.current_page != "Dashboard" and phase != "ready":
            caption = f"Paused {mode.lower()}" if state == "paused" else mode
            timer_text = f"{caption}  ·  {display}   ›"
            if self.timer_link.cget("text") != timer_text:
                self.timer_link.configure(text=timer_text)
            if not self.timer_link.winfo_manager():
                self.timer_link.grid(row=0, column=0, sticky="e", padx=3, pady=(0, 14))
        elif self.timer_link.winfo_manager():
            self.timer_link.grid_forget()
        completed = self.cycle.completed_in_cycle
        if completed != self.last_count:
            self.cycle_label.configure(text=f"{completed} of 4 study sessions complete")
            for index, block in enumerate(self.segments):
                block.configure(fg_color=ui.SELECTED if index < completed else ui.FIELD,
                                text_color=ui.ACCENT if index < completed else ui.MUTED)
            self.last_count = completed

        on_break = phase in ("break_suggested", "on_break")
        start_text = "Start break" if on_break else "Start study"
        if self.start_button.cget("text") != start_text:
            self.start_button.configure(text=start_text)
        can_edit_durations = phase in ("ready", "break_suggested")
        actions = (
            (self.start_button, state == "ready", 0),
            (self.pause_button, state == "running", 0),
            (self.resume_button, state == "paused", 0),
            (self.reset_button, state in ("running", "paused"), 1),
            (self.skip_button, on_break, 2),
        )
        for control, enabled, column in actions:
            target = "normal" if enabled else "disabled"
            if control.cget("state") != target:
                control.configure(state=target)
            if enabled and not control.winfo_manager():
                control.grid(row=0, column=column, sticky="ew", padx=(8 if column else 0, 0))
            elif not enabled and control.winfo_manager():
                control.grid_forget()
        availability = (
            (self.subject_entry, phase == "ready"),
            (self.apply_button, can_edit_durations),
            *((field, can_edit_durations) for field in self.duration_entries),
        )
        for widget, enabled in availability:
            target_state = "normal" if enabled else "disabled"
            if widget.cget("state") != target_state:
                widget.configure(state=target_state)
                if widget is self.apply_button:
                    widget.configure(fg_color=ui.ACCENT if enabled else ui.FIELD,
                                     hover_color=ui.ACCENT_HOVER if enabled else ui.SELECTED,
                                     text_color=ui.ON_ACCENT if enabled else ui.TEXT)
        self.recent_subjects.set_enabled(phase == "ready")
        self.settings_status.configure(
            text=self.settings_feedback if can_edit_durations
            else "Durations can be changed before the next countdown."
        )

        if self.last_phase == "on_break" and phase == "ready" and not self.feedback:
            self.feedback = "Ready for your next study session."
        self.last_phase = phase
        message = self.cycle.status_message
        if phase == "ready" and self.subject.get().strip():
            message = "Press Enter in the subject field or select Start study."
        elif phase == "on_break" and state == "paused":
            message = "Break paused. Select Resume to continue."
        elif phase == "on_break" and state == "ready":
            message = "Break reset. Start it again or skip it."
        self.status.configure(text=self.feedback or message)

    def record_session(self, subject, minutes):
        self.pending_sessions[uuid4().hex] = StudySession(subject, minutes, date.today())
        self.save_pending_sessions()

    def save_pending_sessions(self):
        for session_id, session in list(self.pending_sessions.items()):
            try:
                self.history.save(session_id, session)
            except OSError:
                self.feedback = "Study history could not be saved. Select Retry history."
                self.retry_button.pack(padx=16, pady=(0, 12))
                return False
            del self.pending_sessions[session_id]
        self.retry_button.pack_forget()
        self.reload_history()
        return True

    def reload_history(self):
        today = date.today()
        try:
            sessions = [] if self.history is None else self.history.load()
        except (OSError, ValueError, KeyError, TypeError):
            sessions, has_error = [], True
        else:
            has_error = False
        if (sessions, has_error, today) == (self.sessions, self.history_error, self.loaded_on):
            return
        self.sessions = sessions
        self.history_error = has_error
        self.loaded_on = today
        self.update_daily_goal()
        self.recent_subjects.show(sessions, has_error, self.cycle.phase == "ready")
        self.analytics.set_sessions(sessions, has_error)
        self.history_view.show(sessions, has_error)

    def update_daily_goal(self):
        today = date.today()
        minutes = [session.minutes for session in self.sessions if session.completed_on == today]
        self.daily_goal_card.show(sum(minutes), len(minutes), self.preferences.daily_goal,
                                  self.history_error)

    def retry_history(self):
        if self.save_pending_sessions():
            self.feedback = "Study history saved."
        self.refresh()

    def tick(self):
        """Refresh the timer and schedule one callback for its next refresh."""
        self.refresh()
        if self.loaded_on != date.today():
            self.reload_history()
        self.update_id = self.root.after(100, self.tick)

    def close(self):
        if self.update_id is None:
            return
        # Check for a study that ended since the previous refresh.
        self.refresh()
        if self.pending_sessions and not self.save_pending_sessions():
            if not messagebox.askyesno("Unsaved study history",
                                       "Close with unsaved study history?",
                                       parent=self.root):
                return
        self.root.after_cancel(self.update_id)
        self.update_id = None
        # Finish Matplotlib's queued idle draws while their widgets still exist.
        self.root.update_idletasks()
        # CustomTkinter also schedules DPI and appearance callbacks on this window.
        for callback in self.root.tk.call("after", "info"):
            command, _ = self.root.tk.call("after", "info", callback)
            if command in (self.root._tclCommands or []):
                self.root.after_cancel(callback)
        self.root.destroy()


def main():
    root = ctk.CTk()
    data = Path.home() / ".focustime"
    FocusTimeApp(root, history=StudyHistory(data / "history"),
                 settings_file=data / "preferences.json")
    root.mainloop()


if __name__ == "__main__":
    main()
