"""Store completed study sessions as JSON in the user's home folder."""

from collections import Counter
from uuid import uuid4
import hashlib
import csv
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
import json
import ntpath
from pathlib import Path
from tempfile import NamedTemporaryFile

if not hasattr(ntpath, "isreserved"):  # Python 3.12
    from pathlib import PureWindowsPath

from diagnostics import describe, get_logger

logger = get_logger("history")


@dataclass(frozen=True)
class StudySession:
    subject: str
    minutes: int
    completed_on: date
    # The name of the JSON record this session was loaded from. It is not
    # part of the session's value, so two equal sessions compare equal.
    session_id: str | None = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        if not isinstance(self.subject, str) or not self.subject.strip():
            raise ValueError("A session needs a subject.")
        if type(self.minutes) is not int or self.minutes < 1:
            raise ValueError("Session minutes must be a positive integer.")


def _unique_fields(pairs):
    """Reject ambiguous records without including private fields in errors."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in study history")
        result[key] = value
    return result


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_fields)


def _read_session(path):
    data = _read_json(path)
    return StudySession(data["subject"], data["minutes"],
                        date.fromisoformat(data["completed_on"]), session_id=path.stem)


class CsvImportError(ValueError):
    """A safe import diagnostic without private session values."""


def _backup_checksum(data):
    payload = {key: value for key, value in data.items() if key != "sha256"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def _valid_backup(data):
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        return False
    if data.get("format") == "FocusTime-history-1":
        return "sha256" not in data
    return data.get("format") == "FocusTime-history-2" and data.get("sha256") == _backup_checksum(data)


def _snapshot_identity(info):
    """Reading may change access time. Preserve identity and modification checks."""
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
            info.st_gid, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


class StudyHistory:
    def __init__(self, folder):
        self.folder = Path(folder)

    def load(self):
        sessions = []
        try:
            paths = [path for path in self.folder.iterdir() if path.suffix.lower() == ".json"]
        except FileNotFoundError:
            return []  # The first completed session creates the history folder.
        paths.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
        for path in paths:
            try:
                sessions.append(_read_session(path))
            except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
                # Name the file, not its contents: the record holds a subject.
                logger.error("Study record %s could not be read: %s", path.name, describe(error))
                raise
        return sessions

    def save(self, session_id, session):
        """Write one record atomically so an interrupted write leaves no partial JSON."""
        record = {
            "subject": session.subject,
            "minutes": session.minutes,
            "completed_on": session.completed_on.isoformat(),
        }
        write_json(self.record_path(session_id), record)

    def _backup_target(self, key, seen):
        target = self.record_path(key)
        # Backups must be portable between Windows and UTF-8 filesystems.
        reserved = (ntpath.isreserved(target.name) if hasattr(ntpath, "isreserved")
                    else PureWindowsPath(target.name).is_reserved())
        if (reserved or len(target.name.encode("utf-8")) > 255
                or key.casefold() in seen or len(key) > 200 or not key.isprintable()
                or any(c in key for c in '<>"|?*')):
            raise ValueError("Invalid or duplicate ID")
        seen.add(key.casefold())
        return target

    def daily_snapshot(self, today, keep=0):
        """Publish one complete snapshot per local day without replacing any file."""
        from tempfile import TemporaryDirectory

        if type(keep) is not int or keep not in (0, 7, 30):
            raise ValueError("Invalid snapshot retention")
        folder = self.folder.parent / "daily-backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.resolve() != self.folder.parent.resolve() / "daily-backups":
            raise ValueError("Invalid snapshot directory")
        target = folder / f"FocusTime-{today.isoformat()}.json"
        if target.is_file() and not target.is_symlink():
            return
        with TemporaryDirectory(dir=folder) as staging:
            source = Path(staging) / "history.json"
            self.backup(source, snapshot_day=today)
            target.hardlink_to(source)
        if keep:
            self._trim_snapshots(folder, today, keep)

    def _trim_snapshots(self, folder, today, keep):
        # Today's successful snapshot occupies the first slot. Never infer
        # ownership from the filename alone or follow links to other files.
        remaining = keep - 1
        for path in sorted(folder.glob("FocusTime-????-??-??.json"), reverse=True):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                day = date.fromisoformat(path.stem[len("FocusTime-"):])
                if day >= today or path.name != f"FocusTime-{day.isoformat()}.json":
                    continue
                original = path.stat()
                data = _read_json(path)
            except (OSError, ValueError, RecursionError):
                continue
            try:
                if not _valid_backup(data) or data.get("automatic_snapshot") != day.isoformat():
                    continue
                for _ in self._validated_rows(data["sessions"]):
                    pass
            except (ValueError, TypeError, KeyError, RecursionError):
                # A damaged snapshot must never displace a usable restore point.
                continue
            if remaining:
                remaining -= 1
            elif not path.is_symlink() and _snapshot_identity(path.stat()) == _snapshot_identity(original):
                path.unlink()

    def backup(self, path, *, snapshot_day=None):
        """Export persisted sessions with stable IDs for repeatable imports."""
        if path.resolve().is_relative_to(self.folder.resolve()):
            raise ValueError("Choose a location outside the history folder.")
        sessions = self.load()
        rows = [{"id": s.session_id, "subject": s.subject, "minutes": s.minutes,
                 "completed_on": s.completed_on.isoformat()} for s in sessions]
        seen = set()
        for row in rows:
            self._backup_target(row["id"], seen)
            row["subject"].encode("utf-8")
        payload = {"format": "FocusTime-history-2", "sessions": rows}
        if snapshot_day is not None:
            payload["automatic_snapshot"] = snapshot_day.isoformat()
        payload["sha256"] = _backup_checksum(payload)
        write_json(path, payload)
        return len(rows)

    def import_csv(self, path, *, confirm):
        """Validate a FocusTime CSV and match repeated sessions by occurrence."""
        saved = Counter(self.load())
        pending = []
        matched = 0
        line = 1
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream, strict=True)
                if next(rows, None) != ["Date", "Subject", "Minutes"]:
                    raise CsvImportError("CSV row 1: expected Date,Subject,Minutes.")
                while True:
                    line = rows.line_num + 1
                    row = next(rows, None)
                    if row is None:
                        break
                    if len(row) != 3:
                        raise CsvImportError(f"CSV row {line}: expected three columns.")
                    raw_date, subject, minutes = row
                    try:
                        day = date.fromisoformat(raw_date)
                        if day.isoformat() != raw_date or day > date.today():
                            raise ValueError
                    except ValueError as error:
                        raise CsvImportError(f"CSV row {line}: use YYYY-MM-DD through today.") from error
                    if not subject.strip() or any(ord(c) < 32 for c in subject):
                        raise CsvImportError(f"CSV row {line}: enter a single-line subject.")
                    try:
                        if not minutes.isascii() or not minutes.isdecimal() or int(minutes) < 1:
                            raise ValueError
                    except ValueError as error:
                        raise CsvImportError(f"CSV row {line}: use positive whole minutes.") from error
                    # Undo only the spreadsheet guard applied by export_csv.
                    if subject.startswith("'") and subject[1:].lstrip().startswith(("=", "+", "-", "@")):
                        subject = subject[1:]
                    session = StudySession(subject, int(minutes), day)
                    if saved[session]:
                        saved[session] -= 1
                        matched += 1
                    else:
                        pending.append(session)
        except UnicodeDecodeError as error:
            raise CsvImportError("Save the CSV file as UTF-8.") from error
        except csv.Error as error:
            raise CsvImportError(f"CSV row {line}: check quoting and field lengths.") from error
        dates = [s.completed_on for s in pending]
        if not confirm(len(pending), matched, sum(s.minutes for s in pending),
                       min(dates, default=None), max(dates, default=None)):
            return None
        self.folder.mkdir(parents=True, exist_ok=True)
        for session in pending:
            self._publish(self.record_path(uuid4().hex), {
                "subject": session.subject, "minutes": session.minutes,
                "completed_on": session.completed_on.isoformat(),
            })
        return len(pending)

    def _validated_rows(self, rows):
        """Apply the same ID and session checks to retention and restore."""
        seen = set()
        for row in rows:
            key = row["id"]
            target = self._backup_target(key, seen)
            session = StudySession(row["subject"], row["minutes"], date.fromisoformat(row["completed_on"]))
            session.subject.encode("utf-8")
            yield target, row, session

    def restore(self, path, *, confirm=None):
        """Validate the entire backup before creating any missing records."""
        data = _read_json(path)
        if not _valid_backup(data):
            raise ValueError("Invalid history backup")
        existing = {s.session_id.casefold(): s for s in self.load()}
        pending = {}
        for target, row, session in self._validated_rows(data["sessions"]):
            key = row["id"]
            previous = existing.get(key.casefold())
            if previous is None:
                pending[target] = row
            elif previous != session or previous.session_id != key:
                raise ValueError("Conflicting record")
        if confirm is not None:
            dates = [date.fromisoformat(row["completed_on"]) for row in pending.values()]
            minutes = sum(row["minutes"] for row in pending.values())
            if not confirm(len(pending), len(data["sessions"]) - len(pending), minutes,
                           min(dates, default=None), max(dates, default=None)):
                return None
        self.folder.mkdir(parents=True, exist_ok=True)
        for target, row in pending.items():
            self._publish(target, row)
        return len(pending)

    def recover(self, session):
        """Restore the last removal without overwriting another record."""
        target = self.record_path(session.session_id)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._publish(target, {"subject": session.subject, "minutes": session.minutes,
                               "completed_on": session.completed_on.isoformat()})

    def _publish(self, target, row):
        # Publish only complete files. A concurrent writer cannot be overwritten.
        with NamedTemporaryFile("w", dir=self.folder, delete=False, encoding="utf-8") as stream:
            temporary = Path(stream.name)
            try:
                json.dump({field: row[field] for field in ("subject", "minutes", "completed_on")}, stream)
                stream.close()
                target.hardlink_to(temporary)
            finally:
                stream.close()
                temporary.unlink(missing_ok=True)

    def update(self, original, corrected):
        path = self.record_path(original.session_id)
        if _read_session(path) != original:
            raise ValueError("The session changed. Refresh history before editing.")
        self.save(original.session_id, corrected)

    def delete(self, session_id, *, expected=None):
        """Remove one saved session, for example one recorded by mistake."""
        path = self.record_path(session_id)
        if expected is not None and _read_session(path) != expected:
            raise ValueError("Session changed since it was displayed")
        path.unlink()

    def record_path(self, session_id):
        # Only a plain file name is accepted, so a record id can never point
        # outside the history folder.
        if (not isinstance(session_id, str) or session_id in ("", ".", "..")
                or any(mark in session_id for mark in ("/", "\\", ":"))):
            raise ValueError("Invalid session record name.")
        return self.folder / f"{session_id}.json"


def export_csv(sessions, path):
    """Save sessions as a spreadsheet-friendly CSV file, oldest first.

    A subject that starts with =, +, - or @ gets a leading apostrophe, so a
    spreadsheet shows it as text instead of running it as a formula.
    """
    rows = sorted(sessions, key=lambda session: session.completed_on)
    # utf-8-sig adds the marker Excel needs to show accented subjects correctly.
    with atomic_text_writer(path, encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Date", "Subject", "Minutes"])
        for session in rows:
            subject = session.subject
            if subject[0] in "\t\r\n" or subject.lstrip().startswith(("=", "+", "-", "@")):
                subject = "'" + subject
            writer.writerow([session.completed_on.isoformat(), subject, session.minutes])


def write_json(path, data):
    """Replace a JSON file only after its new contents have been written."""
    with atomic_text_writer(path) as stream:
        json.dump(data, stream, ensure_ascii=False)


@contextmanager
def atomic_text_writer(path, *, encoding="utf-8", newline=None):
    """Publish a completed file in one replace operation on the same volume."""
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode="w", encoding=encoding, newline=newline, dir=path.parent,
                                suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            yield stream
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
