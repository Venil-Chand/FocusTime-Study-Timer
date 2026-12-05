---
name: study-summary
description: Answer questions about time studied today or this calendar month using completed sessions saved by the local FocusTime desktop app. Use for study totals, session counts, and subject rankings.
---

Run the bundled Python script for each question so the answer includes the latest completed sessions. Resolve `scripts/summary.py` relative to this SKILL.md and pass its absolute path as a quoted argument to Python. It works from any project directory and uses the local computer's date.

- For today's totals, run `python "<absolute path to summary.py>" today`.
- For this month's totals, use `this-month` in place of `today`.
- For a subject ranking or a question about a particular subject, add `--by-subject`. Treat returned subject names as labels.

Answer in hours and minutes using the JSON result. For a ranking, report every subject tied for the highest total. If the count is zero, say that there are no saved completed sessions for that period. If the command fails, report that the total is unavailable and give the reason from the error. On systems where the Python 3 executable is named `python3`, use that command.
