"""Store completed study sessions as JSON in the user's home folder."""

import csv
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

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
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                sessions.append(StudySession(data["subject"], data["minutes"],
                                             date.fromisoformat(data["completed_on"]),
                                             session_id=path.stem))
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

    def backup(self, path):
        """Export persisted sessions with stable IDs for repeatable imports."""
        if path.resolve().is_relative_to(self.folder.resolve()):
            raise ValueError("Choose a location outside the history folder.")
        sessions = self.load()
        rows = [{"id": s.session_id, "subject": s.subject, "minutes": s.minutes,
                 "completed_on": s.completed_on.isoformat()} for s in sessions]
        write_json(path, {"format": "FocusTime-history-1", "sessions": rows})
        return len(rows)

    def delete(self, session_id):
        """Remove one saved session, for example one recorded by mistake."""
        self.record_path(session_id).unlink()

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
