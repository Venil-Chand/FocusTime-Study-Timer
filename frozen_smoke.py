"""Exercise the installed GUI with disposable records and a controlled clock."""
import csv
from datetime import date
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import customtkinter as ctk
from history import StudyHistory
from main import FocusTimeApp
from pomodoro import PomodoroCycle


def run(restart=False):
    if restart:
        data = Path.cwd()
        root = ctk.CTk()
        app = FocusTimeApp(root, history=StudyHistory(data / "history"),
                           settings_file=data / "preferences.json")
        root.update()
        assert app.preferences.theme == "Light"
        assert [(s.subject, s.minutes) for s in app.sessions] == [("Packaging QA", 1)]
        app.show_page("History")
        assert len(app.history_view.entries) == 1
        app.close()
        return

    with TemporaryDirectory(prefix="FocusTime smoke ") as folder:
        data = Path(folder)
        now = 0
        root = ctk.CTk()
        cycle = PomodoroCycle(clock=lambda: now, study_minutes=1)
        app = FocusTimeApp(root, cycle, StudyHistory(data / "history"), data / "preferences.json")
        app.subject.set("Packaging QA")
        app.start_button.invoke()
        now += 10
        app.pause_button.invoke()
        assert cycle.timer_state == "paused"
        app.resume_button.invoke()
        assert cycle.timer_state == "running"
        now += 50
        app.refresh()
        app.refresh()
        assert len(app.sessions) == 1
        for theme in ("Dark", "Light"):
            app.set_theme(theme)
            for page in ("Dashboard", "Settings", "History", "Analytics"):
                app.show_page(page)
                root.update()
                assert app.pages[page].winfo_ismapped()
            view = app.analytics
            view.set_mode("Monthly")
            view.period_entry.delete(0, "end")
            view.period_entry.insert(0, date.today().strftime("%Y-%m"))
            view.select_period()
            view.trend.canvas.draw()
            view.comparison.canvas.draw()
            assert view.comparison.bars == [("Packaging QA", 1)]
        target = data / "sessions.csv"
        with patch("main.filedialog.asksaveasfilename", return_value=str(target)):
            app.export_history()
        with target.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
            assert len(rows) == 2 and "Packaging QA" in rows[1]
        app.close()
        subprocess.run([sys.executable, "--smoke-restart"], cwd=data, check=True, timeout=90,
                       env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
