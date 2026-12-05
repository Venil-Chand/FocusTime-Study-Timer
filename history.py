"""Store completed study sessions as JSON in the user's home folder."""

from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class StudySession:
    subject: str
    minutes: int
    completed_on: date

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
        paths = sorted(self.folder.glob("*.json"),
                       key=lambda path: path.stat().st_mtime_ns, reverse=True)
        for path in paths:
            data = json.loads(path.read_text(encoding="utf-8"))
            sessions.append(StudySession(data["subject"], data["minutes"],
                                         date.fromisoformat(data["completed_on"])))
        return sessions

    def save(self, session_id, session):
        """Write one record atomically so an interrupted write leaves no partial JSON."""
        record = asdict(session)
        record["completed_on"] = session.completed_on.isoformat()
        write_json(self.folder / f"{session_id}.json", record)


def write_json(path, data):
    """Replace a JSON file only after its new contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                suffix=".tmp", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(data, stream, ensure_ascii=False)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
