"""The daily goal card and saved-session list."""

import customtkinter as ctk

from analytics import format_minutes
import ui


class DailyGoalCard(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, corner_radius=16, fg_color=ui.SURFACE,
                         border_color=ui.BORDER, border_width=1)
        ui.label(self, "Daily goal", 17, True).pack(anchor="w", padx=16, pady=(13, 0))
        self.time = ui.label(self, size=26, bold=True)
        self.time.pack(anchor="w", padx=16, pady=(2, 0))
        self.target = ui.label(self, size=12, colour_pair=ui.MUTED)
        self.target.pack(anchor="w", padx=16)
        self.progress = ctk.CTkProgressBar(self, height=8, fg_color=ui.BORDER,
                                           progress_color=ui.ACCENT)
        self.progress.pack(fill="x", padx=16, pady=(7, 6))
        self.sessions = ui.label(self, size=12, colour_pair=ui.MUTED)
        self.sessions.pack(anchor="w", padx=16, pady=(0, 12))

    def show(self, minutes, count, goal, has_error):
        self.time.configure(text="Unavailable" if has_error else format_minutes(minutes))
        self.target.configure(text=f"Today's target · {format_minutes(goal)}")
        self.progress.set(min(1, minutes / goal))
        count_text = f"{count} session{'s' if count != 1 else ''} completed today"
        self.sessions.configure(text="Study history could not be read." if has_error else count_text)


class HistoryView:
    def __init__(self, content, refresh_history):
        overview = ui.card(content)
        overview.pack(fill="x", pady=(0, 12))
        ui.label(overview, "Total time studied", 14, True).grid(
            row=0, column=0, sticky="w", padx=18, pady=(12, 0)
        )
        self.total = ui.label(overview, size=27, bold=True)
        self.total.grid(row=1, column=0, sticky="w", padx=18)
        self.count = ui.label(overview, size=13, colour_pair=ui.MUTED)
        self.count.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 12))
        overview.grid_columnconfigure(0, weight=1)
        ui.button(overview, "Refresh", refresh_history).grid(
            row=0, column=1, rowspan=3, padx=18
        )

        self.list_card = ui.card(content)
        self.list_card.pack(fill="x", pady=(0, 6))
        self.list_card.grid_columnconfigure(0, weight=1)
        ui.label(self.list_card, "Recent completed sessions", 17, True).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(12, 4)
        )
        for column, heading in enumerate(("Subject", "Date", "Duration")):
            ui.label(self.list_card, heading, 13, True, ui.MUTED).grid(
                row=1, column=column, sticky="w", padx=18, pady=(0, 6)
            )
        self.rows = []

    def show(self, sessions, has_error):
        self.total.configure(text="Unavailable" if has_error else
                             format_minutes(sum(session.minutes for session in sessions)))
        self.count.configure(text="" if has_error else
                             f"{len(sessions)} completed sessions across all subjects")
        for widget in self.rows:
            widget.destroy()
        self.rows.clear()
        if not sessions:
            text = ("Study history could not be read." if has_error else
                    "Finish a study session to see it here.")
            empty = ui.label(self.list_card, text, colour_pair=ui.MUTED)
            empty.grid(row=2, column=0, columnspan=3, sticky="w", padx=18, pady=(4, 14))
            self.rows.append(empty)
            return
        latest = sorted(sessions, key=lambda session: session.completed_on, reverse=True)[:50]
        for row, session in enumerate(latest, start=2):
            day = session.completed_on
            values = (session.subject, f"{day:%d %b %Y}", format_minutes(session.minutes))
            for column, value in enumerate(values):
                cell = ui.label(self.list_card, value, 13, anchor="w", justify="left",
                                wraplength=270 if column == 0 else 0)
                cell.grid(row=row, column=column, sticky="ew", padx=18, pady=(0, 5))
                self.rows.append(cell)
