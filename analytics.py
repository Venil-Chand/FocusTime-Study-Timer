"""Study totals and the interactive Matplotlib analytics view."""

from calendar import monthrange
from collections import Counter
from datetime import date, timedelta

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

import ui


def month_number(day):
    return (day.year - 1) * 12 + day.month - 1


def month_start(number):
    year, month = divmod(number, 12)
    return date(year + 1, month + 1, 1)


def study_totals(sessions, today, subject=None):
    """Return daily and monthly time series, totals, and subject comparison."""
    days = [date.fromordinal(number)
            for number in range(max(1, today.toordinal() - 6), today.toordinal() + 1)]
    current_month = month_number(today)
    months = range(max(0, current_month - 5), current_month + 1)
    daily, monthly, subjects = Counter(), Counter(), Counter()
    session_count = 0
    for session in sessions:
        day = session.completed_on
        if day <= today:
            subjects[session.subject] += session.minutes
            if subject is None or session.subject == subject:
                daily[day] += session.minutes
                monthly[month_number(day)] += session.minutes
                session_count += 1
    return {
        "today": daily[today],
        "month": monthly[current_month],
        "sessions": session_count,
        "daily": [(day.strftime("%a"), daily[day]) for day in days],
        "monthly": [(month_start(number).strftime("%b '%y"), monthly[number]) for number in months],
        "subjects": ranked_subjects(subjects),
    }


def ranked_subjects(minutes_by_subject):
    return sorted(minutes_by_subject.items(), key=lambda item: (-item[1], item[0].casefold(), item[0]))


def period_report(sessions, today, selected, by_month, subject=None):
    """Get trend buckets and totals for the exact day or calendar month selected."""
    if by_month:
        start = selected.replace(day=1)
        end = (month_start(month_number(start) + 1) - timedelta(days=1)
               if month_number(start) < month_number(date.max) else date.max)
        bucket = "monthly"
    else:
        start = end = selected
        bucket = "daily"
    end = min(end, today)
    rows = [session for session in sessions if start <= session.completed_on <= end
            and (subject is None or session.subject == subject)]
    subject_minutes = Counter()
    for session in rows:
        subject_minutes[session.subject] += session.minutes
    return {
        "minutes": sum(subject_minutes.values()),
        "count": len(rows),
        "trend": study_totals(sessions, end, subject)[bucket],
        "subjects": ranked_subjects(subject_minutes),
    }


def study_streak(sessions, today):
    """Return (current, best) runs of days in a row with a completed session.

    Today's streak stays alive until the end of today, so a student who
    studied yesterday but not yet today still sees their streak.
    """
    days = sorted({session.completed_on for session in sessions
                   if session.completed_on <= today})
    return _streak_from_days(days, today)


def _streak_from_days(days, today):
    """Compute current and best streaks from sorted distinct dates through today."""
    best = run = 0
    previous = None
    for day in days:
        run = run + 1 if previous is not None and (day - previous).days == 1 else 1
        best = max(best, run)
        previous = day
    current = run if previous is not None and (today - previous).days <= 1 else 0
    return current, best


def week_totals(sessions, today):
    """Return study minutes for this week so far and all of last week.

    Weeks start on Monday.
    """
    monday = today - timedelta(days=today.weekday())
    previous_monday = date.fromordinal(max(1, monday.toordinal() - 7))
    this_week = last_week = 0
    for session in sessions:
        day = session.completed_on
        if monday <= day <= today:
            this_week += session.minutes
        elif previous_monday <= day < monday:
            last_week += session.minutes
    return this_week, last_week


def yearly_report(sessions, today):
    """Summarize the current calendar year through today, including inactive months."""
    minutes = Counter()
    previous = 0
    subjects = Counter()
    sessions_per_month = Counter()
    days = Counter()
    for session in sessions:
        day = session.completed_on
        if day.year == today.year - 1 and (day.month, day.day) <= (today.month, today.day):
            previous += session.minutes
        if day.year == today.year and day <= today:
            minutes[day.month] += session.minutes
            subjects[session.subject] += session.minutes
            sessions_per_month[day.month] += 1
            days[day] += session.minutes
    active = Counter(day.month for day in days)
    lines = [f"FocusTime | {today.year:04d}-01-01 to {today.isoformat()}",
             f"Study time: {format_minutes(sum(minutes.values()))}",
             f"Sessions: {sum(sessions_per_month.values())} | Active days: {len(days)}",
             "", "Month | Study time | Sessions | Active days"]
    _, longest = _streak_from_days(sorted(days), today)
    lines.insert(3, f"Longest streak: {longest} {'day' if longest == 1 else 'days'}")
    if today.year > 1:
        delta = sum(minutes.values()) - previous
        lines.insert(3, f"Prior year through same month/day: {format_minutes(previous)} "
                        f"(change: {delta:+d} min)")
    if days:
        best = min(days, key=lambda day: (-days[day], day))
        lines.insert(3, f"Best day: {best.isoformat()} | {format_minutes(days[best])}")
        total = sum(sessions_per_month.values())
        reached = [str(n) for n in (10, 50, 100, 250, 500, 1000) if total >= n]
        if reached:
            lines.insert(4, "Session milestones reached: " + ", ".join(reached))
    for month in range(1, today.month + 1):
        lines.append(f"{today.year:04d}-{month:02d} | {format_minutes(minutes[month])} | "
                     f"{sessions_per_month[month]} | {active[month]}")
    if subjects:
        lines.extend(["", "Annual study time by subject"])
        for subject, total in ranked_subjects(subjects):
            lines.append(f"{subject}: {format_minutes(total)}")
    return "\n".join(lines)


def monthly_report(sessions, today, weekly_goal=None):
    """Summarize the current month through today, excluding future records."""
    start = today.replace(day=1)
    previous_end = start - timedelta(days=1) if start > date.min else None
    previous = 0
    if previous_end:
        previous_start = previous_end.replace(day=1)
        previous_end = previous_end.replace(day=min(today.day, previous_end.day))
    days, subjects = Counter(), Counter()
    year_days = Counter()
    count = 0
    for session in sessions:
        if session.completed_on.year == today.year and session.completed_on <= today:
            year_days[session.completed_on] += session.minutes
        if start <= session.completed_on <= today:
            days[session.completed_on] += session.minutes
            subjects[session.subject] += session.minutes
            count += 1
        elif previous_end and previous_start <= session.completed_on <= previous_end:
            previous += session.minutes
    lines = [f"{start.isoformat()} to {today.isoformat()}",
             f"Month to date: {format_minutes(sum(days.values()))}",
             f"Sessions: {count} | Active days: {len(days)} of {today.day}"]
    lines.append(f"Study consistency: {len(days) / today.day:.1%} of days so far")
    if weekly_goal is not None:
        length = monthrange(today.year, today.month)[1]
        target = (weekly_goal * length + 6) // 7
        left = target - sum(days.values())
        progress = f"{format_minutes(left)} left" if left > 0 else "reached"
        lines.append(f"Monthly goal: {format_minutes(target)} ({progress})")
        if target > 0:
            lines.append(f"Monthly goal achieved: {sum(days.values()) / target:.1%}")
    if previous_end:
        delta = sum(days.values()) - previous
        change = "No change" if delta == 0 else f"{format_minutes(abs(delta))} {'more' if delta > 0 else 'less'}"
        lines.append(f"{previous_start} to {previous_end}: {format_minutes(previous)}")
        lines.append(f"Change: {change}")
    if days:
        by_weekday = Counter()
        for day, minutes in days.items():
            by_weekday[day.weekday()] += minutes
        peak = max(by_weekday.values())
        names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        leaders = ", ".join(name for index, name in enumerate(names) if by_weekday[index] == peak)
        lines.append(f"Top weekday by total time: {leaders} ({format_minutes(peak)})")
        best = min(days, key=lambda day: (-days[day], day))
        lines.extend([f"Best day: {best.isoformat()} ({format_minutes(days[best])})",
                      "", "Top subjects"])
        for subject, minutes in ranked_subjects(subjects)[:3]:
            lines.append(f"{subject}: {format_minutes(minutes)}")
    lines.extend(["", f"Year to date ({today.year}): {format_minutes(sum(year_days.values()))}",
                  f"Study days this year: {len(year_days)}"])
    return "\n".join(lines)


def weekly_report(sessions, today, goal=None):
    """Compare the current Monday-to-date period with the previous full week."""
    # Keep only the report window so a single-use iterable works for both passes.
    start = today - timedelta(days=today.weekday())
    previous_start = date.fromordinal(max(1, start.toordinal() - 7))
    recent = [session for session in sessions
              if previous_start <= session.completed_on <= today]
    current, previous = week_totals(recent, today)
    days = Counter()
    count = 0
    for session in recent:
        if start <= session.completed_on <= today:
            days[session.completed_on] += session.minutes
            count += 1
    active = len(days)
    average = format_minutes((current + active // 2) // active) if active else "N/A"
    unit = "session" if count == 1 else "sessions"
    lines = [f"{start.isoformat()} to {today.isoformat()}",
             f"Week to date: {format_minutes(current)} ({count} {unit})",
             f"Previous full week: {format_minutes(previous)}",
             f"Active days: {active} of {today.weekday() + 1} | Average per active day: {average}"]
    if goal is not None:
        remaining = max(0, goal - current)
        days_left = 7 - today.weekday()
        pace = (remaining + days_left - 1) // days_left
        lines.append(f"Weekly goal: {format_minutes(remaining)} left, "
                     f"{pace} min/day including today" if remaining else "Weekly goal reached")
    for offset in range(today.weekday() + 1):
        day = start + timedelta(days=offset)
        lines.append(f"{day:%A}: {format_minutes(days[day])}")
    return "\n".join(lines)


def format_minutes(minutes):
    hours, remainder = divmod(minutes, 60)
    return f"{hours}h {remainder:02d}m" if hours else f"{remainder} min"


class StudyChart:
    """An embedded figure that can display time trends or a subject breakdown."""

    def __init__(self, parent):
        self.figure = Figure(figsize=(5.8, 2.1), dpi=100, layout="constrained")
        self.frame = ctk.CTkFrame(parent, height=200, corner_radius=0, fg_color=ui.SURFACE)
        self.frame.pack(fill="x", padx=14, pady=(2, 8))
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.frame)
        self.widget = self.canvas.get_tk_widget()
        # Matplotlib's key bindings would make the chart a Tab stop that shows
        # no focus and does nothing, so leave it out of the Tab order.
        self.widget.configure(highlightthickness=0, borderwidth=0, takefocus=0)
        self.widget.place(relwidth=1, relheight=1)
        self.canvas.mpl_connect("resize_event", self.scale_figure)
        self.axes = self.figure.add_subplot()
        self.annotation = None
        self.bars = []
        self.patches = []
        self.canvas.mpl_connect("motion_notify_event", self.hover)

    def scale_figure(self, event):
        # TkAgg handles native DPI. Match CustomTkinter's extra user scale too.
        dpi = 100 * self.canvas.device_pixel_ratio * ctk.ScalingTracker.widget_scaling
        if self.figure.dpi != dpi:
            self.figure.set_dpi(dpi)
            self.figure.set_size_inches(event.width / dpi, event.height / dpi, forward=False)

    def show(self, bars, category, *, horizontal=False, empty_message="No study time in this range."):
        self.bars = bars
        self.patches = []
        self.annotation = None
        axes = self.axes
        axes.clear()
        surface, muted = ui.colour(ui.SURFACE), ui.colour(ui.MUTED)
        line, accent, text = ui.colour(ui.BORDER), ui.colour(ui.ACCENT), ui.colour(ui.TEXT)
        self.figure.set_facecolor(surface)
        axes.set_facecolor(surface)
        height = max(144, 64 + 32 * len(bars)) if horizontal else 200
        self.frame.configure(height=height)
        self.widget.configure(background=surface)
        if not any(minutes for _, minutes in bars):
            axes.set_axis_off()
            axes.text(0.5, 0.54, empty_message, color=muted,
                      ha="center", va="center", transform=axes.transAxes, fontsize=11)
            self.canvas.draw_idle()
            return

        axes.set_axis_on()
        axes.tick_params(colors=muted, length=0, labelsize=9, pad=6)
        for spine in axes.spines.values():
            spine.set_visible(False)
        positions = range(len(bars))
        names, values = zip(*bars)
        axes.set_axisbelow(True)
        maximum = max(values)
        if horizontal:
            short_names = [f"{name[:19]}…" if len(name) > 20 else name for name in names]
            self.patches = axes.barh(positions, values, height=0.48, color=accent)
            axes.set_yticks(positions, short_names)
            axes.invert_yaxis()
            axes.set_xlim(0, maximum * 1.27)
            axes.set_xlabel("Study minutes", color=muted, fontsize=9, labelpad=7)
            axes.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
            axes.grid(axis="x", color=line, linewidth=0.8, linestyle=(0, (3, 4)))
        else:
            colours = [ui.colour(ui.CHART_BAR)] * (len(bars) - 1) + [accent]
            self.patches = axes.bar(positions, values, width=0.48, color=colours)
            axes.set_xticks(positions, names)
            axes.set_ylim(0, maximum * 1.27)
            axes.set_xlabel(category, color=muted, fontsize=9, labelpad=7)
            axes.set_ylabel("Minutes", color=muted, fontsize=9, labelpad=7)
            axes.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
            axes.grid(axis="y", color=line, linewidth=0.8, linestyle=(0, (3, 4)))
        axes.bar_label(self.patches, labels=[str(value) if value else "" for value in values],
                       color=text, padding=5, fontsize=9)
        self.annotation = axes.annotate(
            "", xy=(0, 0), xytext=(0, 12), textcoords="offset points",
            ha="center", color=text, fontsize=9,
            bbox={"boxstyle": "round,pad=0.45", "fc": ui.colour(ui.FIELD), "ec": line},
            annotation_clip=False,
        )
        self.annotation.set_in_layout(False)
        self.annotation.set_visible(False)
        self.canvas.draw_idle()

    def hover(self, event):
        if self.annotation is None:
            return
        if event.inaxes is self.axes:
            for patch, (label, minutes) in zip(self.patches, self.bars):
                if minutes and patch.contains(event)[0]:
                    self.annotation.xy = (event.xdata, event.ydata)
                    # Keep the tooltip inside the figure for edge bars.
                    if event.x > self.axes.bbox.x0 + self.axes.bbox.width * 0.72:
                        self.annotation.set_ha("right")
                        self.annotation.set_position((-8, 10))
                    else:
                        self.annotation.set_ha("left")
                        self.annotation.set_position((8, 10))
                    self.annotation.set_text(f"{label} · {format_minutes(minutes)}")
                    self.annotation.set_visible(True)
                    self.canvas.draw_idle()
                    return
        if self.annotation.get_visible():
            self.annotation.set_visible(False)
            self.canvas.draw_idle()


class AnalyticsView:
    def __init__(self, parent, refresh_history):
        self.sessions = []
        self.subject_options = {"All Subjects": None}
        self.has_error = False
        self.today = date.today()
        self.day = self.today
        self.month = self.today.replace(day=1)
        self.mode = "Daily"

        filters = ui.card(parent)
        filters.pack(fill="x", pady=(0, 10))
        top = ctk.CTkFrame(filters, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(10, 9))
        top.grid_columnconfigure(1, weight=1)
        ui.label(top, "View", 12, True, ui.MUTED).grid(row=0, column=0, sticky="w")
        ui.label(top, "Subject", 12, True, ui.MUTED).grid(
            row=0, column=1, sticky="w", padx=(12, 0)
        )
        self.mode_switch = ctk.CTkSegmentedButton(
            top, values=["Daily", "Monthly"], command=self.set_mode,
            fg_color=ui.FIELD, selected_color=ui.SELECTED,
            selected_hover_color=ui.SELECTED, unselected_color=ui.FIELD,
            unselected_hover_color=ui.BORDER, text_color=ui.TEXT,
            height=ui.CONTROL_HEIGHT, corner_radius=10, font=("Segoe UI", 13, "bold"),
        )
        self.mode_switch.set(self.mode)
        ui.keyboard_segments(self.mode_switch, self.set_mode)
        self.mode_switch.grid(row=1, column=0, sticky="w")
        self.filter = ui.dropdown(top, list(self.subject_options), self.select_subject,
                                  width=174, dynamic_resizing=False)
        self.filter.set("All Subjects")
        self.filter.grid(row=1, column=1, sticky="ew", padx=(12, 0))
        ui.button(top, "Refresh", refresh_history, width=70).grid(row=1, column=2, padx=(8, 0))

        dates = ctk.CTkFrame(filters, fg_color="transparent")
        dates.pack(fill="x", padx=16, pady=(0, 14))
        self.period_label = ui.label(dates, size=12, bold=True, colour_pair=ui.MUTED, width=116, anchor="w")
        self.period_label.pack(side="left", padx=(0, 4))
        self.previous = ui.button(dates, "‹", lambda: self.move(-1), width=35)
        self.previous.pack(side="left", padx=(0, 5))
        self.period_entry = ui.entry(dates, width=117)
        self.period_entry.pack(side="left", padx=(0, 5))
        self.period_entry.bind("<Return>", self.select_period)
        self.next = ui.button(dates, "›", lambda: self.move(1), width=35)
        self.next.pack(side="left", padx=(0, 5))
        ui.button(dates, "Go", self.select_period, primary=True, width=44).pack(side="left")
        self.current_period = ui.button(dates, "Today", self.go_to_current_period, width=82)
        self.current_period.pack(side="right", padx=(8, 0))
        self.error = ui.label(filters, size=13, colour_pair=ui.MUTED, height=22)

        trend_card = ui.card(parent)
        trend_card.pack(fill="x", pady=(0, 10))
        self.trend_title = ui.label(trend_card, size=19, bold=True)
        self.trend_title.pack(anchor="w", padx=18, pady=(12, 0))
        self.trend = StudyChart(trend_card)

        subject_card = ui.card(parent)
        subject_card.pack(fill="x", pady=(0, 6))
        heading = ctk.CTkFrame(subject_card, fg_color="transparent")
        heading.pack(fill="x", padx=18, pady=(12, 0))
        ui.label(heading, "Study time by subject", 19, True).pack(side="left")
        self.summary = ui.label(heading, size=13, bold=True, colour_pair=ui.ACCENT)
        self.summary.pack(side="right")
        self.comparison = StudyChart(subject_card)
        self.sync_period()

    def set_sessions(self, sessions, has_error):
        # Check before advancing the selected period on a date rollover.
        editing_period = self.period_entry.get() != self.period_text()
        current_date = date.today()
        if self.day == self.today:
            self.day = current_date
        if self.month == self.today.replace(day=1):
            self.month = current_date.replace(day=1)
        self.today = current_date
        self.sessions = sessions
        self.has_error = has_error
        selected = self.filter.get()
        names = sorted({session.subject for session in sessions}, key=lambda name: (name.casefold(), name))
        self.subject_options = {"All Subjects": None, **{f"Subject · {name}": name for name in names}}
        self.filter.configure(values=list(self.subject_options))
        self.filter.set(selected if selected in self.subject_options else "All Subjects")
        self.sync_period(preserve_entry=editing_period)

    def set_mode(self, mode):
        self.mode = mode
        self.sync_period()

    def go_to_current_period(self):
        if self.mode == "Monthly":
            self.month = self.today.replace(day=1)
        else:
            self.day = self.today
        self.sync_period()

    def select_subject(self, choice):
        self.render()

    def period_text(self):
        if self.mode == "Monthly":
            return self.month.isoformat()[:7]
        return self.day.isoformat()

    def sync_period(self, *, preserve_entry=False):
        monthly = self.mode == "Monthly"
        selected = self.month if monthly else self.day
        latest = self.today.replace(day=1) if monthly else self.today
        self.period_label.configure(text="Month (YYYY-MM)" if monthly else "Date (YYYY-MM-DD)")
        self.current_period.configure(text="This month" if monthly else "Today")
        if not preserve_entry:
            self.period_entry.delete(0, "end")
            self.period_entry.insert(0, self.period_text())
            self.error.pack_forget()
        self.next.configure(state="disabled" if selected >= latest else "normal")
        self.previous.configure(state="disabled" if selected == date.min else "normal")
        self.render()

    def select_period(self, event=None):
        monthly = self.mode == "Monthly"
        value = self.period_entry.get().strip()
        try:
            selected = date.fromisoformat(f"{value}-01" if monthly else value)
            if value != (selected.isoformat()[:7] if monthly else selected.isoformat()):
                raise ValueError
        except ValueError:
            self.show_error("Enter a month as YYYY-MM." if monthly else "Enter a date as YYYY-MM-DD.")
            return
        if selected > self.today:
            self.show_error("Choose a period on or before today.")
            return
        if monthly:
            self.month = selected
        else:
            self.day = selected
        self.sync_period()

    def show_error(self, message):
        self.error.configure(text=message)
        self.error.pack(anchor="w", padx=14, pady=(0, 8))

    def move(self, step):
        if step == 1 and self.next.cget("state") == "disabled":
            return
        if step == -1 and self.previous.cget("state") == "disabled":
            return
        if self.mode == "Monthly":
            self.month = month_start(month_number(self.month) + step)
        else:
            self.day += timedelta(days=step)
        self.sync_period()

    def render(self):
        monthly = self.mode == "Monthly"
        selected = self.month if monthly else self.day
        report = period_report(self.sessions, self.today, selected, monthly,
                               self.subject_options[self.filter.get()])
        self.trend_title.configure(text="Monthly study · 6-month trend" if monthly
                                   else "Daily study · 7-day trend")
        if self.has_error:
            self.summary.configure(text="History unavailable")
            self.trend.show([], "", empty_message="Study history could not be read.")
            self.comparison.show([], "", horizontal=True,
                                 empty_message="Select Refresh to try again.")
            return
        count = report["count"]
        period_name = selected.strftime("%b %Y" if monthly else "%d %b %Y")
        self.summary.configure(text=f"{period_name}  ·  {format_minutes(report['minutes'])}  ·  {count} "
                               f"session{'s' if count != 1 else ''}")
        self.trend.show(report["trend"], "Month" if monthly else "Day of week")
        self.comparison.show(report["subjects"], "Subject", horizontal=True,
                             empty_message="No completed sessions in this period.")
