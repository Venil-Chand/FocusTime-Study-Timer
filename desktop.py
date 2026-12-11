"""Windowed Windows entry point and startup diagnostics."""
from pathlib import Path
import sys
from tkinter import messagebox

import diagnostics


def launch():
    data = Path.home() / ".focustime"
    log = data / "logs" / "desktop.log"
    # A missing log must not stop the timer, so configure() never raises.
    logger = diagnostics.get_logger("desktop")
    diagnostics.configure(log)
    try:
        import customtkinter as ctk
        from main import APP_VERSION, FocusTimeApp
        from history import StudyHistory

        root = ctk.CTk()
        diagnostics.report_callback_errors(root, log)
        diagnostics.log_startup(root, APP_VERSION)
        root.iconbitmap(default=str(Path(__file__).with_name("FocusTime.ico")))
        app = FocusTimeApp(root, history=StudyHistory(data / "history"),
                           settings_file=data / "preferences.json")
        root.after(300, lambda: root.iconbitmap(str(Path(__file__).with_name("FocusTime.ico"))))
        root.mainloop()
    except Exception:
        # Anything here is unexpected, so keep the full traceback.
        logger.exception("Startup failed")
        messagebox.showerror("FocusTime", f"FocusTime could not start. Check access to {data} and see {log}.")
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1:] in (["--smoke-test"], ["--smoke-restart"]):
        from frozen_smoke import run
        run(restart=sys.argv[1] == "--smoke-restart")
    else:
        sys.exit(launch())
