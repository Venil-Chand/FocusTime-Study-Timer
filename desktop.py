"""Windowed Windows entry point and startup diagnostics."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
from tkinter import messagebox


def launch():
    data = Path.home() / ".focustime"
    log = data / "logs" / "desktop.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log, maxBytes=256_000, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger = logging.getLogger("focustime")
        logger.addHandler(handler)
        logger.setLevel(logging.WARNING)
        import customtkinter as ctk
        from main import FocusTimeApp
        from history import StudyHistory

        root = ctk.CTk()
        def callback_error(kind, value, trace):
            logger.error("GUI callback failed", exc_info=(kind, value, trace))
            messagebox.showerror("FocusTime", f"An action failed. Details are in {log}", parent=root)

        root.report_callback_exception = callback_error
        root.iconbitmap(default=str(Path(__file__).with_name("FocusTime.ico")))
        app = FocusTimeApp(root, history=StudyHistory(data / "history"),
                           settings_file=data / "preferences.json")
        root.after(300, lambda: root.iconbitmap(str(Path(__file__).with_name("FocusTime.ico"))))
        root.mainloop()
    except Exception:
        logging.getLogger("focustime").exception("Startup failed")
        messagebox.showerror("FocusTime", f"FocusTime could not start. Check access to {data} and see {log}.")
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] in (["--smoke-test"], ["--smoke-restart"]):
        from frozen_smoke import run
        run(restart=sys.argv[1] == "--smoke-restart")
    else:
        sys.exit(launch())
