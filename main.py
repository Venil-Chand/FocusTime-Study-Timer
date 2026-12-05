"""Tkinter interface for the FocusTime study timer."""

from datetime import date
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from uuid import uuid4

from analytics import AnalyticsView
from history import StudyHistory, StudySession
from pomodoro import PomodoroCycle
from timer import format_mmss


class FocusTimeApp:
    def __init__(self, root, cycle=None, history=None):
        self.root = root
        self.cycle = PomodoroCycle() if cycle is None else cycle
        self.feedback = ""
        self.last_phase = self.cycle.phase
        self.history = history
        self.pending_sessions = {}
        if history is not None:
            self.cycle.on_study_completed = self.record_session

        root.title("FocusTime")
        root.minsize(480, 530)
        root.configure(background="#edf2f7")
        root.protocol("WM_DELETE_WINDOW", self.close)

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background="#edf2f7")
        style.configure("TLabel", background="#edf2f7", foreground="#182b42",
                        font=("Segoe UI", 11))
        style.configure("TButton", font=("Segoe UI", 10), padding=(10, 6))
        style.configure("Start.TButton", background="#175578", foreground="white")
        style.map("Start.TButton", background=[("disabled", "#d4dce6"),
                                               ("active", "#104262")],
                  foreground=[("disabled", "#49596b")])
        style.configure("Horizontal.TProgressbar", background="#217399",
                        troughcolor="#d4dce6")
        style.configure("TLabelframe", background="#edf2f7")
        style.configure("TLabelframe.Label", background="#edf2f7",
                        foreground="#182b42", font=("Segoe UI", 10, "bold"))

        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True)
        panel = ttk.Frame(notebook, padding=(28, 20))
        notebook.add(panel, text="Timer")
        self.analytics = None
        if history is not None:
            self.analytics = AnalyticsView(notebook, history)
            notebook.add(self.analytics, text="Analytics")
        ttk.Label(panel, text="FocusTime", font=("Segoe UI", 23, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Subject").pack(anchor="w", pady=(12, 2))
        self.subject = tk.StringVar(root, value=self.cycle.subject)
        self.subject_entry = ttk.Entry(panel, textvariable=self.subject)
        self.subject_entry.pack(fill="x")

        self.mode_label = ttk.Label(panel, font=("Segoe UI", 12, "bold"))
        self.mode_label.pack(pady=(16, 0))
        self.countdown = ttk.Label(panel, font=("Consolas", 50, "bold"))
        self.countdown.pack()
        self.progress = ttk.Progressbar(panel, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 6))
        self.cycle_label = ttk.Label(panel)
        self.cycle_label.pack()

        controls = ttk.Frame(panel)
        controls.pack(pady=(12, 4))
        self.start_button = ttk.Button(controls, style="Start.TButton",
                                       command=self.start)
        self.start_button.pack(side="left", padx=3)
        self.pause_button = self.add_button(controls, "Pause", self.cycle.pause)
        self.resume_button = self.add_button(controls, "Resume", self.cycle.resume)
        self.reset_button = self.add_button(controls, "Reset", self.cycle.reset)
        self.skip_button = ttk.Button(
            panel, text="Skip break",
            command=lambda: self.run_action(self.cycle.skip_break),
        )
        self.skip_button.pack()

        self.status = ttk.Label(panel, wraplength=410, justify="left")
        self.status.pack(fill="x", pady=(6, 8))

        settings = ttk.LabelFrame(panel, text="Durations in minutes", padding=8)
        settings.pack(fill="x")
        self.duration_entries = []
        durations = (
            ("Study", self.cycle.study_minutes),
            ("Short break", self.cycle.short_break_minutes),
            ("Long break", self.cycle.long_break_minutes),
        )
        for column, (label, minutes) in enumerate(durations):
            ttk.Label(settings, text=label).grid(row=0, column=column, sticky="w", padx=4)
            entry = ttk.Entry(settings, width=8)
            entry.insert(0, str(minutes))
            entry.grid(row=1, column=column, sticky="w", padx=4)
            self.duration_entries.append(entry)
        self.apply_button = ttk.Button(settings, text="Apply", command=self.apply_durations)
        self.apply_button.grid(row=1, column=3, padx=4)
        self.retry_button = ttk.Button(panel, text="Retry history", command=self.retry_history)

        self.subject_entry.focus_set()
        self.tick()

    def add_button(self, parent, label, action):
        button = ttk.Button(parent, text=label, command=lambda: self.run_action(action))
        button.pack(side="left", padx=3)
        return button

    def run_action(self, action):
        self.feedback = ""
        action()
        self.refresh()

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
            self.cycle.set_durations(*(entry.get() for entry in self.duration_entries))
        except ValueError as error:
            self.feedback = str(error)
        else:
            self.feedback = "Durations saved."
        self.refresh()

    def refresh(self):
        phase = self.cycle.phase
        state = self.cycle.timer_state
        timer = self.cycle.timer
        remaining = timer.seconds_left()
        self.countdown.configure(text=format_mmss(remaining))
        self.progress.configure(maximum=timer.duration_seconds,
                                value=timer.duration_seconds - remaining)
        self.mode_label.configure(text=self.cycle.mode_label)
        self.cycle_label.configure(
            text=f"{self.cycle.completed_in_cycle} of 4 study sessions complete"
        )

        self.start_button.configure(text="Start break" if phase in
                                    ("break_suggested", "on_break") else "Start")
        self.start_button.state(["!disabled" if state == "ready" else "disabled"])
        self.pause_button.state(["!disabled" if state == "running" else "disabled"])
        self.resume_button.state(["!disabled" if state == "paused" else "disabled"])
        self.reset_button.state(["!disabled" if state in ("running", "paused") else "disabled"])
        self.skip_button.state(["!disabled" if phase in
                                ("break_suggested", "on_break") else "disabled"])
        self.subject_entry.state(["!disabled" if phase == "ready" else "disabled"])

        can_edit_durations = phase in ("ready", "break_suggested")
        for widget in [*self.duration_entries, self.apply_button]:
            widget.state(["!disabled" if can_edit_durations else "disabled"])

        if self.last_phase == "on_break" and phase == "ready" and not self.feedback:
            self.feedback = "Back to study. Start when you’re ready."
        self.last_phase = phase
        message = self.cycle.status_message
        if phase == "on_break" and state == "paused":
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
                self.retry_button.pack(fill="x", pady=(6, 0))
                return False
            del self.pending_sessions[session_id]
        self.retry_button.pack_forget()
        self.analytics.reload()
        return True

    def retry_history(self):
        if self.save_pending_sessions():
            self.feedback = "Study history saved."
        self.refresh()

    def tick(self):
        """Refresh the display and schedule a single successor callback."""
        self.refresh()
        if self.analytics is not None and self.analytics.loaded_on != date.today():
            self.analytics.reload()
        self.update_id = self.root.after(100, self.tick)

    def close(self):
        if self.update_id is not None:
            # Check the clock once more before closing, in case a study just ended.
            self.refresh()
            if self.pending_sessions and not self.save_pending_sessions():
                self.refresh()
                if not messagebox.askyesno("Unsaved study history",
                                           "Close with unsaved study history?",
                                           parent=self.root):
                    return
            self.root.after_cancel(self.update_id)
            self.update_id = None
            self.root.destroy()


def main():
    root = tk.Tk()
    FocusTimeApp(root, history=StudyHistory(Path.home() / ".focustime" / "history"))
    root.mainloop()


if __name__ == "__main__":
    main()
