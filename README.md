# FocusTime Study Timer

A beginner-friendly Pomodoro study timer written in Python. You study in focused blocks with short breaks between them, and take a longer break after every four finished study sessions.

FocusTime is a desktop dashboard built with CustomTkinter and Matplotlib. It keeps your timer settings and study history on your computer.

![Dark FocusTime dashboard with the circular timer and daily goal card](docs/screenshots/dashboard-dark.png)

The screenshots show the running Windows app with sample records created for the visual review. See the [daily chart](docs/screenshots/analytics-daily-dark.png), [monthly chart](docs/screenshots/analytics-monthly-dark.png), [session history](docs/screenshots/history-dark.png), and [light theme settings](docs/screenshots/settings-light.png).

## What it does

- Counts down a study session (25 minutes by default), a short break (5 minutes) and a long break (15 minutes).
- Suggests a short break after each finished study session, and a long break after four. You can start the break or skip it.
- Lets you pause, resume and reset the countdown. Resetting a study session cancels it, so it is not counted.
- Asks for the subject you are studying before a session can start.
- Accepts custom durations in whole minutes, and rejects zero, negative numbers, decimals and words.
- Keeps time with the computer's clock, so the countdown stays accurate even when it is not checked every second.
- Tracks daily goal progress and shows completed sessions and study time in the dashboard.
- Charts daily and monthly study time and compares subjects in a selected period.
- Saves completed study sessions, custom durations, the daily goal, and your preferred theme locally.

## Requirements

Python 3.12 or newer with Tkinter enabled. This release was tested on Windows with Python 3.14.10.

## Run FocusTime

Open a terminal in the project folder and run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Enter a subject or pick one of your three **Recent subjects**, then select **Start study**. The primary button changes to **Pause** or **Resume** as the session progresses. When a study session finishes, choose **Start break** or **Skip break**. The cycle counter returns to zero after you finish or skip the long break.

While browsing another view, select the countdown at the top right to return to the timer. In Analytics, **Today** and **This month** return to the current period and keep your subject filter.

Open **Settings** to change the three durations, set your daily goal in whole minutes, or switch the dark and light themes. Apply duration changes before starting the next countdown.

## Study analytics

Open **Analytics** and select **Daily** or **Monthly**. Use the arrows to move one day or month at a time, or enter a date and select **Go**. The trend ends at the selected day or month and covers up to seven days or six months. The summary and subject breakdown cover the selected day or calendar month. The subject filter applies to both charts and the summary. Hover over a bar to see its value.

**History** lists the latest 50 completed sessions and shows the total time across all saved sessions. FocusTime assigns each record to the local date on which it detects completion. Pauses, breaks, and reset countdowns add no study minutes.

FocusTime stores one JSON file per completed session in `~/.focustime/history` and saves settings in `~/.focustime/preferences.json`. Keep the `.focustime` folder to retain both when moving to another computer.

## Ask Codex about your study time

The local **FocusTime** plugin answers questions using the same completed sessions as the desktop dashboard. From the repository folder, install it with the Codex CLI:

```powershell
codex plugin marketplace add .
codex plugin add focustime@focustime-local
```

In a new local Codex chat, select **FocusTime** and ask “How much did I study today?” or “Which subject did I spend the most time on this month?” The plugin counts through today's local date. It reads history on your computer and returns totals to the chat, including subject names when a breakdown is requested. The desktop app can be closed while you use the plugin.

## Run the tests

Open a terminal in the project folder and run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python` after creating the environment with `python3 -m venv .venv`. The tests use a fake clock so they can advance sessions without waiting for the full countdown. The GUI tests need a Tk display and skip if they cannot open a window.

## Try it from Python

Start Python in the project folder (`python`, or `python3`), then:

```python
>>> from pomodoro import PomodoroCycle
>>> cycle = PomodoroCycle(study_minutes=1, short_break_minutes=1, long_break_minutes=2)
>>> cycle.status_message
'Enter a subject, then start a study session.'
>>> cycle.set_subject("Python Programming")
>>> cycle.start_study()
True
>>> cycle.display()
'01:00'
>>> cycle.pause()
True
>>> cycle.status_message
'Paused. Python Programming will continue when you resume.'
>>> cycle.resume()
True
>>> cycle.reset()
>>> cycle.phase, cycle.display()
('ready', '01:00')
```

Call `cycle.display()` again while a session is running to see the time go down. When a study session reaches 00:00, `cycle.status_message` suggests a break, and `cycle.start_break()` or `cycle.skip_break()` continues the cycle.

## Project structure

| File | What it does |
|---|---|
| `main.py` | Creates the Tkinter window, connects buttons to the cycle and schedules display updates. |
| `timer.py` | `StudyTimer`: one countdown with start, pause, resume and reset. `format_mmss` shows seconds as MM:SS. |
| `pomodoro.py` | `PomodoroCycle`: the study and break rules. `parse_minutes` checks the durations a student enters. |
| `history.py` | Saves and reloads completed study sessions as JSON. |
| `preferences.py` | Loads saved durations, goal, and theme. |
| `ui.py` | Defines the themes, shared widgets, and countdown ring. |
| `study_views.py` | Displays the daily goal and recent session history. |
| `analytics.py` | Groups sessions by date and subject and embeds Matplotlib charts. |
| `tests/` | Countdown, Pomodoro, analytics and Tkinter tests written with `unittest`. |

## Python concepts used

- **Classes and properties:** `StudyTimer` and `PomodoroCycle` keep their state in an object, and properties such as `cycle.phase` check the clock each time they are read.
- **Input validation with exceptions:** bad durations and blank subjects raise `ValueError` with a message a student can understand. `True` and `False` are rejected on purpose, because in Python a `bool` is a kind of `int`.
- **A clock that only moves forward:** `time.monotonic()` is not affected when the computer's clock is changed, so the countdown cannot jump.
- **Testing with a fake clock:** the timer accepts a `clock` function, so the tests can move time forward by hand.
- **f-strings** for building messages such as `f"Studying {self.subject}."`.

## License

[MIT](LICENSE) © 2026 Venil Chand. You may use, change and share FocusTime, as long as the copyright and license notice stay with it.
