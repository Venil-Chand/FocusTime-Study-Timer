"""Check saving, removing and exporting completed study sessions."""

import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from history import StudyHistory, StudySession, export_csv
from preferences import Preferences


class TestStudyHistory(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.history = StudyHistory(self.folder)

    def test_retention_only_trims_marked_snapshots_after_success(self):
        history = StudyHistory(self.folder / "history")
        history.save("one", StudySession("Art", 15, date.today()))
        folder = self.folder / "daily-backups"
        for day in range(2, 10):
            history.daily_snapshot(date(2026, 1, day))
        self.assertEqual(len(list(folder.glob("*.json"))), 8)
        manual = folder / "FocusTime-2026-01-01.json"
        history.backup(manual)
        history.daily_snapshot(date(2026, 1, 9), keep=7)
        self.assertEqual(len(list(folder.glob("*.json"))), 9)
        history.daily_snapshot(date(2026, 1, 10), keep=7)
        self.assertTrue(manual.exists())
        self.assertFalse((folder / "FocusTime-2026-01-03.json").exists())
        self.assertTrue((folder / "FocusTime-2026-01-04.json").exists())
        self.assertEqual(len(list(folder.glob("*.json"))), 8)

    def test_damaged_snapshot_never_displaces_valid_backup(self):
        history = StudyHistory(self.folder / "history")
        history.save("one", StudySession("Art", 15, date.today()))
        folder = self.folder / "daily-backups"
        for day in range(1, 8):
            history.daily_snapshot(date(2026, 1, day))
        damaged = folder / "FocusTime-2026-01-06.json"
        data = json.loads(damaged.read_text(encoding="utf8"))
        data["sessions"][0]["minutes"] = -1
        damaged.write_text(json.dumps(data), encoding="utf8")
        history.daily_snapshot(date(2026, 1, 8), keep=7)
        self.assertTrue((folder / "FocusTime-2026-01-01.json").exists())
        self.assertTrue(damaged.exists())

    def test_retention_ignores_access_time_but_preserves_modified_snapshots(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import history as module

        history = StudyHistory(self.folder / "history")
        history.save("one", StudySession("Art", 15, date.today()))
        folder = self.folder / "daily-backups"
        for day in (1, 2):
            history.daily_snapshot(date(2026, 1, day))
        accessed = folder / "FocusTime-2026-01-01.json"
        changed = folder / "FocusTime-2026-01-02.json"
        read_json = module._read_json
        stat = Path.stat
        read = set()

        def track_read(path):
            data = read_json(path)
            read.add(path)
            return data

        def after_read(path, **kwargs):
            result = stat(path, **kwargs)
            if path not in read:
                return result
            fields = {key: getattr(result, key) for key in dir(result) if key.startswith("st_")}
            fields["st_atime_ns"] += 1000000000
            fields["st_atime"] += 1
            if path == changed:
                fields["st_mtime_ns"] += 1
            return SimpleNamespace(**fields)

        with patch.object(module, "_read_json", track_read), patch.object(Path, "stat", after_read):
            history._trim_snapshots(folder, date(2026, 1, 3), 1)
        self.assertFalse(accessed.exists())
        self.assertTrue(changed.exists())

    def test_backup_preserves_previous_file_when_id_cannot_be_restored(self):
        session = StudySession("Art", 10, date.today())
        self.history.save("one", session)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "backup.json"
            self.history.backup(path)
            original = path.read_bytes()
            self.history.save("x" * 201, session)
            with self.assertRaises(ValueError):
                self.history.backup(path)
            self.assertEqual(path.read_bytes(), original)

    def test_backup_exports_saved_ids_and_rejects_the_history_folder(self):
        self.history.save("one", StudySession("Maths", 12, date.today()))
        with self.assertRaises(ValueError):
            self.history.backup(self.folder / "one.json")
        with TemporaryDirectory() as dest:
            path = Path(dest) / "backup.json"
            self.assertEqual(self.history.backup(path), 1)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["sessions"][0]["id"], "one")

    def test_checksum_detects_valid_looking_edits_before_confirmation(self):
        from unittest.mock import Mock

        self.history.save("one", StudySession("Art", 12, date.today()))
        with TemporaryDirectory() as dest:
            path = Path(dest) / "backup.json"
            self.history.backup(path)
            data = json.loads(path.read_text(encoding="utf8"))
            self.history.delete("one")
            data["sessions"][0]["minutes"] = 13
            confirm = Mock()
            for key in ("changed", "missing"):
                if key == "missing":
                    del data["sha256"]
                path.write_text(json.dumps(data), encoding="utf8")
                with self.assertRaises(ValueError):
                    self.history.restore(path, confirm=confirm)
            confirm.assert_not_called()
            self.assertEqual(self.history.load(), [])
            data["format"] = "FocusTime-history-1"
            path.write_text(json.dumps(data), encoding="utf8")
            self.assertEqual(self.history.restore(path), 1)

    def test_restore_rejects_nonportable_names_before_writing(self):
        row = {"subject": "Math", "minutes": 25, "completed_on": "2026-12-18"}
        with TemporaryDirectory() as folder:
            backup = Path(folder) / "sessions.json"
            for key in ("CON", "lpt1.notes", "a" * 201, chr(0x4e00) * 90):
                with self.subTest(key=key):
                    rows = [dict(row, id="valid"), dict(row, id=key)]
                    backup.write_text(json.dumps({"format": "FocusTime-history-1", "sessions": rows}))
                    with self.assertRaises(ValueError):
                        self.history.restore(backup)
                    self.assertEqual(list(self.folder.iterdir()), [])

    def test_duplicate_json_fields_cannot_silently_change_minutes(self):
        record = ('{"subject":"Maths","minutes":20,"minutes":30,'
                  '"completed_on":"2026-12-19","id":"one"}')
        with TemporaryDirectory() as folder:
            backup = Path(folder) / "backup.json"
            backup.write_text('{"format":"FocusTime-history-1","sessions":[' + record + ']}')
            with self.assertRaises(ValueError):
                self.history.restore(backup)
            self.assertEqual(self.history.load(), [])
        self.history.record_path("one").write_text(record)
        with self.assertRaises(ValueError):
            self.history.load()

    def test_restore_is_repeatable_and_rejects_conflicts_before_writing(self):
        with TemporaryDirectory() as folder:
            backup = Path(folder) / "sessions.json"
            source = StudyHistory(Path(folder) / "history")
            source.save("one", StudySession("Maths", 10, date.today()))
            source.backup(backup)
            self.assertEqual(self.history.restore(backup), 1)
            self.assertEqual(self.history.restore(backup), 0)
            row = json.loads(backup.read_text())["sessions"][0]
            for bad in (dict(row, id="../escape"), dict(row, minutes=11), dict(row, minutes=False)):
                backup.write_text(json.dumps({"format": "FocusTime-history-1",
                                              "sessions": [dict(row, id="new"), bad]}))
                with self.assertRaises(ValueError):
                    self.history.restore(backup)
                self.assertEqual(self.history.load(), source.load())

    def test_export_protects_formulas_after_whitespace(self):
        path = self.folder / "report.csv"
        names = ["  =1+1", "\n@SUM(A1)", "  Maths"]
        export_csv([StudySession(name, 5, date.today()) for name in names], path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual([row[1] for row in rows[1:]], ["'" + names[0], "'" + names[1], names[2]])

    def test_failed_csv_write_preserves_existing_export(self):
        path = self.folder / "report.csv"
        path.write_bytes(b"previous export")
        sessions = [StudySession("Maths", 5, date.today()), StudySession("\ud800", 5, date.today())]
        with self.assertRaises(UnicodeEncodeError):
            export_csv(sessions, path)
        self.assertEqual(path.read_bytes(), b"previous export")
        self.assertEqual(list(self.folder.iterdir()), [path])

    def test_loaded_sessions_know_their_record_and_remove_deletes_it(self):
        self.history.save("first", StudySession("Maths", 25, date(2026, 3, 1)))
        self.history.save("second", StudySession("Python", 15, date(2026, 3, 2)))
        record = json.loads((self.folder / "first.json").read_text(encoding="utf-8"))
        self.assertEqual(record, {"subject": "Maths", "minutes": 25, "completed_on": "2026-03-01"})
        sessions = {session.session_id: session for session in self.history.load()}
        self.assertEqual(set(sessions), {"first", "second"})
        # The record name is not part of a session's value.
        self.assertEqual(sessions["first"], StudySession("Maths", 25, date(2026, 3, 1)))
        self.history.delete("first")
        self.assertEqual([session.session_id for session in self.history.load()], ["second"])

    def test_remove_rejects_names_outside_the_history_folder(self):
        outside = self.folder.parent / f"{self.folder.name}-outside.json"
        for bad_id in ("", ".", "..", "../x", "a/b", r"a\b", "C:x", None):
            with self.assertRaises(ValueError):
                self.history.delete(bad_id)
        self.assertFalse(outside.exists())

    def test_export_writes_dates_in_order_and_neutralises_formulas(self):
        sessions = [
            StudySession("Python", 15, date(2026, 3, 2)),
            StudySession("=SUM(A1)", 25, date(2026, 3, 1)),
            StudySession("Économie", 30, date(2026, 3, 2)),
        ]
        path = self.folder / "export" / "history.csv"
        export_csv(sessions, path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        self.assertEqual(rows, [
            ["Date", "Subject", "Minutes"],
            ["2026-03-01", "'=SUM(A1)", "25"],
            ["2026-03-02", "Python", "15"],
            ["2026-03-02", "Économie", "30"],
        ])


class TestPreferences(unittest.TestCase):
    def test_excessively_nested_preferences_fall_back_to_defaults(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "preferences.json"
            path.write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
            prefs, message = Preferences.load(path)
            self.assertEqual(prefs, Preferences())
            self.assertIn("defaults", message)

    def test_windows_utf8_marker_preserves_saved_theme(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"theme":"Light"}', encoding="utf-8-sig")
            prefs, error = Preferences.load(path)
            self.assertEqual((prefs.theme, error), ("Light", ""))

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "preferences.json"

    def test_older_settings_files_get_the_new_alert_defaults(self):
        self.path.write_text(json.dumps({"theme": "Light", "daily_goal": 60, "study": 30,
                                         "short_break": 5, "long_break": 15}), encoding="utf-8")
        preferences, error = Preferences.load(self.path)
        self.assertEqual(error, "")
        self.assertEqual((preferences.theme, preferences.study), ("Light", 30))
        self.assertEqual((preferences.sound, preferences.bring_to_front), (True, True))
        self.assertEqual((preferences.auto_start_breaks, preferences.auto_start_study),
                         (False, False))

    def test_switch_settings_must_be_true_or_false(self):
        self.path.write_text(json.dumps({"sound": 1}), encoding="utf-8")
        preferences, error = Preferences.load(self.path)
        self.assertEqual(preferences, Preferences())
        self.assertIn("could not be read", error)

    def test_unreadable_settings_are_logged_by_file_name(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertLogs("focustime.preferences", "WARNING") as captured:
            Preferences.load(self.path)
        self.assertIn("preferences.json", captured.output[0])
        self.assertIn("JSONDecodeError", captured.output[0])

    def test_missing_settings_are_normal_and_not_logged(self):
        with self.assertNoLogs("focustime", "DEBUG"):
            self.assertEqual(Preferences.load(self.path), (Preferences(), ""))


class TestHistoryLogging(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.history = StudyHistory(self.folder)

    def test_an_unreadable_record_is_named_in_the_log_without_its_subject(self):
        self.history.save("good", StudySession("Maths", 25, date(2026, 3, 1)))
        (self.folder / "broken.json").write_text(
            json.dumps({"subject": "Secret thesis", "minutes": 0, "completed_on": "2026-03-02"}),
            encoding="utf-8")
        with self.assertLogs("focustime.history", "ERROR") as captured:
            with self.assertRaises(ValueError):
                self.history.load()
        line = captured.output[0]
        self.assertIn("broken.json", line)
        self.assertIn("ValueError: Session minutes must be a positive integer.", line)
        self.assertNotIn("Secret thesis", line)
        self.assertNotIn(str(self.folder), line)

    def test_a_record_with_a_missing_field_is_logged(self):
        (self.folder / "partial.json").write_text(json.dumps({"minutes": 25}), encoding="utf-8")
        with self.assertLogs("focustime.history", "ERROR") as captured:
            with self.assertRaises(KeyError):
                self.history.load()
        self.assertIn("partial.json", captured.output[0])
        self.assertIn("KeyError", captured.output[0])

    def test_reading_good_records_logs_nothing(self):
        self.history.save("good", StudySession("Maths", 25, date(2026, 3, 1)))
        with self.assertNoLogs("focustime", "DEBUG"):
            self.assertEqual(len(self.history.load()), 1)


if __name__ == "__main__":
    unittest.main()
