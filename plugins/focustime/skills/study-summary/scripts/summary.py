"""Summarize FocusTime's local JSON records for the Codex plugin."""

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import sys


def summarize(history_dir, period, today, by_subject=False):
    start = today if period == "today" else today.replace(day=1)
    minutes = 0
    count = 0
    subjects = Counter()
    try:
        paths = list(history_dir.iterdir())
    except FileNotFoundError:
        paths = []  # FocusTime creates this folder after the first completion.

    for path in paths:
        if path.suffix.lower() != ".json":
            continue
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        completed = date.fromisoformat(data["completed_on"])
        subject = data["subject"]
        duration = data["minutes"]
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("Invalid subject")
        if type(duration) is not int or duration <= 0:
            raise ValueError("Invalid session duration")
        if start <= completed <= today:
            minutes += duration
            count += 1
            if by_subject:
                subjects[subject] += duration

    report = {
        "start_date": start.isoformat(),
        "end_date": today.isoformat(),
        "total_minutes": minutes,
        "completed_sessions": count,
    }
    if by_subject:
        ranked = sorted(subjects, key=lambda name: (-subjects[name], name.casefold(), name))
        report["subjects"] = [{"subject": name, "minutes": subjects[name]} for name in ranked]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", choices=("today", "this-month"))
    parser.add_argument("--by-subject", action="store_true", help="Include ranked subject totals")
    args = parser.parse_args()
    try:
        history_dir = Path.home() / ".focustime" / "history"
        result = summarize(history_dir, args.period, date.today(), args.by_subject)
    except (ValueError, KeyError, TypeError, RecursionError):
        print("A saved FocusTime session is invalid. The total is unavailable.", file=sys.stderr)
        return 1
    except (OSError, RuntimeError):
        print("Could not access the local FocusTime history folder or its files.", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
