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
        for path in sorted(self.folder.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            sessions.append(StudySession(data["subject"], data["minutes"],
                                         date.fromisoformat(data["completed_on"])))
        return sessions

    def save(self, session_id, session):
        """Write one record atomically so an interrupted write leaves no partial JSON."""
        self.folder.mkdir(parents=True, exist_ok=True)
        record = asdict(session)
        record["completed_on"] = session.completed_on.isoformat()
        stream = NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.folder,
                                    suffix=".tmp", delete=False)
        temporary = Path(stream.name)
        try:
            with stream:
                json.dump(record, stream, ensure_ascii=False)
            temporary.replace(self.folder / f"{session_id}.json")
        finally:
            temporary.unlink(missing_ok=True)
