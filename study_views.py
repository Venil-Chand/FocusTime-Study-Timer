"""The daily goal card, progress tiles and saved-session history."""

from calendar import monthrange
from collections import Counter
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import filedialog, messagebox
from itertools import groupby
import tkinter as tk

import customtkinter as ctk

from analytics import format_minutes, study_streak, week_totals
import ui


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


class DailyGoalCard(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, corner_radius=ui.CARD_RADIUS, fg_color=ui.SURFACE,
                         border_color=ui.BORDER, border_width=1)
        heading = ctk.CTkFrame(self, fg_color="transparent")
        heading.pack(fill="x", padx=16, pady=(13, 0))
        ui.label(heading, "Daily goal", 17, True).pack(side="left")
        self.percent = ui.label(heading, size=13, bold=True, colour_pair=ui.ACCENT)
        self.percent.pack(side="right")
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
        fraction = min(1, minutes / goal)
        if has_error:
            percent = ""
        elif minutes >= goal:
            percent = "Goal met ✓"
        else:
            percent = f"{100 * minutes // goal}%"
        self.percent.configure(text=percent)
        self.progress.set(fraction)
        count_text = f"{plural(count, 'session')} completed today"
        self.sessions.configure(text="Study history could not be read." if has_error else count_text)


class ProgressStats(ctk.CTkFrame):
    """Three tiles under the timer: study streak, this week, and all time."""

    TILES = (("streak", "Study streak"), ("week", "This week"), ("total", "All time"))

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.tiles = {}
        last = len(self.TILES) - 1
        for column, (key, caption) in enumerate(self.TILES):
            self.grid_columnconfigure(column, weight=1, uniform="stats")
            tile = ui.card(self)
            tile.grid(row=0, column=column, sticky="nsew",
                      padx=(0 if column == 0 else 6, 0 if column == last else 6))
            ui.label(tile, caption, 12, True, ui.MUTED).pack(anchor="w", padx=16, pady=(12, 0))
            value = ui.label(tile, size=22, bold=True)
            value.pack(anchor="w", padx=16)
            detail = ui.label(tile, size=12, colour_pair=ui.MUTED)
            detail.pack(anchor="w", padx=16, pady=(0, 12))
            self.tiles[key] = (value, detail)

    def show(self, sessions, has_error, today, weekly_goal):
        if has_error:
            for value, detail in self.tiles.values():
                value.configure(text="—")
                detail.configure(text="History unavailable")
            return
        current, best = study_streak(sessions, today)
        this_week, last_week = week_totals(sessions, today)
        counted = [session for session in sessions if session.completed_on <= today]
        streak_detail = f"Best · {plural(best, 'day')}" if best else "Study today to start one"
        if current and not any(session.completed_on == today for session in counted):
            streak_detail += "\nStudy today to keep it"
        texts = {
            "streak": (plural(current, "day"),
                       streak_detail),
            "week": (format_minutes(this_week), f"Last week · {format_minutes(last_week)}\n"
                     f"{this_week * 100 // weekly_goal}% of weekly goal"),
            "total": (format_minutes(sum(session.minutes for session in counted)),
                      plural(len(counted), "session")),
        }
        for key, (value_text, detail_text) in texts.items():
            value, detail = self.tiles[key]
            value.configure(text=value_text)
            detail.configure(text=detail_text)


class RecentSubjects(ctk.CTkFrame):
    """Let the student reuse a subject from one of their latest sessions."""

    def __init__(self, parent, select_subject):
        super().__init__(parent, corner_radius=ui.CARD_RADIUS, fg_color=ui.SURFACE,
                         border_color=ui.BORDER, border_width=1)
        self.select_subject = select_subject
        ui.label(self, "Recent subjects", 17, True).pack(anchor="w", padx=16, pady=(12, 2))
        self.choices = ctk.CTkFrame(self, fg_color="transparent")
        self.choices.pack(fill="x", padx=16, pady=(2, 12))
        self.empty = ui.label(self.choices, size=13, colour_pair=ui.MUTED,
                              wraplength=170, justify="left")
        self.buttons = []

    def show(self, sessions, has_error, enabled):
        for button in self.buttons:
            button.destroy()
        self.empty.pack_forget()
        self.buttons.clear()
        latest = sorted(sessions, key=lambda item: item.completed_on, reverse=True)
        names = list(dict.fromkeys(session.subject for session in latest))[:3]
        if not names:
            text = "History unavailable." if has_error else "Completed subjects will appear here."
            self.empty.configure(text=text)
            self.empty.pack(anchor="w")
        for name in names:
            caption = name if len(name) <= 20 else name[:19] + "…"
            choice = ui.button(self.choices, caption, lambda name=name: self.select_subject(name),
                               anchor="w", width=84)
            choice.pack(fill="x", pady=(4, 0))
            self.buttons.append(choice)
        self.set_enabled(enabled)

    def set_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        for button in self.buttons:
            if button.cget("state") != state:
                button.configure(state=state)


class StudyCalendar(tk.Toplevel):
    """A snapshot of daily minutes, independent of the history search."""

    def __init__(self, parent, sessions, today):
        super().__init__(parent)
        self.today = today
        self.title("Study calendar")
        self.transient(parent)
        self.bind("<Escape>", lambda event: self.destroy())
        self.totals = Counter()
        self.by_subject = {}
        for session in sessions:
            if session.completed_on <= today:
                self.totals[session.completed_on] += session.minutes
                self.by_subject.setdefault(session.subject, Counter())[session.completed_on] += session.minutes
        months = sorted({d.isoformat()[:7] for d in self.totals} | {today.isoformat()[:7]}, reverse=True)
        # Use a native window so rapid close cannot leave delayed CTk title-bar
        # callbacks behind. The content still follows the application theme.
        body = ctk.CTkFrame(self, fg_color=ui.BACKGROUND, corner_radius=0)
        body.pack(fill="both", expand=True)
        controls = ctk.CTkFrame(body, fg_color="transparent")
        controls.pack(pady=(12, 4))
        self.month = ui.dropdown(controls, months, self.render, width=125)
        self.month.pack(side="left", padx=4)
        self.options = {"All subjects": self.totals}
        for name in sorted(self.by_subject, key=str.casefold):
            self.options[f"Subject: {name}"] = self.by_subject[name]
        self.subject = ui.dropdown(controls, list(self.options), lambda _: self.render(self.month.get()),
                                   width=225, dynamic_resizing=False)
        self.subject.pack(side="left", padx=4)
        self.summary = ui.label(body, size=13)
        self.summary.pack()
        self.comparison = ui.label(body, size=12, colour_pair=ui.MUTED)
        self.comparison.pack()
        self.grid_frame = ui.card(body)
        self.grid_frame.pack(padx=12, pady=6)
        ui.label(body, "Minutes per day   ·   1–29   /   30–59   /   60+", 12,
                 colour_pair=ui.MUTED).pack(pady=(0, 8))
        ui.button(body, "Save PNG", self.export_png, height=32).pack(pady=(0, 10))
        self.months = months
        self.bind("<Prior>", lambda event: self.shift_month(1))
        self.bind("<Next>", lambda event: self.shift_month(-1))
        self.bind("<Home>", lambda event: self.shift_month(0))
        self.render(months[0])

    def shift_month(self, step):
        """Move through available months, newest first. Zero returns to today."""
        index = self.months.index(self.month.get()) + step if step else 0
        if 0 <= index < len(self.months):
            self.render(self.months[index])
        return "break"

    def export_png(self):
        name = filedialog.asksaveasfilename(parent=self, defaultextension=".png",
                                            initialfile=f"FocusTime-{self.month.get()}.png",
                                            filetypes=[("PNG image", "*.png")])
        if not name:
            return
        target = Path(name)
        try:
            if target.suffix.lower() != ".png":
                raise ValueError("Expected PNG")
            image = self.calendar_image()
            with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                temporary = Path(stream.name)
            try:
                image.save(temporary, format="PNG")
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        except (ValueError, OSError):
            messagebox.showerror("Calendar", "Choose a writable PNG file.", parent=self)

    def calendar_image(self):
        """Render a full-size calendar independently of screen scaling."""
        from matplotlib.font_manager import findfont
        from PIL import Image, ImageDraw, ImageFont

        month = self.month.get()
        start = date.fromisoformat(month + "-01")
        offset, length = monthrange(start.year, start.month)
        subject = self.subject.get()
        totals = self.options[subject]
        image = Image.new("RGB", (1120, 920), "#ffffff")
        draw = ImageDraw.Draw(image)
        font = findfont("DejaVu Sans")
        small = ImageFont.truetype(font, 22)
        large = ImageFont.truetype(font, 34)
        ink = "#20243f"
        draw.text((42, 32), f"FocusTime  /  {month}", font=large, fill=ink)
        draw.text((1076, 32), self.summary.cget("text"), font=small, fill=ink, anchor="ra")
        label = " ".join(subject.split())
        if len(label) > 64:
            label = label[:63] + "…"
        while draw.textlength(label, font=small) > 1000:
            label = label[:-2] + "…"
        draw.text((42, 89), label, font=small, fill="#5140bf")
        for col, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            draw.text((116 + col * 148, 164), name, anchor="mm", font=small, fill=ink)
        for day in range(1, length + 1):
            row, col = divmod(offset + day - 1, 7)
            x, y = 42 + col * 148, 194 + row * 110
            minutes = totals[start.replace(day=day)]
            level = self.intensity(minutes)
            fill = (ui.FIELD, ui.SELECTED, ui.BREAK_SOFT, ui.ACCENT)[level][0]
            colour = "#ffffff" if level == 3 else ink
            draw.rounded_rectangle((x, y, x + 138, y + 100), radius=14, fill=fill)
            draw.text((x + 12, y + 8), str(day), font=small, fill=colour)
            if minutes:
                draw.text((x + 69, y + 66), str(minutes), anchor="mm", font=large, fill=colour)
        draw.text((42, 870), "Minutes per day    /    1–29     30–59     60+", font=small, fill=ink)
        return image

    @staticmethod
    def intensity(minutes):
        return int(minutes > 0) + int(minutes >= 30) + int(minutes >= 60)

    def render(self, month):
        for widget in self.grid_frame.winfo_children():
            widget.destroy()
        self.month.set(month)
        totals = self.options[self.subject.get()]
        start = date.fromisoformat(month + "-01")
        offset, length = monthrange(start.year, start.month)
        for col, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            ui.label(self.grid_frame, name, 12, True, ui.MUTED).grid(row=0, column=col)
        total = active = 0
        self.cells = {}
        for day in range(1, length + 1):
            minutes = totals[start.replace(day=day)]
            total += minutes
            active += int(minutes > 0)
            level = self.intensity(minutes)
            fill = (ui.FIELD, ui.SELECTED, ui.BREAK_SOFT, ui.ACCENT)[level]
            ink = (ui.MUTED, ui.ACCENT, ui.BREAK, ui.ON_ACCENT)[level]
            value = f"{day}\n{minutes}" if minutes else f"{day}\n–"
            cell = ui.label(self.grid_frame, value, 12, bool(minutes), ink,
                            fg_color=fill, corner_radius=7, width=48, height=39)
            row, col = divmod(offset + day - 1, 7)
            cell.grid(row=row + 1, column=col, padx=3, pady=2)
            self.cells[day] = cell
        comparison = ""
        if start > date.min:
            previous = date.fromordinal(start.toordinal() - 1)
            cutoff = min(self.today.day, previous.day) if start == self.today.replace(day=1) else previous.day
            prior = sum(totals[previous.replace(day=n)] for n in range(1, cutoff + 1))
            delta = total - prior
            change = "No change" if not delta else f"{format_minutes(abs(delta))} {'more' if delta > 0 else 'less'}"
            comparison = f"{previous:%b %Y} (1–{cutoff}): {format_minutes(prior)} · {change}"
        self.comparison.configure(text=comparison)
        self.summary.configure(text=f"{format_minutes(total)} · {plural(active, 'active day')}")


class HistoryView:
    """Saved sessions grouped by day, with search, export and remove."""

    PAGE_SIZE = 50

    def __init__(self, content, refresh_history, remove_session, export_sessions, backup, restore, report, undo, monthly, export_month, edit_session, export_year):
        self.sessions = []
        self.has_error = False
        self.edit_session = edit_session
        self.remove_session = remove_session
        self.root = content.winfo_toplevel()
        self.pending_search = None
        self.page = 0
        self.query = ""

        overview = ui.card(content)
        overview.pack(fill="x", pady=(0, 12))
        overview.grid_columnconfigure(0, weight=1)
        ui.label(overview, "Total time studied", 13, True, ui.MUTED).grid(
            row=0, column=0, sticky="w", padx=18, pady=(12, 0)
        )
        self.total = ui.label(overview, size=32, bold=True)
        self.total.grid(row=1, column=0, sticky="w", padx=18)
        self.count = ui.label(overview, size=13, colour_pair=ui.MUTED)
        self.count.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 12))
        actions = ctk.CTkFrame(overview, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=3, padx=18)
        self.export_button = ui.button(actions, "Export CSV", export_sessions, primary=True, width=108)
        self.export_button.pack(side="left", padx=(0, 8))
        ui.button(actions, "Refresh", refresh_history, width=84).pack(side="left")
        tools = ctk.CTkFrame(overview, fg_color="transparent")
        tools.grid(row=4, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 12))
        self.backup_button = ui.button(tools, "Back up history", backup)
        self.restore_button = ui.button(tools, "Restore / CSV", restore)
        self.backup_button.pack(side="left")

        self.calendar_button = ui.button(tools, "Calendar", self.open_calendar, width=90)
        self.restore_button.pack(side="left", padx=(8, 0))
        self.calendar_button.pack(side="left", padx=(8, 0))
        reports = ctk.CTkFrame(overview, fg_color="transparent")
        reports.grid(row=5, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 12))
        self.report_button = ui.button(reports, "Weekly report", report)
        self.weekly_options = {"All subjects": None}
        self.weekly_subject = ui.dropdown(reports, list(self.weekly_options), lambda _: None,
                                          width=180, dynamic_resizing=False)
        monthly_tools = ctk.CTkFrame(overview, fg_color="transparent")
        monthly_tools.grid(row=6, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 12))
        self.monthly_button = ui.button(monthly_tools, "Monthly report", monthly)
        self.report_button.pack(side="left")
        self.weekly_subject.pack(side="left", padx=(8, 0))
        self.monthly_button.pack(side="left")
        self.export_month_button = ui.button(monthly_tools, "Save monthly report", export_month)
        self.export_month_button.pack(side="left", padx=(8, 0))
        annual = ctk.CTkFrame(overview, fg_color="transparent")
        annual.grid(row=7, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 12))
        self.report_year = ui.dropdown(annual, [str(date.today().year)], lambda _: None, width=110)
        self.report_year.pack(side="left")
        self.export_year_button = ui.button(annual, "Save year", export_year, width=96)
        self.export_year_button.pack(side="left", padx=(8, 0))
        self.undo_button = ui.button(overview, "Undo removal", undo)
        self.message = ui.label(overview, size=13, colour_pair=ui.MUTED, anchor="w",
                                justify="left", wraplength=480)

        self.list_card = ui.card(content)
        self.list_card.pack(fill="x", pady=(0, 6))
        heading = ctk.CTkFrame(self.list_card, fg_color="transparent")
        heading.pack(fill="x", padx=18, pady=(14, 4))
        ui.label(heading, "Completed sessions", 19, True).pack(side="left")
        self.search = ui.entry(heading, width=190, placeholder_text="Search subjects")
        self.search.pack(side="right")
        self.search.bind("<KeyRelease>", self.schedule_search)
        dates = ctk.CTkFrame(self.list_card, fg_color="transparent")
        dates.pack(fill="x", padx=18, pady=6)
        self.date_range = (None, None)
        self.bounds = []
        for caption in ("From", "To"):
            ui.label(dates, caption, 12).pack(side="left", padx=(0, 4))
            field = ui.entry(dates, width=112, placeholder_text="YYYY-MM-DD")
            field.pack(side="left", padx=(0, 8))
            field.bind("<Return>", lambda event: self.apply_dates())
            self.bounds.append(field)
        ui.button(dates, "Apply", self.apply_dates, width=62).pack(side="left")
        ui.button(dates, "Clear", self.clear_dates, width=60).pack(side="left", padx=4)
        self.export_matches = ui.button(tools, "Export matches", lambda: export_sessions(filtered=True),
                                        width=115)
        self.export_matches.pack(side="left", padx=(8, 0))
        page_row = ctk.CTkFrame(self.list_card, fg_color="transparent")
        page_row.pack(fill="x", padx=18, pady=(0, 6))
        self.shown = ui.label(page_row, size=12, colour_pair=ui.MUTED)
        self.shown.pack(side="left")
        self.pager = ctk.CTkFrame(page_row, fg_color="transparent")
        self.newer = ui.button(self.pager, "Newer", lambda: self.move_page(-1), width=70)
        self.older = ui.button(self.pager, "Older", lambda: self.move_page(1), width=70)
        self.newer.pack(side="left", padx=(0, 6))
        self.older.pack(side="left")
        self.body = ctk.CTkFrame(self.list_card, fg_color="transparent")
        self.body.pack(fill="x", padx=18, pady=(2, 16))
        self.body.grid_columnconfigure(0, weight=1)
        self.widgets = []
        self.entries = []

    def open_calendar(self):
        if self.has_error:
            self.set_message("History unavailable. Check your saved records.")
            return
        return StudyCalendar(self.root, self.sessions, date.today())

    def show(self, sessions, has_error):
        current = date.today().year
        years = {current, current - 1}
        years.update(s.completed_on.year for s in sessions if s.completed_on.year < current)
        options = [str(year) for year in sorted(years, reverse=True)]
        self.report_year.configure(values=options)
        if self.report_year.get() not in options:
            self.report_year.set(options[0])
        self.sessions = sessions
        self.has_error = has_error
        self.total.configure(text="Unavailable" if has_error else
                             format_minutes(sum(session.minutes for session in sessions)))
        self.count.configure(text="" if has_error else
                             f"{plural(len(sessions), 'completed session')} across all subjects")
        selected = self.weekly_subject.get()
        names = sorted({s.subject for s in sessions}, key=lambda name: (name.casefold(), name))
        self.weekly_options = {"All subjects": None, **{f"Subject: {name}": name for name in names}}
        self.weekly_subject.configure(values=list(self.weekly_options))
        self.weekly_subject.set(selected if selected in self.weekly_options else "All subjects")
        can_export = bool(sessions) and not has_error
        self.export_button.configure(state="normal" if can_export else "disabled",
                                     fg_color=ui.ACCENT if can_export else ui.FIELD)
        self.render()

    def set_message(self, text):
        self.message.configure(text=text)
        if text:
            self.message.grid(row=3, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 12))
        else:
            self.message.grid_forget()

    def clear_dates(self):
        for field in self.bounds:
            field.delete(0, "end")
        self.apply_dates()

    def apply_dates(self):
        try:
            values = [field.get().strip() for field in self.bounds]
            start, end = [date.fromisoformat(text) if text else None for text in values]
            if any(day and day.isoformat() != text for day, text in zip((start, end), values)):
                raise ValueError
        except ValueError:
            self.set_message("Use YYYY-MM-DD or leave either date blank.")
            return False
        if start and end and start > end:
            self.set_message("From must be on or before To.")
            return False
        self.date_range = start, end
        self.page = 0
        self.set_message("")
        self.render()
        return True

    def matching_sessions(self):
        start, end = self.date_range
        query = self.search.get().strip().casefold()
        return [s for s in self.sessions if query in s.subject.casefold()
                and (not start or s.completed_on >= start)
                and (not end or s.completed_on <= end)]

    def schedule_search(self, event=None):
        # Wait for a pause in typing so each key press does not rebuild the list.
        if self.pending_search is not None:
            self.root.after_cancel(self.pending_search)
        self.pending_search = self.root.after(200, self.run_search)

    def run_search(self):
        self.pending_search = None
        self.render()

    def move_page(self, step):
        self.page += step
        self.render()

    def remove_buttons(self):
        return [remove for _, _, remove in self.entries if remove is not None]

    def render(self):
        # Rebuilding the list destroys the Remove button that has the keyboard
        # focus, and Tk would then give the focus to the window. Remember the
        # button's place and focus the one that takes it, or the search field.
        buttons = self.remove_buttons()
        focused = self.root.focus_lastfor()
        place = next((index for index, button in enumerate(buttons) if button is focused), None)
        self.build_list()
        if place is not None:
            buttons = self.remove_buttons()
            if buttons:
                tk.Misc.focus_set(buttons[min(place, len(buttons) - 1)])
            else:
                self.search.focus_set()

    def build_list(self):
        for widget in self.widgets:
            widget.destroy()
        self.widgets.clear()
        self.entries.clear()
        query = self.search.get().strip()
        if self.query != query.casefold():
            self.query = query.casefold()
            self.page = 0
        matches = self.matching_sessions()
        last_page = max(0, (len(matches) - 1) // self.PAGE_SIZE)
        self.page = max(0, min(self.page, last_page))
        start = self.page * self.PAGE_SIZE
        stop = min(start + self.PAGE_SIZE, len(matches))
        if last_page:
            self.pager.pack(side="right")
            self.newer.configure(state="normal" if self.page > 0 else "disabled")
            self.older.configure(state="normal" if self.page < last_page else "disabled")
        else:
            self.pager.pack_forget()
        if self.has_error:
            empty, shown = "Study history could not be read.", ""
        elif not self.sessions:
            empty, shown = "Finish a study session to see it here.", ""
        elif not matches:
            empty, shown = "No sessions match your search.", ""
        else:
            empty = None
            shown = plural(len(matches), "matching session") if query or any(self.date_range) else "Newest first"
            if last_page:
                page_range = str(stop) if start + 1 == stop else f"{start + 1}–{stop}"
                shown = f"Showing {page_range} of {len(matches)}"
        self.shown.configure(text=shown)
        if empty is not None:
            self.add(ui.label(self.body, empty, colour_pair=ui.MUTED),
                     row=0, column=0, columnspan=3, sticky="w", padx=6, pady=(4, 2))
            return

        day_minutes, day_count = Counter(), Counter()
        for session in matches:
            day_minutes[session.completed_on] += session.minutes
            day_count[session.completed_on] += 1
        latest = sorted(matches, key=lambda session: session.completed_on, reverse=True)
        row = 0
        for day, group in groupby(latest[start:stop], key=lambda session: session.completed_on):
            header = ctk.CTkFrame(self.body, fg_color=ui.SELECTED, corner_radius=10)
            self.add(header, row=row, column=0, sticky="ew",
                     pady=(14 if row else 0, 4))
            ui.label(header, f"{day:%a %d %b %Y}", 13, True, ui.ACCENT).pack(side="left", padx=12, pady=5)
            ui.label(header, f"{format_minutes(day_minutes[day])} · "
                     f"{plural(day_count[day], 'session')}", 12,
                     colour_pair=ui.MUTED).pack(side="right", padx=10)
            row += 1
            for session in group:
                record = ctk.CTkFrame(self.body, fg_color=ui.FIELD, corner_radius=10)
                self.add(record, row=row, column=0, sticky="ew", pady=(0, 4))
                record.grid_columnconfigure(0, weight=1)
                record.grid_columnconfigure(2, minsize=76)
                subject = ui.label(record, session.subject, 14, bold=True,
                                   anchor="w", justify="left", wraplength=230)
                subject.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=6)
                duration = ui.label(record, format_minutes(session.minutes), 13,
                                    bold=True, colour_pair=ui.MUTED)
                duration.grid(row=0, column=1, sticky="e", padx=(0, 8))
                remove = None
                if session.session_id is not None:
                    ui.button(record, "Edit", lambda item=session: self.edit_session(item),
                              width=52, height=28).grid(row=0, column=2, sticky="e", padx=4)
                    remove = ui.button(
                        record, "Remove", lambda session=session: self.remove_session(session),
                        width=70, height=28, fg_color="transparent", border_width=0,
                        hover_color=ui.SURFACE, text_color=ui.MUTED,
                        font=("Segoe UI", 12, "bold"),
                    )
                    # Stay quiet in the list and turn red only when pointed at.
                    remove.bind("<Enter>", lambda event, control=remove:
                                control.configure(text_color=ui.DANGER))
                    remove.bind("<Leave>", lambda event, control=remove:
                                control.configure(text_color=ui.MUTED))
                    remove.grid(row=0, column=3, sticky="e", padx=(0, 6))
                self.entries.append((session, subject, remove))
                row += 1

    def add(self, widget, **grid):
        widget.grid(**grid)
        self.widgets.append(widget)
