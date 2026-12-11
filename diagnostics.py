"""Write FocusTime's warnings and errors to a log file in the user's profile.

Each module asks for its own child of the "focustime" logger, for example
get_logger("history") gives "focustime.history". Messages travel up to the
"focustime" logger, and configure() attaches the log file there once, so
every module writes to the same file without knowing where it is.

The log is for diagnosing problems. It records file names, error types and
version numbers, never the subjects or minutes a student studied.

This module must not import tkinter at the top, because history.py and
preferences.py use it and they also run where no window is available.
"""

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform

LOGGER_NAME = "focustime"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

# Without any handler, Python prints warnings to the console as a last resort.
# A NullHandler keeps tests and imports quiet until configure() adds the file.
logging.getLogger(LOGGER_NAME).addHandler(logging.NullHandler())


def get_logger(part):
    """Return the logger for one part of FocusTime, such as "history"."""
    return logging.getLogger(f"{LOGGER_NAME}.{part}")


def describe(error):
    """One short line for a handled error, for example "PermissionError: ..."."""
    return f"{type(error).__name__}: {error}"


def configure(log_file, max_bytes=256_000, backups=2):
    """Send FocusTime's messages to a rotating log file.

    Returns True when the file is ready. A log that cannot be created must
    never stop FocusTime, so that case returns False instead of raising.
    Calling this twice for the same file does not add a second handler,
    which would write every message twice.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    log_file = Path(log_file)
    # FileHandler stores os.path.abspath(), so compare the same spelling.
    # Path.resolve() would rewrite short names and links and miss a match.
    target = os.path.abspath(log_file)
    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler) and handler.baseFilename == target:
            return True
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        # The file grows to max_bytes, then becomes desktop.log.1, and so on.
        handler = RotatingFileHandler(log_file, maxBytes=max_bytes, backupCount=backups,
                                      encoding="utf-8")
    except OSError:
        return False
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(handler)
    return True


def report_callback_errors(root, log_file):
    """Log any unexpected error in a button or timer callback, then tell the student.

    Tkinter calls root.report_callback_exception when a callback raises.
    Its default prints to a console, which the packaged app does not have.
    """
    def callback_error(kind, value, trace):
        get_logger("gui").error("A window action failed", exc_info=(kind, value, trace))
        from tkinter import messagebox
        messagebox.showerror("FocusTime", f"An action failed. Details are in {log_file}",
                             parent=root)

    root.report_callback_exception = callback_error


def log_startup(root, version):
    """Record the versions a bug report needs: FocusTime, Python, Tk and the OS.

    It runs after the window exists, so Tk is working and "info patchlevel",
    a built-in Tcl command, cannot fail.
    """
    tk_version = root.tk.call("info", "patchlevel")
    get_logger("startup").info("FocusTime %s started (Python %s, Tk %s, %s)", version,
                               platform.python_version(), tk_version, platform.platform())
