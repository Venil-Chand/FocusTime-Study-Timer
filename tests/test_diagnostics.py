"""Check the FocusTime log file set-up and the packaged app's start-up logging."""

from contextlib import redirect_stderr
import io
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import diagnostics


def remove_log_files():
    """Undo configure(), because loggers are shared by every test in the run."""
    logger = logging.getLogger(diagnostics.LOGGER_NAME)
    for handler in list(logger.handlers):
        if isinstance(handler, RotatingFileHandler):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.NOTSET)


class TestLogFile(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(remove_log_files)
        self.folder = Path(folder.name)
        self.log_file = self.folder / "logs" / "desktop.log"

    def test_messages_from_each_module_reach_one_rotating_file(self):
        self.assertTrue(diagnostics.configure(self.log_file))
        diagnostics.get_logger("history").error("Study record %s could not be read", "a.json")
        handlers = [handler for handler in logging.getLogger("focustime").handlers
                    if isinstance(handler, RotatingFileHandler)]
        self.assertEqual(len(handlers), 1)
        self.assertGreater(handlers[0].maxBytes, 0)
        self.assertGreater(handlers[0].backupCount, 0)
        handlers[0].flush()
        text = self.log_file.read_text(encoding="utf-8")
        self.assertIn("ERROR focustime.history: Study record a.json could not be read", text)

    def test_configuring_twice_does_not_write_each_message_twice(self):
        diagnostics.configure(self.log_file)
        diagnostics.configure(self.log_file)
        diagnostics.get_logger("test").warning("only once")
        remove_log_files()
        self.assertEqual(self.log_file.read_text(encoding="utf-8").count("only once"), 1)

    def test_configuring_twice_through_another_spelling_of_the_path_adds_one_handler(self):
        # Windows short names (RUNNER~1) and symbolic links give one file two
        # spellings. Path.resolve() rewrites them but logging's handler keeps
        # os.path.abspath(), so the duplicate check must compare like logging.
        real = self.folder / "real"
        real.mkdir()
        link = self.folder / "link"
        try:
            link.symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Symbolic links unavailable: {error}")
        diagnostics.configure(link / "desktop.log")
        diagnostics.configure(link / "desktop.log")
        handlers = [handler for handler in logging.getLogger("focustime").handlers
                    if isinstance(handler, RotatingFileHandler)]
        self.assertEqual(len(handlers), 1)

    def test_a_log_folder_that_cannot_be_created_does_not_raise(self):
        # A file where the folder should be makes mkdir fail.
        self.log_file.parent.write_text("not a folder", encoding="utf-8")
        self.assertFalse(diagnostics.configure(self.log_file))
        diagnostics.get_logger("test").error("still safe to log")

    def test_unconfigured_warnings_stay_off_the_console(self):
        console = io.StringIO()
        with redirect_stderr(console):
            diagnostics.get_logger("test").warning("quiet in tests and libraries")
        self.assertEqual(console.getvalue(), "")

    def test_startup_line_names_the_versions_needed_for_bug_reports(self):
        window = SimpleNamespace(tk=SimpleNamespace(call=lambda *args: "9.0.3"))
        with self.assertLogs("focustime", "INFO") as captured:
            diagnostics.log_startup(window, "1.0.0")
        line = captured.output[0]
        self.assertIn("FocusTime 1.0.0", line)
        self.assertIn(f"Python {platform.python_version()}", line)
        self.assertIn("Tk 9.0.3", line)

    def test_describe_gives_the_error_type_and_message(self):
        self.assertEqual(diagnostics.describe(PermissionError(13, "Permission denied")),
                         "PermissionError: [Errno 13] Permission denied")


class TestDesktopLaunch(unittest.TestCase):
    """Start the packaged entry point with a stand-in window and a temporary profile."""

    def setUp(self):
        try:
            import customtkinter  # noqa: F401  The entry point imports it.
            import desktop
        except ImportError as error:
            self.skipTest(f"Tk unavailable: {error}")
        self.desktop = desktop
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(remove_log_files)
        self.home = Path(folder.name)
        home = patch("pathlib.Path.home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.log_file = self.home / ".focustime" / "logs" / "desktop.log"

    def launch(self, **app_options):
        with patch("customtkinter.CTk") as window, \
                patch("main.FocusTimeApp", **app_options), \
                patch.object(self.desktop, "messagebox") as dialogs:
            result = self.desktop.launch()
        return result, window.return_value, dialogs

    def test_startup_is_logged_and_window_errors_are_reported(self):
        result, window, dialogs = self.launch()
        self.assertEqual(result, 0)
        window.mainloop.assert_called_once()
        remove_log_files()
        self.assertIn("FocusTime 1.0.0 started", self.log_file.read_text(encoding="utf-8"))
        with self.assertLogs("focustime", "ERROR"), \
                patch("tkinter.messagebox.showerror") as shown:
            try:
                raise RuntimeError("button failed")
            except RuntimeError as error:
                window.report_callback_exception(type(error), error, error.__traceback__)
        shown.assert_called_once()
        dialogs.showerror.assert_not_called()

    def test_focus_time_still_starts_when_the_log_folder_cannot_be_created(self):
        self.log_file.parent.parent.mkdir(parents=True)
        self.log_file.parent.write_text("not a folder", encoding="utf-8")
        result, window, dialogs = self.launch()
        self.assertEqual(result, 0)
        window.mainloop.assert_called_once()
        dialogs.showerror.assert_not_called()

    def test_a_startup_failure_is_logged_with_its_traceback(self):
        result, window, dialogs = self.launch(side_effect=RuntimeError("history folder locked"))
        self.assertEqual(result, 1)
        dialogs.showerror.assert_called_once()
        remove_log_files()
        text = self.log_file.read_text(encoding="utf-8")
        self.assertIn("Startup failed", text)
        self.assertIn("RuntimeError: history folder locked", text)


if __name__ == "__main__":
    unittest.main()
