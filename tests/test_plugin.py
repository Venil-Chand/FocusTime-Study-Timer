"""Verify the installed skill's script against the desktop app's record format."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from history import StudyHistory, StudySession


SCRIPT = (Path(__file__).resolve().parents[1] / "plugins/focustime/skills"
          / "study-summary/scripts/summary.py")


class TestFocusTimePlugin(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.store = StudyHistory(self.home / ".focustime" / "history")

    def query(self, *args):
        output, errors = StringIO(), StringIO()
        with (
            patch.object(Path, "home", return_value=self.home),
            patch.object(sys, "argv", [str(SCRIPT), *args]),
            redirect_stdout(output), redirect_stderr(errors),
            self.assertRaises(SystemExit) as stopped,
        ):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        return stopped.exception.code, output.getvalue(), errors.getvalue()

    def test_excessive_json_nesting_does_not_return_partial_totals(self):
        self.store.save("one", StudySession("Python", 20, date.today()))
        self.store.record_path("bad").write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
        code, output, error = self.query("today")
        self.assertEqual((code, output), (1, ""))
        self.assertIn("invalid", error)

    def test_windows_utf8_marker_is_accepted_by_app_and_plugin(self):
        session = StudySession("Maths", 12, date.today())
        self.store.save("one", session)
        path = self.store.record_path("one")
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.assertEqual(self.store.load(), [session])
        code, output, errors = self.query("today")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(output)["total_minutes"], 12)

    def test_current_day_reads_completed_sessions_without_revealing_subjects(self):
        self.store.save("one", StudySession("Maths", 25, date.today()))
        self.store.save("two", StudySession("Biology", 15, date.today()))
        code, output, errors = self.query("today")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(output), {
            "start_date": date.today().isoformat(), "end_date": date.today().isoformat(),
            "total_minutes": 40, "completed_sessions": 2,
        })

    def test_month_boundary_future_records_and_joint_leaders(self):
        for index, (subject, minutes, day) in enumerate([
            ("English", 100, date(2025, 12, 31)),
            ("Maths", 25, date(2026, 1, 1)),
            ("Maths", 10, date(2026, 1, 3)),
            ("Biology", 35, date(2026, 1, 3)),
            ("English", 50, date(2026, 1, 4)),
        ]):
            self.store.save(str(index), StudySession(subject, minutes, day))
        summarize = runpy.run_path(str(SCRIPT))["summarize"]
        report = summarize(self.store.folder, "this-month", date(2026, 1, 3), by_subject=True)
        self.assertEqual((report["total_minutes"], report["completed_sessions"]), (70, 3))
        self.assertEqual(report["subjects"], [
            {"subject": "Biology", "minutes": 35}, {"subject": "Maths", "minutes": 35},
        ])

    def test_new_user_gets_an_empty_month_without_creating_a_history_folder(self):
        code, output, errors = self.query("this-month", "--by-subject")
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(json.loads(output)["subjects"], [])
        self.assertEqual(json.loads(output)["total_minutes"], 0)
        self.assertFalse(self.store.folder.exists())

    def test_damaged_record_returns_an_error_instead_of_a_partial_total(self):
        self.store.save("valid", StudySession("Maths", 25, date.today()))
        damaged = self.store.folder / "damaged.json"
        damaged.write_text('{"subject":"Do not disclose","minutes":false}', encoding="utf-8")
        code, output, errors = self.query("today")
        self.assertEqual((code, output), (1, ""))
        self.assertIn("invalid", errors)
        self.assertNotIn("Do not disclose", errors)
