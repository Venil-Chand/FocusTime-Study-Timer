"""FocusTime's shared colours and desktop widgets."""

from math import cos, radians, sin
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from diagnostics import describe, get_logger

logger = get_logger("ui")


# CustomTkinter colour pairs are ordered (light, dark).
BACKGROUND = ("#EFF1F8", "#10111A")
SIDEBAR = ("#F8F9FD", "#151621")
SURFACE = ("#FFFFFF", "#1B1D2A")
FIELD = ("#F3F4FA", "#222435")
BORDER = ("#DADDED", "#34374D")
TEXT = ("#20243F", "#F0F1FC")
MUTED = ("#565D79", "#B6BBD4")
ACCENT = ("#5140BF", "#B4A8FF")
ACCENT_HOVER = ("#4331A6", "#CCC4FF")
ON_ACCENT = ("#FFFFFF", "#201849")
SELECTED = ("#EAE5FF", "#322952")
TIMER_FACE = ("#F5F2FF", "#242139")
CHART_BAR = ("#8678CD", "#8273C5")
CARD_RADIUS = 20
CONTROL_HEIGHT = 40
# Breaks use their own colours so the timer's mode is clear at a glance.
BREAK = ("#1D4ED8", "#7CB7FF")
BREAK_SOFT = ("#DCE9FF", "#1B2F4D")
LONG_BREAK = ("#6D28D9", "#B69CFF")
LONG_BREAK_SOFT = ("#EAE2FF", "#2A2347")
DANGER = ("#B42318", "#FF9B8F")

# (ring and pill text colour, pill background) for each kind of countdown.
MODE_STYLES = {
    "study": (ACCENT, SELECTED),
    "short_break": (BREAK, BREAK_SOFT),
    "long_break": (LONG_BREAK, LONG_BREAK_SOFT),
}


def colour(pair):
    return pair[0 if ctk.get_appearance_mode() == "Light" else 1]


def size_window(root):
    """Choose a startup size that leaves room for the title bar and taskbar."""
    scale = ctk.ScalingTracker.get_window_scaling(root)
    available_width = int((root.winfo_screenwidth() - 32) / scale)
    available_height = int((root.winfo_screenheight() - 96) / scale)
    root.minsize(790, min(460, max(330, available_height)))
    width = max(790, min(1120, available_width))
    height = max(330, min(760, available_height))
    root.geometry(f"{width}x{height}")


def label(parent, text="", size=14, bold=False, colour_pair=TEXT, **kwargs):
    return ctk.CTkLabel(parent, text=text, text_color=colour_pair,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs)


def card(parent, **kwargs):
    return ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=CARD_RADIUS,
                        border_width=1, border_color=BORDER, **kwargs)


def button(parent, text, command, primary=False, **kwargs):
    options = {
        "height": CONTROL_HEIGHT, "corner_radius": 10,
        "fg_color": ACCENT if primary else FIELD,
        "hover_color": ACCENT_HOVER if primary else SELECTED,
        "text_color": ON_ACCENT if primary else TEXT, "text_color_disabled": MUTED,
        "border_width": 0 if primary else 1, "border_color": BORDER,
        "font": ("Segoe UI", 13, "bold"),
    }
    options.update(kwargs)
    control = ctk.CTkButton(parent, text=text, command=command, **options)
    keyboard_button(control)
    return control


def keyboard_button(control):
    """Add keyboard activation and a visible focus border to a CTk button."""
    tk.Frame.configure(control, takefocus=True)
    border_width = control.cget("border_width")
    border_colour = control.cget("border_color")

    def activate(event):
        control.invoke()
        return "break"

    def show_focus(event):
        ink = ON_ACCENT if control.cget("fg_color") == ACCENT else ACCENT
        control.configure(border_width=2, border_color=ink)

    tk.Misc.bind(control, "<Return>", activate)
    tk.Misc.bind(control, "<space>", activate)
    tk.Misc.bind(control, "<FocusIn>", show_focus)
    tk.Misc.bind(control, "<FocusOut>",
                 lambda event: control.configure(border_width=border_width, border_color=border_colour))


def switch(parent, text, command):
    """A themed on/off switch that can also be used from the keyboard."""
    # The knob is larger than the track, so it must contrast with the card:
    # dark on the light theme's white cards and light on the dark theme.
    control = ctk.CTkSwitch(
        parent, text=text, command=command, font=("Segoe UI", 13),
        text_color=TEXT, fg_color=("#B7C4D2", "#56708F"), progress_color=ACCENT,
        button_color=("#2E4257", "#F1F6FC"), button_hover_color=("#12253A", "#FFFFFF"),
    )
    tk.Frame.configure(control, takefocus=True)

    def toggle(event):
        control.toggle()
        return "break"

    tk.Misc.bind(control, "<space>", toggle)
    tk.Misc.bind(control, "<Return>", toggle)
    tk.Misc.bind(control, "<FocusIn>", lambda event: control.configure(text_color=ACCENT))
    tk.Misc.bind(control, "<FocusOut>", lambda event: control.configure(text_color=TEXT))
    return control


def play_alert(root):
    """Play the system notification sound without pausing the timer."""
    try:
        import winsound
    except ImportError:
        root.bell()
        return
    try:
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError as error:
        logger.warning("Alert sound could not play, so the window bell was used: %s",
                       describe(error))
        root.bell()


def navigation_icon(page):
    """Small line icons with separate light and dark colours."""
    icons = {
        "Dashboard": [[(5, 17), (18, 5), (31, 17)],
                      [(9, 15), (9, 29), (15, 29), (15, 21), (21, 21), (21, 29), (27, 29), (27, 15)]],
        "Analytics": [[(6, 7), (6, 29), (31, 29)], [(12, 23), (18, 16), (23, 19), (29, 10)]],
        "History": [[(9, 6), (27, 6), (27, 30), (9, 30), (9, 6)],
                    [(13, 13), (23, 13)], [(13, 18), (23, 18)], [(13, 23), (20, 23)]],
        "Settings": [[(6, 10), (30, 10)], [(6, 18), (30, 18)], [(6, 26), (30, 26)],
                     [(14, 7), (14, 13)], [(22, 15), (22, 21)], [(12, 23), (12, 29)]],
    }
    variants = []
    for ink in MUTED:
        image = Image.new("RGBA", (36, 36))
        strokes = ImageDraw.Draw(image)
        for line in icons[page]:
            strokes.line(line, fill=ink, width=3, joint="curve")
        variants.append(image)
    return ctk.CTkImage(light_image=variants[0], dark_image=variants[1], size=(17, 17))


def entry(parent, **kwargs):
    return ctk.CTkEntry(parent, height=CONTROL_HEIGHT, corner_radius=10, fg_color=FIELD, border_width=1,
                        border_color=BORDER, text_color=TEXT,
                        placeholder_text_color=MUTED, font=("Segoe UI", 14), **kwargs)


def dropdown(parent, values, command, **kwargs):
    return ctk.CTkOptionMenu(
        parent, values=values, command=command, height=CONTROL_HEIGHT, corner_radius=10, fg_color=FIELD,
        button_color=BORDER, button_hover_color=SELECTED, text_color=TEXT,
        dropdown_fg_color=SURFACE, dropdown_text_color=TEXT, dropdown_hover_color=SELECTED,
        font=("Segoe UI", 13), dropdown_font=("Segoe UI", 13), **kwargs,
    )


class TimerRing(tk.Canvas):
    """Draw a progress ring behind two regular CustomTkinter text labels."""

    def __init__(self, parent):
        super().__init__(parent, highlightthickness=0, borderwidth=0)
        self.fraction = 0
        self.ink = ACCENT
        self.bind("<Configure>", self.draw)

    def set_ink(self, pair):
        if self.ink != pair:
            self.ink = pair
            self.draw()

    def show(self, fraction):
        if self.fraction != fraction:
            self.fraction = fraction
            self.draw()

    def draw(self, event=None):
        self.configure(background=colour(TIMER_FACE))
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        side = min(width, height)
        if side < 10:
            return
        x, y = width / 2, height / 2
        # Drawing at 3x and shrinking smooths the diagonal edges of the ring.
        size = side * 3
        center = size / 2
        radius = size * 0.43
        stroke = round(radius * 0.095)
        image = Image.new("RGB", (size, size), colour(TIMER_FACE))
        pen = ImageDraw.Draw(image)
        bounds = (center - radius, center - radius, center + radius, center + radius)
        pen.ellipse(bounds, outline=colour(BORDER), width=stroke)
        accent = colour(self.ink)
        if self.fraction == 1:
            pen.ellipse(bounds, outline=accent, width=stroke)
        elif self.fraction > 0:
            end = -90 + 360 * self.fraction
            pen.arc(bounds, -90, end, fill=accent, width=stroke)
            cap = stroke / 2
            for angle in (-90, end):
                dx = (radius - cap) * cos(radians(angle))
                dy = (radius - cap) * sin(radians(angle))
                pen.ellipse((center + dx - cap, center + dy - cap,
                             center + dx + cap, center + dy + cap), fill=accent)
        # Hour marks separate the progress track from the edge of the dial.
        tick_radius = radius + size * 0.025
        for angle in range(0, 360, 30):
            dx = cos(radians(angle))
            dy = sin(radians(angle))
            end = tick_radius + size * (0.017 if angle % 90 == 0 else 0.009)
            pen.line((center + tick_radius * dx, center + tick_radius * dy,
                      center + end * dx, center + end * dy), fill=colour(MUTED), width=3)
        self.ring_image = ImageTk.PhotoImage(image.resize((side, side), Image.Resampling.LANCZOS),
                                             master=self)
        self.create_image(x, y, image=self.ring_image)
