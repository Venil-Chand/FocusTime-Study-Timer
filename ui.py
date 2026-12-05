"""FocusTime's shared colours and desktop widgets."""

import tkinter as tk

import customtkinter as ctk


# CustomTkinter colour pairs are ordered (light, dark).
BACKGROUND = ("#EDF3F8", "#0B111D")
SIDEBAR = ("#F8FBFD", "#101826")
SURFACE = ("#FFFFFF", "#142031")
FIELD = ("#F2F6FA", "#101A29")
BORDER = ("#D4DFE9", "#26364C")
TEXT = ("#12253A", "#F1F6FC")
MUTED = ("#4B6076", "#ABC0D4")
ACCENT = ("#087761", "#59DFB9")
ACCENT_HOVER = ("#096450", "#87EACA")
ON_ACCENT = ("#FFFFFF", "#09251F")
SELECTED = ("#D8F0E8", "#193D3C")
CHART_BAR = ("#438579", "#359E8C")


def colour(pair):
    return pair[0 if ctk.get_appearance_mode() == "Light" else 1]


def label(parent, text="", size=14, bold=False, colour_pair=TEXT, **kwargs):
    return ctk.CTkLabel(parent, text=text, text_color=colour_pair,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs)


def card(parent, **kwargs):
    return ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=16,
                        border_width=1, border_color=BORDER, **kwargs)


def button(parent, text, command, primary=False, **kwargs):
    return ctk.CTkButton(
        parent, text=text, command=command, height=37, corner_radius=8,
        fg_color=ACCENT if primary else FIELD,
        hover_color=ACCENT_HOVER if primary else SELECTED,
        text_color=ON_ACCENT if primary else TEXT, text_color_disabled=MUTED,
        border_width=0 if primary else 1, border_color=BORDER,
        font=("Segoe UI", 13, "bold"), **kwargs,
    )


def entry(parent, **kwargs):
    return ctk.CTkEntry(parent, height=38, fg_color=FIELD, border_width=1,
                        border_color=BORDER, text_color=TEXT,
                        placeholder_text_color=MUTED, font=("Segoe UI", 14), **kwargs)


def dropdown(parent, values, command, **kwargs):
    return ctk.CTkOptionMenu(
        parent, values=values, command=command, height=36, fg_color=FIELD,
        button_color=BORDER, button_hover_color=SELECTED, text_color=TEXT,
        dropdown_fg_color=SURFACE, dropdown_text_color=TEXT, dropdown_hover_color=SELECTED,
        font=("Segoe UI", 13), dropdown_font=("Segoe UI", 13), **kwargs,
    )


class TimerRing(tk.Canvas):
    """Draw a progress ring behind two regular CustomTkinter text labels."""

    def __init__(self, parent):
        super().__init__(parent, highlightthickness=0, borderwidth=0)
        self.fraction = 0
        self.bind("<Configure>", self.draw)

    def show(self, fraction):
        if self.fraction != fraction:
            self.fraction = fraction
            self.draw()

    def draw(self, event=None):
        self.configure(background=colour(SURFACE))
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        radius = min(width, height) * 0.43
        x, y = width / 2, height / 2
        stroke = max(4, round(radius * 0.08))
        bounds = (x - radius, y - radius, x + radius, y + radius)
        self.create_oval(*bounds, outline=colour(BORDER), width=stroke)
        if self.fraction == 1:
            self.create_oval(*bounds, outline=colour(ACCENT), width=stroke)
        elif self.fraction > 0:
            self.create_arc(*bounds, start=90, extent=-360 * self.fraction,
                            style="arc", outline=colour(ACCENT), width=stroke)

        # The separate inner border preserves a clean outline in both themes.
        inset = stroke + 3
        if radius > inset:
            self.create_oval(x - radius + inset, y - radius + inset,
                             x + radius - inset, y + radius - inset,
                             outline=colour(BORDER), width=1)
