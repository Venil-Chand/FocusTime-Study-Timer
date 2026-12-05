"""Calculate study totals and draw the analytics dashboard."""

from collections import Counter
from datetime import date, timedelta
import tkinter as tk
from tkinter import ttk


def study_totals(sessions, today, subject=None):
    """Return daily and monthly time series, totals, and subject comparison."""
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    current_month = today.year * 12 + today.month - 1
    months = [divmod(current_month - offset, 12) for offset in range(5, -1, -1)]
    daily = Counter()
    monthly = Counter()
    subjects = Counter()
    session_count = 0
    for session in sessions:
        if session.completed_on <= today:
            subjects[session.subject] += session.minutes
            if subject is None or session.subject == subject:
                day = session.completed_on
                daily[day] += session.minutes
                monthly[day.year, day.month - 1] += session.minutes
                session_count += 1
    return {
        "today": daily[today],
        "month": monthly[today.year, today.month - 1],
        "sessions": session_count,
        "daily": [(day.strftime("%a"), daily[day]) for day in days],
        "monthly": [(date(year, month + 1, 1).strftime("%b '%y"),
                     monthly[year, month]) for year, month in months],
        "subjects": sorted(subjects.items(), key=lambda item: (-item[1], item[0].casefold())),
    }


def format_minutes(minutes):
    hours, remainder = divmod(minutes, 60)
    return f"{hours}h {remainder:02d}m" if hours else f"{remainder} min"


class BarChart(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, height=116, width=440, background="white",
                         highlightthickness=0)
        self.bars = []
        self.bind("<Configure>", self.draw)

    def show(self, bars):
        self.bars = bars
        self.draw()

    def draw(self, event=None):
        self.delete("all")
        if not self.bars:
            return
        width = max(1, self.winfo_width() - 24)
        slot = width / len(self.bars)
        maximum = max(1, *(minutes for _, minutes in self.bars))
        self.create_line(12, 88, width + 12, 88, fill="#a9b9cb")
        for index, (label, minutes) in enumerate(self.bars):
            center = 12 + slot * (index + 0.5)
            height = 52 * (minutes / maximum)
            half_bar = slot * 0.28
            if minutes:
                self.create_rectangle(center - half_bar, 88 - height,
                                      center + half_bar, 88, fill="#217399", outline="")
            self.create_text(center, 77 - height, text=format_minutes(minutes),
                             fill="#182b42", font=("Segoe UI", 9))
            self.create_text(center, 102, text=label, fill="#182b42",
                             font=("Segoe UI", 9))


class AnalyticsView(ttk.Frame):
    def __init__(self, parent, history):
        super().__init__(parent, padding=(20, 12))
        self.history = history
        self.sessions = []
        self.loaded_on = None
        self.subjects = []

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Subject").pack(side="left", padx=(0, 8))
        self.filter = ttk.Combobox(toolbar, state="readonly", width=21)
        self.filter.pack(side="left", fill="x", expand=True)
        self.filter.bind("<<ComboboxSelected>>", self.render)
        ttk.Button(toolbar, text="Refresh", command=self.reload).pack(side="left", padx=(8, 0))

        self.summary = ttk.Label(self, font=("Segoe UI", 11, "bold"))
        self.summary.pack(anchor="w", pady=(8, 2))
        self.message = ttk.Label(self, wraplength=400)
        self.message.pack(anchor="w")

        ttk.Label(self, text="Daily study · Last 7 days").pack(anchor="w", pady=(6, 2))
        self.daily = BarChart(self)
        self.daily.pack(fill="x")
        ttk.Label(self, text="Monthly study · Last 6 months").pack(anchor="w", pady=(6, 2))
        self.monthly = BarChart(self)
        self.monthly.pack(fill="x")

        ttk.Label(self, text="Subject comparison · All time").pack(anchor="w", pady=(6, 2))
        comparison = ttk.Frame(self)
        comparison.pack(fill="both", expand=True)
        self.comparison = ttk.Treeview(comparison, columns=("subject", "time"),
                                       show="headings", height=3)
        self.comparison.heading("subject", text="Subject")
        self.comparison.heading("time", text="Study time")
        self.comparison.column("subject", width=260)
        self.comparison.column("time", width=100, anchor="e", stretch=False)
        scrollbar = ttk.Scrollbar(comparison, command=self.comparison.yview)
        self.comparison.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.comparison.pack(side="left", fill="both", expand=True)
        self.reload()

    def reload(self):
        selected = self.selected_subject()
        self.loaded_on = date.today()
        try:
            self.sessions = self.history.load()
        except (OSError, ValueError, KeyError, TypeError):
            self.has_error = True
            self.sessions = []
        else:
            self.has_error = False
        self.subjects = sorted({session.subject for session in self.sessions}, key=str.casefold)
        self.filter.configure(values=["All subjects", *(f"Subject: {name}" for name in self.subjects)])
        self.filter.current(self.subjects.index(selected) + 1 if selected in self.subjects else 0)
        self.render()

    def selected_subject(self):
        index = self.filter.current()
        return self.subjects[index - 1] if index > 0 else None

    def render(self, event=None):
        totals = study_totals(self.sessions, date.today(), self.selected_subject())
        if self.has_error:
            self.summary.configure(text="Study totals unavailable")
            self.message.configure(text="History could not be read. Select Refresh to retry.")
            self.daily.show([])
            self.monthly.show([])
        else:
            self.summary.configure(
                text=f"Today  {format_minutes(totals['today'])}     "
                f"This month  {format_minutes(totals['month'])}     "
                f"Sessions  {totals['sessions']}"
            )
            self.message.configure(text="" if totals["sessions"] else "No completed sessions yet.")
            self.daily.show(totals["daily"])
            self.monthly.show(totals["monthly"])
        for row in self.comparison.get_children():
            self.comparison.delete(row)
        for subject, minutes in totals["subjects"]:
            self.comparison.insert("", "end", values=(subject, format_minutes(minutes)))
