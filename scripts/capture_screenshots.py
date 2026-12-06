"""Recreate the README screenshots with sample study sessions.

Run from the project folder on Windows:

    .\\.venv\\Scripts\\python.exe scripts\\capture_screenshots.py

The window opens for a few seconds. The sample sessions and settings live in a
temporary folder, so your own ~/.focustime history is never read or changed.
"""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

import customtkinter as ctk
from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from history import StudyHistory, StudySession  # noqa: E402
from main import FocusTimeApp  # noqa: E402
from pomodoro import PomodoroCycle  # noqa: E402
import ui  # noqa: E402

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"

# Days ago, subject and minutes.
SAMPLE = (
    (1, "Python", 50), (1, "Discrete Mathematics", 25), (2, "Computer Systems", 45),
    (3, "Python", 25), (3, "Python", 25), (4, "Discrete Mathematics", 55),
    (8, "Computer Systems", 25), (9, "Python", 90), (10, "Discrete Mathematics", 40),
    (12, "Python", 35), (16, "Computer Systems", 75), (23, "Python", 60),
    (40, "Discrete Mathematics", 120), (70, "Computer Systems", 80),
)


class StillClock:
    """A clock that only moves when the script says so, for a steady picture."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def capture(root, name):
    root.update()
    time.sleep(0.6)
    root.update()
    left, top = root.winfo_rootx(), root.winfo_rooty()
    image = ImageGrab.grab((left, top, left + root.winfo_width(), top + root.winfo_height()),
                           all_screens=True)
    image.save(OUTPUT / name)
    print(f"Saved {name} ({image.width}x{image.height})")


def main():
    with TemporaryDirectory() as folder:
        history = StudyHistory(Path(folder) / "history")
        today = date.today()
        for number, (days_ago, subject, minutes) in enumerate(SAMPLE):
            history.save(f"sample-{number}", StudySession(subject, minutes,
                                                          today - timedelta(days=days_ago)))
        clock = StillClock()
        cycle = PomodoroCycle(clock=clock)
        root = ctk.CTk()
        ui.play_alert = lambda root: None  # Stay quiet while finishing sample sessions.
        app = FocusTimeApp(root, cycle, history, Path(folder) / "preferences.json")
        app.preferences = replace(app.preferences, bring_to_front=False)
        root.geometry("1060x730+40+40")
        root.attributes("-topmost", True)

        # Two finished sessions today, then a third one in progress.
        app.subject.set("Computer Systems")
        for _ in range(2):
            app.start_button.invoke()
            clock.advance(25 * 60)
            app.refresh()
            app.skip_button.invoke()
        app.start_button.invoke()
        clock.advance(8 * 60 + 10)
        app.refresh()
        capture(root, "dashboard-dark.png")

        app.show_page("History")
        capture(root, "history-dark.png")
        app.show_page("Analytics")
        capture(root, "analytics-daily-dark.png")
        app.analytics.mode_switch.set("Monthly")
        app.analytics.set_mode("Monthly")
        capture(root, "analytics-monthly-dark.png")

        # Finish the session and start the short break, in the light theme.
        clock.advance(17 * 60)
        app.refresh()
        app.start_button.invoke()
        clock.advance(2 * 60)
        app.set_theme("Light")
        app.show_page("Dashboard")
        capture(root, "dashboard-break-light.png")
        app.show_page("Settings")
        capture(root, "settings-light.png")
        app.close()


if __name__ == "__main__":
    main()
