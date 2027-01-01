"""Connect the FocusTime desktop views to the study and break countdown."""

from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from collections import deque
import tkinter as tk
from tkinter import filedialog, messagebox
from uuid import uuid4

import customtkinter as ctk

from analytics import AnalyticsView, format_minutes, monthly_report, weekly_report, yearly_report
import diagnostics
from diagnostics import describe, get_logger
from history import CsvImportError, StudyHistory, StudySession, atomic_text_writer, export_csv, write_json
from pomodoro import PomodoroCycle, parse_minutes
from preferences import Preferences
from study_views import DailyGoalCard, HistoryView, ProgressStats, RecentSubjects
from timer import format_mmss
import ui

APP_VERSION = "1.0.0"
logger = get_logger("app")

# Name, study, short break and long break minutes.
PRESETS = (
    ("Classic", 25, 5, 15),
    ("Deep work", 50, 10, 30),
    ("Quick", 15, 3, 10),
)

# Preference name and the switch caption shown in Settings.
BEHAVIOUR_SWITCHES = (
    ("sound", "Play a sound"),
    ("bring_to_front", "Bring FocusTime to the front"),
    ("daily_backup", "Save a private daily history backup on this device"),
    ("auto_start_breaks", "Start breaks automatically"),
    ("auto_start_study", "Start the next study session automatically after a break"),
)

SHORTCUTS = (
    ("Space", "Start, pause or resume the countdown"),
    ("Enter", "Start studying from the subject field"),
    ("Ctrl+R", "Reset (confirm after more than one minute of study)"),
    ("Ctrl+L", "Focus the subject before starting study"),
    ("Ctrl+S", "Skip the break"),
    ("Ctrl+1 – 4", "Open Dashboard, Analytics, History or Settings"),
    ("Page Up / Down", "Scroll the page"),
)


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
        self.removals = deque(maxlen=10)
        self.sessions = []
        self.history_error = False
        self.backup_day = None
        self.loaded_on = None
        # Countdowns that reached 00:00 since the last refresh: "study" or "break".
        self.finished = []
        self.closing = False
        self.update_id = None
        self.cycle.on_study_completed = self.study_completed
        self.cycle.on_break_completed = self.break_completed
        logger.info("Countdown clocks: %s", self.cycle.clock_name)

        ctk.set_appearance_mode(self.preferences.theme)
        root.title("FocusTime")
        self.window_title = "FocusTime"
        root.configure(fg_color=ui.BACKGROUND)
        ui.size_window(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(0, weight=1)
        self.subject = tk.StringVar(root, value=self.cycle.subject)
        self.build_navigation()
        self.build_dashboard()
        self.analytics = AnalyticsView(self.scroll_page("Analytics"), self.reload_history)
        self.history_view = HistoryView(self.scroll_page("History"), self.reload_history,
                                        self.remove_session, self.export_history, self.backup_history,
                                        self.restore_history, self.show_weekly_report, self.undo_remove,
                                        self.show_monthly_report, self.export_monthly_report, self.edit_session, self.export_yearly_report)
        self.build_settings()
        self.bind_shortcuts()
        ui.keep_focus_on_controls(root)
        ui.keep_focus_in_view(root)
        self.reload_history()
        self.show_page("Dashboard")
        self.tick()

    def build_navigation(self):
        self.sidebar = ctk.CTkFrame(self.root, fg_color=ui.SIDEBAR, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_columnconfigure(0, weight=1, minsize=166)
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(26, 30))
        mark = ui.label(brand, "FT", 12, True, ui.ON_ACCENT, width=34, height=34,
                        fg_color=ui.ACCENT, corner_radius=11)
        mark.pack(side="left", padx=(0, 8))
        ui.label(brand, "FocusTime", 18, True).pack(side="left")

        self.workspace = ctk.CTkFrame(self.root, fg_color="transparent")
        self.workspace.grid(row=0, column=1, sticky="nsew", padx=(24, 22), pady=(20, 16))
        self.workspace.grid_columnconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(1, weight=1)
        self.heading = ui.label(self.workspace, size=32, bold=True)
        self.heading.grid(row=0, column=0, sticky="w", padx=3, pady=(0, 14))
        self.timer_link = ui.button(self.workspace, "", lambda: self.show_page("Dashboard"),
                                    width=146)
        self.pages = {}
        self.page_contents = {}
        self.nav_buttons = {}

    def add_page(self, name):
        page = ctk.CTkFrame(self.workspace, fg_color="transparent")
        self.pages[name] = page
        nav = ctk.CTkButton(
            self.sidebar, text=name, image=ui.navigation_icon(name), compound="left",
            anchor="w", height=42, corner_radius=10,
            font=("Segoe UI", 14, "bold"), text_color=ui.MUTED,
            fg_color="transparent", hover_color=ui.FIELD,
            command=lambda: self.show_page(name),
        )
        ui.keyboard_button(nav)
        nav.grid(row=len(self.pages), column=0, sticky="ew", padx=12, pady=3)
        self.nav_buttons[name] = nav
        return page

    def show_page(self, name):
        focused = self.root.focus_lastfor()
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
        # Tk still sends key presses to a focused control after its page is
        # hidden, so move the focus to the sidebar button of the page shown.
        if any(ui.contains(page, focused) for key, page in self.pages.items() if key != name):
            tk.Misc.focus_set(self.nav_buttons[name])
        self.refresh()

    def scroll_page(self, name):
        page = self.add_page(name)
        content = ctk.CTkScrollableFrame(page, fg_color="transparent",
                                        scrollbar_button_color=ui.BORDER,
                                        scrollbar_button_hover_color=ui.MUTED)
        content.pack(fill="both", expand=True)
        self.page_contents[name] = content
        return content

    def build_dashboard(self):
        content = self.scroll_page("Dashboard")
        content.grid_columnconfigure(0, weight=3, uniform="dashboard")
        content.grid_columnconfigure(1, weight=2, uniform="dashboard")
        timer_card = ui.card(content)
        timer_card.grid_columnconfigure(0, weight=2, uniform="timer")
        timer_card.grid_columnconfigure(1, weight=3, uniform="timer")
        right = ctk.CTkFrame(content, fg_color="transparent")
        right.grid_columnconfigure((0, 1), weight=1, uniform="details")
        self.daily_goal_card = DailyGoalCard(right)
        self.progress_stats = ProgressStats(content)

        title = ctk.CTkFrame(timer_card, fg_color="transparent")
        title.grid(row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(13, 6))
        ui.label(title, "Focus timer", 21, True).pack(side="left")
        self.mode_label = ui.label(title, size=12, bold=True, colour_pair=ui.ACCENT,
                                   fg_color=ui.SELECTED, corner_radius=9, padx=10)
        self.mode_label.pack(side="right")
        self.last_kind = None
        face = ctk.CTkFrame(timer_card, height=246, fg_color=ui.TIMER_FACE, corner_radius=16)
        self.progress = ui.TimerRing(face)
        self.progress.place(x=9, y=7, relwidth=1, relheight=1, width=-18, height=-14)
        self.state_label = ui.label(face, size=13, bold=True, colour_pair=ui.MUTED,
                                    fg_color=ui.TIMER_FACE)
        self.state_label.place(relx=0.5, rely=0.66, anchor="center")
        self.clock_font = ctk.CTkFont(family="Consolas", size=49, weight="bold")
        self.countdown = ctk.CTkLabel(face, font=self.clock_font,
                                      text_color=ui.TEXT, fg_color=ui.TIMER_FACE)
        self.countdown.place(relx=0.5, rely=0.45, anchor="center")
        self.timer_face = face
        self.root.bind("<Configure>", self.resize_timer, add="+")
        face.bind("<Configure>", lambda event: self.fit_countdown(self.countdown.cget("text")), add="+")

        form = ctk.CTkFrame(timer_card, fg_color="transparent")
        subject_row = ctk.CTkFrame(form, fg_color="transparent")
        subject_row.pack(fill="x", padx=16, pady=(0, 8))
        ui.label(subject_row, "Subject", 13, bold=True, colour_pair=ui.MUTED).pack(side="left", padx=(0, 8))
        self.subject_entry = ui.entry(subject_row, textvariable=self.subject)
        self.subject_entry.pack(side="left", fill="x", expand=True)
        self.subject_entry.bind("<Return>", self.start_with_subject)
        controls = ctk.CTkFrame(form, fg_color="transparent")
        controls.pack(fill="x", padx=16)
        controls.grid_columnconfigure(0, weight=1)
        self.start_button = ui.button(controls, "Start study", self.start, primary=True, width=88, height=44)
        self.pause_button = ui.button(controls, "Pause", lambda: self.run_action(self.cycle.pause),
                                      primary=True, width=88, height=44)
        self.resume_button = ui.button(controls, "Resume", lambda: self.run_action(self.cycle.resume),
                                       primary=True, width=88, height=44)
        self.reset_button = ui.button(controls, "Reset", self.reset_countdown, width=68, height=44)
        self.skip_button = ui.button(controls, "Skip break", lambda: self.run_action(self.cycle.skip_break),
                                     width=85, height=44)
        self.action_hints = {
            control: ui.label(controls, key, size=12, colour_pair=ui.MUTED)
            for control, key in ((self.start_button, "Space"), (self.pause_button, "Space"),
                                 (self.resume_button, "Space"), (self.reset_button, "Ctrl+R"),
                                 (self.skip_button, "Ctrl+S"))
        }
        self.status = ui.label(form, size=13, colour_pair=ui.MUTED,
                               wraplength=285, justify="center", height=42)
        self.status.pack(fill="x", padx=12, pady=(1, 9))
        self.retry_button = ui.button(form, "Retry history", self.retry_history)

        session = ui.card(right)
        ui.label(session, "Pomodoro cycle", 17, True).pack(anchor="w", padx=16, pady=(13, 5))
        segments = ctk.CTkFrame(session, fg_color="transparent")
        segments.pack(fill="x", padx=14, pady=(4, 0))
        self.segments = []
        for index in range(4):
            segments.grid_columnconfigure(index, weight=1)
            block = ui.label(segments, str(index + 1), 13, True, ui.MUTED,
                             height=30, width=26, corner_radius=8, fg_color=ui.FIELD)
            block.grid(row=0, column=index, sticky="ew", padx=2)
            self.segments.append(block)
        self.cycle_label = ui.label(session, size=12, colour_pair=ui.MUTED)
        self.cycle_label.pack(anchor="w", padx=16, pady=(2, 12))
        self.last_count = None
        self.recent_subjects = RecentSubjects(right, self.choose_subject)
        compact_layout = None

        def arrange(event):
            nonlocal compact_layout
            scale = ctk.ScalingTracker.get_widget_scaling(content)
            compact = event.width / scale < 680
            if compact == compact_layout:
                return
            compact_layout = compact
            if compact:
                timer_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
                face.grid(row=1, column=0, columnspan=1, sticky="ew", padx=(12, 0), pady=(0, 12))
                form.grid(row=1, column=1, columnspan=1, sticky="ew", padx=2, pady=(0, 8))
                right.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
                self.daily_goal_card.grid(row=0, column=0, columnspan=1, sticky="nsew", padx=(0, 6))
                session.grid(row=0, column=1, columnspan=1, sticky="nsew", padx=(6, 0), pady=0)
            else:
                timer_card.grid(row=0, column=0, columnspan=1, sticky="nsew", padx=(0, 12))
                face.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 10))
                form.grid(row=2, column=0, columnspan=2, sticky="ew", padx=2, pady=(0, 6))
                right.grid(row=0, column=1, columnspan=1, sticky="new", pady=0)
                self.daily_goal_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
                session.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=(12, 0))
            self.recent_subjects.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
            self.progress_stats.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 4))

        content.bind("<Configure>", arrange, add="+")

    def resize_timer(self, event):
        if event.widget is self.root:
            scale = ctk.ScalingTracker.get_window_scaling(self.root)
            height = max(158, min(304, round(event.height / scale) - 330))
            if self.timer_face.cget("height") != height:
                self.timer_face.configure(height=height)
                self.fit_countdown(self.countdown.cget("text"))

    def fit_countdown(self, display):
        scale = ctk.ScalingTracker.get_widget_scaling(self.timer_face)
        width = self.timer_face.winfo_width() / scale
        height = min(self.timer_face.cget("height"), width) if width > 1 else self.timer_face.cget("height")
        size = max(12, min(64, int(height / max(4.5, len(display) - 0.5))))
        if self.clock_font.cget("size") != size:
            self.clock_font.configure(size=size)

    def choose_subject(self, subject):
        if self.cycle.phase == "ready":
            self.subject.set(subject)
            self.feedback = ""
            self.refresh()
            tk.Misc.focus_set(self.start_button)

    def build_settings(self):
        content = self.scroll_page("Settings")
        content.grid_columnconfigure((0, 1), weight=1, uniform="settings")

        durations = ui.card(content)
        durations.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        ui.label(durations, "Session durations", 17, True).pack(anchor="w", padx=19, pady=(14, 0))
        ui.label(durations, "Choose a preset, or enter your own whole minutes and apply them.",
                 13, colour_pair=ui.MUTED, wraplength=335, justify="left").pack(anchor="w", padx=19)
        presets = ctk.CTkFrame(durations, fg_color="transparent")
        presets.pack(fill="x", padx=19, pady=(10, 4))
        self.preset_buttons = {}
        for column, (name, *minutes) in enumerate(PRESETS):
            presets.grid_columnconfigure(column, weight=1, uniform="presets")
            caption = f"{name}\n{' · '.join(str(value) for value in minutes)} min"
            preset = ui.button(presets, caption, lambda values=tuple(minutes): self.apply_preset(values),
                               height=52)
            preset.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 8, 0))
            self.preset_buttons[tuple(minutes)] = preset
        fields = ctk.CTkFrame(durations, fg_color="transparent")
        fields.pack(fill="x", padx=19, pady=(8, 0))
        self.duration_entries = []
        captions = (
            ("Study", self.cycle.study_minutes),
            ("Short break", self.cycle.short_break_minutes),
            ("Long break", self.cycle.long_break_minutes),
        )
        for column, (caption, minutes) in enumerate(captions):
            fields.grid_columnconfigure(column, weight=1, uniform="durations")
            padding = (0 if column == 0 else 8, 0)
            ui.label(fields, f"{caption} minutes", 13, colour_pair=ui.MUTED).grid(
                row=0, column=column, sticky="w", padx=padding)
            field = ui.entry(fields)
            field.insert(0, str(minutes))
            field.grid(row=1, column=column, sticky="ew", padx=padding, pady=(2, 0))
            field.bind("<Return>", lambda event: self.apply_durations())
            self.duration_entries.append(field)
        self.apply_button = ui.button(durations, "Apply durations", self.apply_durations,
                                      primary=True)
        self.apply_button.pack(anchor="w", padx=19, pady=(12, 3))
        self.settings_status = ui.label(durations, size=13, colour_pair=ui.MUTED,
                                        wraplength=470, justify="left", height=32)
        self.settings_status.pack(anchor="w", padx=19, pady=(0, 10))
        self.mark_preset()

        behaviour = ui.card(content)
        behaviour.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        ui.label(behaviour, "When a countdown ends", 17, True).pack(anchor="w", padx=19, pady=(14, 0))
        ui.label(behaviour, "Choose what happens when a study session or break reaches 00:00.",
                 13, colour_pair=ui.MUTED, wraplength=335, justify="left").pack(anchor="w", padx=19, pady=(0, 6))
        self.behaviour_switches = {}
        for name, caption in BEHAVIOUR_SWITCHES:
            control = ui.switch(behaviour, caption, lambda name=name: self.toggle_behaviour(name))
            if getattr(self.preferences, name):
                control.select()
            control.pack(anchor="w", padx=19, pady=4)
            self.behaviour_switches[name] = control
        retention = {"Keep all daily backups": 0, "Keep latest 7 backups": 7, "Keep latest 30 backups": 30}

        def select_retention(choice):
            self.preferences = replace(self.preferences, snapshots_to_keep=retention[choice])
            self.behaviour_status.configure(text=self.save_preferences("Applies at next daily backup."))

        menu = ui.dropdown(behaviour, list(retention), select_retention, width=230)
        menu.set(next(name for name, count in retention.items() if count == self.preferences.snapshots_to_keep))
        menu.pack(anchor="w", padx=19, pady=4)
        self.behaviour_status = ui.label(behaviour, size=13, colour_pair=ui.MUTED)
        self.behaviour_status.pack(anchor="w", padx=19, pady=(2, 8))

        appearance = ui.card(content)
        appearance.grid(row=2, column=0, sticky="nsew", padx=(0, 6), pady=(0, 12))
        ui.label(appearance, "Appearance", 17, True).pack(anchor="w", padx=19, pady=(14, 4))
        self.theme_menu = ui.dropdown(appearance, ["Dark", "Light"], self.set_theme, width=145)
        self.theme_menu.set(self.preferences.theme)
        self.theme_menu.pack(anchor="w", padx=19, pady=(4, 5))
        self.appearance_status = ui.label(appearance, size=13, colour_pair=ui.MUTED)
        self.appearance_status.pack(anchor="w", padx=19, pady=(0, 8))

        goal = ui.card(content)
        goal.grid(row=2, column=1, sticky="nsew", padx=(6, 0), pady=(0, 12))
        ui.label(goal, "Study goals", 17, True).pack(anchor="w", padx=19, pady=(14, 0))
        ui.label(goal, "Study minutes per day", 13, colour_pair=ui.MUTED).pack(anchor="w", padx=19)
        goal_row = ctk.CTkFrame(goal, fg_color="transparent")
        goal_row.pack(anchor="w", padx=19, pady=(4, 5))
        self.goal_entry = ui.entry(goal_row, width=85)
        self.goal_entry.insert(0, str(self.preferences.daily_goal))
        self.goal_entry.pack(side="left", padx=(0, 10))
        self.goal_entry.bind("<Return>", lambda event: self.apply_goal())
        self.goal_button = ui.button(goal_row, "Apply goal", self.apply_goal, width=96)
        self.goal_button.pack(side="left")
        ui.label(goal, "Study minutes per week", 13, colour_pair=ui.MUTED).pack(anchor="w", padx=19)
        weekly = ctk.CTkFrame(goal, fg_color="transparent")
        weekly.pack(anchor="w", padx=19, pady=(4, 5))
        self.weekly_entry = ui.entry(weekly, width=85)
        self.weekly_entry.insert(0, str(self.preferences.weekly_goal))
        self.weekly_entry.pack(side="left", padx=(0, 10))
        self.weekly_entry.bind("<Return>", lambda event: self.apply_weekly_goal())
        ui.button(weekly, "Apply week", self.apply_weekly_goal, width=96).pack(side="left")
        self.goal_status = ui.label(goal, size=13, colour_pair=ui.MUTED)
        self.goal_status.pack(anchor="w", padx=19, pady=(0, 8))

        ui.label(appearance, f"FocusTime {APP_VERSION}", 12, colour_pair=ui.MUTED).pack(anchor="w", padx=19, pady=(0, 8))

        shortcuts = ui.card(content)
        shortcuts.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ui.label(shortcuts, "Keyboard shortcuts", 17, True).pack(anchor="w", padx=19, pady=(14, 6))
        keys = ctk.CTkFrame(shortcuts, fg_color="transparent")
        keys.pack(fill="x", padx=19, pady=(0, 14))
        for row, (key, action) in enumerate(SHORTCUTS):
            ui.label(keys, key, 12, True, ui.TEXT, fg_color=ui.FIELD, corner_radius=6,
                     padx=8).grid(row=row, column=0, sticky="w", pady=3)
            ui.label(keys, action, 13, colour_pair=ui.MUTED).grid(
                row=row, column=1, sticky="w", padx=(12, 0))

        wide_layout = None

        def arrange(event):
            nonlocal wide_layout
            wide = event.width / ctk.ScalingTracker.get_widget_scaling(content) >= 820
            if wide == wide_layout:
                return
            wide_layout = wide
            if wide:
                durations.grid(row=0, column=0, columnspan=1, padx=(0, 6))
                behaviour.grid(row=0, column=1, columnspan=1, sticky="nsew", padx=(6, 0))
                shortcuts.grid(row=1, column=0, columnspan=1, rowspan=2, sticky="new", padx=(0, 6))
                appearance.grid(row=1, column=1, padx=(6, 0))
                goal.grid(row=2, column=1)
            else:
                durations.grid(row=0, column=0, columnspan=2, padx=0)
                behaviour.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0)
                shortcuts.grid(row=3, column=0, columnspan=2, rowspan=1, sticky="ew", padx=0)
                appearance.grid(row=2, column=0, padx=(0, 6))
                goal.grid(row=2, column=1)

        content.bind("<Configure>", arrange, add="+")

    def bind_shortcuts(self):
        self.root.bind("<space>", self.press_primary)
        for key in ("r", "R"):
            self.root.bind(f"<Control-{key}>", lambda event: self.press(self.reset_button))
        for key in ("l", "L"):
            self.root.bind(f"<Control-{key}>", self.focus_subject)
        for key in ("s", "S"):
            self.root.bind(f"<Control-{key}>", lambda event: self.press(self.skip_button))
        for number, name in enumerate(self.pages, start=1):
            self.root.bind(f"<Control-Key-{number}>", lambda event, name=name: self.show_page(name))
        # Page Up and Page Down reach content below the last control, such as charts.
        for key, pages in (("<Prior>", -1), ("<Next>", 1)):
            self.root.bind(key, lambda event, pages=pages: ui.scroll_by_pages(
                self.page_contents[self.current_page], pages))

    def focus_subject(self, event):
        if self.cycle.phase == "ready":
            self.show_page("Dashboard")
            self.subject_entry.focus_set()
        return "break"

    def reset_countdown(self):
        timer = self.cycle.timer
        if self.cycle.phase == "studying" and timer.duration_seconds - timer.seconds_left() > 60:
            if not messagebox.askyesno("Reset study session?", "Discard the time studied in this session?",
                                       default="no", parent=self.root):
                return
            # The scheduled refresh can finish this session while the dialog is open.
            if self.cycle.phase != "studying" or self.cycle.timer is not timer:
                return
        self.run_action(self.cycle.reset)

    def press_primary(self, event):
        """Space starts, pauses or resumes, unless the student is typing."""
        if isinstance(event.widget, tk.Entry):
            return None
        for control in (self.start_button, self.pause_button, self.resume_button):
            if self.press(control):
                break
        return "break"

    def press(self, control):
        """Run a timer control only when it is visible and enabled."""
        if control.winfo_manager() and control.cget("state") == "normal":
            control.invoke()
            return True
        return False

    def set_theme(self, theme):
        self.preferences = replace(self.preferences, theme=theme)
        ctk.set_appearance_mode(theme)
        self.progress.draw()
        self.analytics.render()
        self.appearance_status.configure(text=self.save_preferences("Theme saved."))

    def toggle_behaviour(self, name):
        enabled = bool(self.behaviour_switches[name].get())
        self.preferences = replace(self.preferences, **{name: enabled})
        self.behaviour_status.configure(text=self.save_preferences("Saved."))
        if name == "daily_backup" and enabled:
            self.check_daily_backup(date.today())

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

    def apply_weekly_goal(self):
        try:
            goal = parse_minutes(self.weekly_entry.get())
            float(goal * 60)
        except (ValueError, OverflowError):
            message = "Enter a valid positive number of minutes."
        else:
            self.preferences = replace(self.preferences, weekly_goal=goal)
            self.progress_stats.show(self.sessions, self.history_error, date.today(), goal)
            message = self.save_preferences("Weekly goal saved.")
        self.goal_status.configure(text=message)

    def save_preferences(self, message):
        if self.settings_file is not None:
            try:
                write_json(self.settings_file, asdict(self.preferences))
            except OSError as error:
                logger.error("Settings could not be saved: %s", describe(error))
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

    def apply_preset(self, minutes):
        for field, value in zip(self.duration_entries, minutes):
            field.delete(0, "end")
            field.insert(0, str(value))
        self.apply_durations()

    def apply_durations(self):
        if self.apply_button.cget("state") == "disabled":
            return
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
        self.mark_preset()
        self.refresh()

    def mark_preset(self):
        current = (self.cycle.study_minutes, self.cycle.short_break_minutes,
                   self.cycle.long_break_minutes)
        for minutes, control in self.preset_buttons.items():
            chosen = minutes == current
            control.configure(fg_color=ui.SELECTED if chosen else ui.FIELD,
                              text_color=ui.ACCENT if chosen else ui.TEXT,
                              border_color=ui.ACCENT if chosen else ui.BORDER)

    def study_completed(self, subject, minutes):
        if self.history is not None:
            # Date the session by when its countdown reached 00:00, which may
            # be before a sleep that ended after midnight.
            completed_at = self.cycle.completed_at
            self.record_session(subject, minutes,
                                completed_at.date() if completed_at is not None else None)
        self.finished.append("study")

    def break_completed(self):
        self.finished.append("break")

    def countdown_finished(self, kind, woke=False):
        """Alert the student and, if they chose it, start the next countdown.

        Nothing starts by itself just after the computer wakes, because the
        student may not be there: Windows can wake a computer for updates.
        """
        if self.closing:
            return
        if self.preferences.sound:
            ui.play_alert(self.root)
        if self.preferences.bring_to_front:
            self.bring_to_front()
        if woke:
            return
        if kind == "study" and self.preferences.auto_start_breaks:
            self.cycle.start_break()
        elif kind == "break" and self.preferences.auto_start_study:
            self.cycle.start_study()

    def bring_to_front(self):
        state = self.root.state()
        if state == "withdrawn":
            return
        if state == "iconic":
            self.root.deiconify()
        self.root.lift()
        # Staying on top briefly lifts the window above the app in use.
        self.root.attributes("-topmost", True)
        self.root.after(400, self.root.attributes, "-topmost", False)

    def noticed_sleep(self, asleep, paused):
        """Explain a study session that FocusTime paused because the computer slept."""
        minutes = round(asleep / 60)
        logger.info("The computer was asleep for about %d min%s.", minutes,
                    "; the study session was paused" if paused else "")
        if paused:
            self.feedback = "Paused while your computer was asleep. Select Resume to continue."

    def refresh(self):
        # Check for sleep first, so a countdown that ended during it is handled
        # as part of waking up.
        asleep, paused = self.cycle.check_sleep()
        if asleep:
            self.noticed_sleep(asleep, paused)
        self.cycle.phase  # Notice a countdown that reached 00:00.
        while self.finished:
            self.countdown_finished(self.finished.pop(0), woke=bool(asleep))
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
        kind = self.cycle.countdown_kind
        if kind != self.last_kind:
            ink, soft = ui.MODE_STYLES[kind]
            self.progress.set_ink(ink)
            self.mode_label.configure(text_color=ink, fg_color=soft)
            self.last_kind = kind
        if state in ("running", "paused"):
            caption = "Paused" if state == "paused" else mode
            window_title = f"{display} · {caption} — FocusTime"
        elif phase == "break_suggested":
            window_title = f"{mode} — FocusTime"
        else:
            window_title = "FocusTime"
        if window_title != self.window_title:
            self.root.title(window_title)
            self.window_title = window_title
        # Hidden controls that may have the keyboard focus.
        retired_controls = []
        if self.current_page != "Dashboard" and phase != "ready":
            caption = f"Paused {mode.lower()}" if state == "paused" else mode
            timer_text = f"{caption}  ·  {display}   ›"
            if self.timer_link.cget("text") != timer_text:
                self.timer_link.configure(text=timer_text)
            if not self.timer_link.winfo_manager():
                self.timer_link.grid(row=0, column=0, sticky="e", padx=3, pady=(0, 14))
        elif self.timer_link.winfo_manager():
            retired_controls.append(self.timer_link)
            self.timer_link.grid_forget()
        completed = self.cycle.completed_in_cycle
        current = completed if phase == "studying" else None
        if (completed, current) != self.last_count:
            self.cycle_label.configure(text=f"{completed} of 4 study sessions complete")
            for index, block in enumerate(self.segments):
                if index < completed:
                    block.configure(text="✓", fg_color=ui.ACCENT, text_color=ui.ON_ACCENT)
                elif index == current:
                    block.configure(text=str(index + 1), fg_color=ui.SELECTED, text_color=ui.ACCENT)
                else:
                    block.configure(text=str(index + 1), fg_color=ui.FIELD, text_color=ui.MUTED)
            self.last_count = (completed, current)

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
                self.action_hints[control].grid(row=1, column=column, padx=(8 if column else 0, 0))
            elif not enabled and control.winfo_manager():
                retired_controls.append(control)
                control.grid_forget()
                self.action_hints[control].grid_forget()
        availability = (
            (self.subject_entry, phase == "ready"),
            (self.apply_button, can_edit_durations),
            *((field, can_edit_durations) for field in self.duration_entries),
            *((preset, can_edit_durations) for preset in self.preset_buttons.values()),
        )
        for widget, enabled in availability:
            target_state = "normal" if enabled else "disabled"
            if widget.cget("state") != target_state:
                widget.configure(state=target_state)
                if widget is self.subject_entry and not enabled:
                    retired_controls.append(widget)
                elif widget is self.apply_button:
                    widget.configure(fg_color=ui.ACCENT if enabled else ui.FIELD,
                                     hover_color=ui.ACCENT_HOVER if enabled else ui.SELECTED,
                                     text_color=ui.ON_ACCENT if enabled else ui.TEXT)
        if retired_controls:
            # Tk's record of the window's focus, which does not depend on the desktop.
            focused = self.root.focus_lastfor()
            if focused in retired_controls or getattr(focused, "master", None) in retired_controls:
                if self.current_page == "Dashboard":
                    target = next((control for control, enabled, column in actions
                                   if enabled and column == 0), self.root)
                else:
                    target = self.nav_buttons[self.current_page]
                # Keyboard bindings are on the button frame, not its inner label.
                tk.Misc.focus_set(target)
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

    def record_session(self, subject, minutes, completed_on=None):
        completed_on = date.today() if completed_on is None else completed_on
        self.pending_sessions[uuid4().hex] = StudySession(subject, minutes, completed_on)
        self.save_pending_sessions()

    def save_pending_sessions(self):
        for session_id, session in list(self.pending_sessions.items()):
            try:
                self.history.save(session_id, session)
            except OSError as error:
                logger.error("A completed session could not be saved and is kept for "
                             "Retry history: %s", describe(error))
                self.feedback = "Study history could not be saved. Select Retry history."
                self.retry_button.pack(padx=16, pady=(0, 12))
                return False
            del self.pending_sessions[session_id]
        self.retry_button.pack_forget()
        self.reload_history()
        return True

    def check_daily_backup(self, today):
        if (not self.preferences.daily_backup or self.history is None or self.history_error
                or self.pending_sessions or not self.sessions or self.backup_day == today):
            return
        try:
            self.history.daily_snapshot(today, keep=self.preferences.snapshots_to_keep)
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self.behaviour_status.configure(text="Daily backup failed. Check folder access.")
            logger.warning("Daily history backup could not be saved")
        else:
            self.backup_day = today

    def reload_history(self):
        today = date.today()
        try:
            sessions = [] if self.history is None else self.history.load()
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            logger.error("Study history could not be loaded, so it shows as History "
                         "unavailable: %s", describe(error))
            sessions, has_error = [], True
        else:
            has_error = False
        # Equal study totals can come from different records. Remove must use
        # the current record IDs even when their dates, subjects and minutes match.
        if ((sessions, has_error, today) == (self.sessions, self.history_error, self.loaded_on)
                and all(new.session_id == old.session_id for new, old in zip(sessions, self.sessions))):
            return
        self.sessions = sessions
        self.history_error = has_error
        self.loaded_on = today
        self.update_daily_goal()
        self.progress_stats.show(sessions, has_error, today, self.preferences.weekly_goal)
        self.recent_subjects.show(sessions, has_error, self.cycle.phase == "ready")
        self.analytics.set_sessions(sessions, has_error)
        self.history_view.show(sessions, has_error)

        self.check_daily_backup(today)

    def update_daily_goal(self):
        today = date.today()
        minutes = [session.minutes for session in self.sessions if session.completed_on == today]
        self.daily_goal_card.show(sum(minutes), len(minutes), self.preferences.daily_goal,
                                  self.history_error)

    def retry_history(self):
        if self.save_pending_sessions():
            self.feedback = "Study history saved."
        self.refresh()

    def edit_session(self, session):
        dialog = ctk.CTkToplevel(self.root)
        dialog.title("Edit session")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        fields = []
        for label, value in (("Subject", session.subject), ("Minutes", str(session.minutes)),
                             ("Date (YYYY-MM-DD)", session.completed_on.isoformat())):
            ui.label(dialog, label, 13, True).pack(anchor="w", padx=20, pady=(12, 4))
            entry = ui.entry(dialog, width=300)
            entry.insert(0, value)
            entry.pack(padx=20)
            fields.append(entry)
        status = ui.label(dialog, "", 12, colour_pair=ui.DANGER, wraplength=300)
        status.pack(pady=6)

        def save(event=None):
            try:
                self.correct_session(session, *(field.get() for field in fields))
            except (ValueError, OSError, TypeError, KeyError, RecursionError):
                status.configure(text="Check the subject, minutes and date. If the record changed, refresh History.")
                return
            dialog.destroy()
            self.history_view.set_message("Session updated.")

        ui.button(dialog, "Save changes", save, primary=True).pack(pady=(0, 16))
        dialog.bind("<Return>", save)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        fields[0].focus_set()

    def correct_session(self, original, subject, minutes, day):
        completed = date.fromisoformat(day.strip())
        if completed.isoformat() != day.strip() or completed > date.today():
            raise ValueError("Invalid session date")
        duration = parse_minutes(minutes)
        if duration > 1440:
            raise ValueError("A session cannot exceed one day")
        self.history.update(original, StudySession(subject.strip(), duration, completed))
        self.reload_history()

    def remove_session(self, session):
        when = f"{session.completed_on:%d %b %Y}"
        question = (f"Remove {format_minutes(session.minutes)} of {session.subject} "
                    f"from {when}?\n\nYou can undo the last 10 removals until you close FocusTime.")
        if not messagebox.askyesno("Remove session", question, parent=self.root):
            return
        try:
            self.history.delete(session.session_id, expected=session)
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            logger.error("Study record %s could not be removed: %s", session.session_id,
                         describe(error))
            message = "The session could not be removed."
        else:
            self.removals.append(session)
            self.history_view.undo_button.configure(text=f"Undo removal ({len(self.removals)})")
            self.history_view.undo_button.grid(row=8, column=0, sticky="w", padx=18, pady=(0, 12))
            message = f"Removed {session.subject} from {when}."
        self.reload_history()
        self.history_view.set_message(message)

    def undo_remove(self):
        if not self.removals:
            return
        try:
            self.history.recover(self.removals[-1])
        except FileExistsError:
            message = "A record already exists. Nothing was overwritten."
            if len(self.removals) > 1:
                self.removals.rotate(1)
                message += " Press Undo again to try the next removal."
        except (OSError, ValueError):
            message = "Could not undo removal. Check the history folder and retry."
        else:
            self.removals.pop()
            if self.removals:
                self.history_view.undo_button.configure(text=f"Undo removal ({len(self.removals)})")
            else:
                self.history_view.undo_button.grid_remove()
            message = "Session restored."
        self.reload_history()
        self.history_view.set_message(message)

    def show_weekly_report(self):
        view = self.history_view
        subject = view.weekly_options[view.weekly_subject.get()]
        goal = self.preferences.weekly_goal if subject is None else None

        def report(rows, today):
            return weekly_report(rows, today, goal=goal)

        self._show_report("Weekly study report", report, subject)

    def export_monthly_report(self):
        self._export_report("monthly", "%Y-%m", self._monthly_report)

    def export_yearly_report(self):
        year = int(self.history_view.report_year.get())
        self._export_report("yearly", "%Y", yearly_report, min(date.today(), date(year, 12, 31)))

    def _export_report(self, period, pattern, report, today=None):
        today = today or date.today()
        name = filedialog.asksaveasfilename(parent=self.root, defaultextension=".txt",
                                           initialfile=f"FocusTime-{today.strftime(pattern)}.txt",
                                           filetypes=[("Text report", "*.txt")])
        if not name:
            return
        self.reload_history()
        if self.history_error:
            self.history_view.set_message("History unavailable. Check your saved records.")
            return
        path = Path(name)
        try:
            if (path.suffix.lower() != ".txt"
                    or (self.history and path.resolve().is_relative_to(self.history.folder.resolve()))
                    or (self.settings_file and path.resolve() == self.settings_file.resolve())):
                self.history_view.set_message("Choose a .txt file outside the history folder.")
                return
            with atomic_text_writer(path) as stream:
                stream.write(report(self.sessions, today) + "\n")
        except (OSError, ValueError):
            self.history_view.set_message(f"The {period} report could not be saved.")
        else:
            self.history_view.set_message(f"Saved {period} report to {path.name}.")

    def _monthly_report(self, rows, today):
        return monthly_report(rows, today, weekly_goal=self.preferences.weekly_goal)

    def show_monthly_report(self):
        self._show_report("Monthly study report", self._monthly_report)

    def _show_report(self, title, report, subject=None):
        self.reload_history()
        if self.history_error:
            self.history_view.set_message("History unavailable. Check your saved records.")
            return
        rows = self.sessions
        if subject is not None:
            rows = [s for s in rows if s.subject == subject]
            title = f"{title} - {subject}"
        messagebox.showinfo(title, report(rows, date.today()), parent=self.root)

    def backup_history(self):
        if self.history is None or self.pending_sessions:
            self.history_view.set_message("Save pending sessions before backing up.")
            return
        name = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                           initialfile=f"FocusTime-{date.today()}.json",
                                           filetypes=[("History backup", "*.json")])
        if name:
            try:
                path = Path(name)
                if self.settings_file and path.resolve() == self.settings_file.resolve():
                    raise ValueError
                count = self.history.backup(path)
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                self.history_view.set_message("Check history and choose a file outside the app data folder.")
            else:
                self.history_view.set_message(f"Backed up {count} sessions.")

    def restore_history(self):
        name = filedialog.askopenfilename(parent=self.root, filetypes=[
            ("History or CSV", "*.json *.csv"), ("History backup", "*.json"), ("Sessions", "*.csv")])
        if not name or self.history is None:
            return

        def confirm(missing, existing, minutes, first, last):
            preview = f"New sessions: {missing}\nAlready saved: {existing}"
            if missing:
                preview += f"\nNew study time: {format_minutes(minutes)}\nDates: {first} to {last}"
            preview += "\n\nAdd the new sessions?"
            return messagebox.askyesno("Restore history", preview, parent=self.root)

        try:
            path = Path(name)
            if path.suffix.lower() == ".csv":
                count = self.history.import_csv(path, confirm=confirm)
            else:
                count = self.history.restore(path, confirm=confirm)
            if count is None:
                return
        except CsvImportError as error:
            message = str(error)
        except (ValueError, TypeError, KeyError, RecursionError):
            message = "Invalid backup, CSV or conflicting session. Check the file and retry."
        except OSError:
            message = "Restore interrupted. Check the folder and retry to add remaining sessions."
        else:
            message = f"Restored {count} sessions."
        self.reload_history()
        self.history_view.set_message(message)

    def export_history(self, *, filtered=False):
        if filtered:
            if not self.history_view.apply_dates():
                return
            rows = self.history_view.matching_sessions()
            if not rows:
                self.history_view.set_message("No matching sessions to export.")
                return
        else:
            rows = self.sessions
        name = filedialog.asksaveasfilename(
            parent=self.root, title="Export study history", defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"focustime-history-{date.today().isoformat()}.csv",
        )
        if not name:
            return
        path = Path(name)
        try:
            if (path.suffix.lower() != ".csv"
                    or (self.settings_file and path.resolve() == self.settings_file.resolve())
                    or (self.history and path.resolve().is_relative_to(self.history.folder.resolve()))):
                self.history_view.set_message("Choose a .csv file outside the history folder.")
                return
            export_csv(rows, path)
        except OSError as error:
            logger.error("History export to %s failed: %s", path.name, describe(error))
            message = "The history could not be exported."
        else:
            count = len(rows)
            message = f"Exported {count} session{'' if count == 1 else 's'} to {path.name}."
        self.history_view.set_message(message)

    def tick(self):
        """Refresh the timer and schedule one callback for its next refresh."""
        self.refresh()
        if self.loaded_on != date.today():
            self.reload_history()
        self.update_id = self.root.after(100, self.tick)

    def close(self):
        if self.update_id is None:
            return
        # Check for a study that ended since the previous refresh, without
        # sounding an alert or starting another countdown while closing.
        self.closing = True
        self.refresh()
        if self.pending_sessions and not self.save_pending_sessions():
            if not messagebox.askyesno("Unsaved study history",
                                       "Close with unsaved study history?",
                                       parent=self.root):
                self.closing = False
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
    """Run FocusTime from source, with the same log file as the packaged app."""
    data = Path.home() / ".focustime"
    log_file = data / "logs" / "desktop.log"
    diagnostics.configure(log_file)
    root = ctk.CTk()
    diagnostics.report_callback_errors(root, log_file)
    diagnostics.log_startup(root, APP_VERSION)
    FocusTimeApp(root, history=StudyHistory(data / "history"),
                 settings_file=data / "preferences.json")
    root.mainloop()


if __name__ == "__main__":
    main()
