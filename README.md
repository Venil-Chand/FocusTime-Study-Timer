# FocusTime Study Timer

[![CI](https://github.com/Venil-Chand/FocusTime-Study-Timer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Venil-Chand/FocusTime-Study-Timer/actions/workflows/ci.yml)

A beginner-friendly Pomodoro study timer written in Python. You study in focused blocks with short breaks between them, and take a longer break after every four finished study sessions.

FocusTime is a desktop dashboard built with CustomTkinter and Matplotlib. It keeps your timer settings and study history on your computer.

## History tools

In Settings, enable daily history backups to save the first nonempty history loaded each local day, including at launch or after midnight while running. The **daily-backups** folder beside the history directory holds private dated JSON snapshots. They require hard links, may retain deleted subjects and are kept indefinitely by default. Choose 7 or 30 to delete older marked daily snapshots after a successful new snapshot. Manual exports, older unmarked files and snapshots with invalid session records are excluded. Turning backups off stops new snapshots. Keep a separate copy off-device.

New version 2 backups include a SHA-256 checksum verified before restore and retention. It detects accidental changes, not malicious replacement. Older version 1 backups remain readable without a checksum. Older apps cannot read version 2.

Use **Back up history** to save completed sessions as a JSON file outside the history folder. Before replacing a backup, FocusTime automatically checks session IDs against the restore rules. Keep this file private because it contains subject names and dates. **Restore / CSV** accepts JSON or UTF-8 CSV with the exact Date,Subject,Minutes header, ISO dates through today, single-line subjects and positive minutes. Validation stops at the first malformed record and reports its starting line and correction without displaying private values. CSV matches existing rows by date, subject and minutes including repeat counts. A leading spreadsheet protection apostrophe before a formula character is removed. Use JSON for exact IDs and literal apostrophes. The confirmation previews the new and already saved session counts plus the dates and study time of new sessions before confirmation. It adds missing records, skips exact matches and rejects conflicting IDs. Records and backups with duplicate JSON fields are rejected to avoid silently changing a session. If a write fails, retry with the same file. Restoring requires a filesystem supporting hard links, such as NTFS. Settings are stored separately.

**Monthly report** shows progress against the full month’s target (weekly minutes scaled to calendar days and rounded up, with progress allowed above 100%). It also shows month-to-date time, sessions, active days, the earliest highest-total day and the three most studied subjects. The comparison covers the previous month through the same day number or its last day, whichever comes first. **Save year** exports the selected year (current through today, previous, or earlier years with records) with time, session counts and active days for each month. Annual reports list every subject by study time and highlight the longest streak within the selected year, the earliest highest-minute day and session milestones (10, 50, 100, 250, 500 and 1,000). They compare minutes through the same calendar day last year (February 28 for a leap-day cutoff). **Save monthly report** writes the same summary to a UTF-8 text file outside the history folder. Review subject names before sharing.

**Weekly report** shows daily minutes from Monday through today, active days, average minutes per active day (rounded to whole minutes) and the previous full week's total. Select an exact subject beside the weekly button or keep All subjects.

## Windows installation

Download the Windows x64 ZIP from the approved release or the Windows package workflow artifact. Extract the entire ZIP, open the FocusTime folder, and double-click **FocusTime.exe**. Keep the adjacent **_internal** folder with it. Python is included. [Release notes, checksums and troubleshooting](docs/windows-release.md).

![Dark FocusTime dashboard with the circular timer and daily goal card](docs/screenshots/dashboard-dark.png)

The screenshots show the running Windows app with sample records created for the visual review. See a [short break in the light theme](docs/screenshots/dashboard-break-light.png), the [daily chart](docs/screenshots/analytics-daily-dark.png), [monthly chart](docs/screenshots/analytics-monthly-dark.png), [session history](docs/screenshots/history-dark.png), and [light theme settings](docs/screenshots/settings-light.png).

## What it does

- Counts down a study session (25 minutes by default), a short break (5 minutes) and a long break (15 minutes).
- Suggests a short break after each finished study session, and a long break after four. You can start the break or skip it.
- Lets you pause, resume and reset the countdown. Resetting a study session cancels it, so it is not counted.
- Asks for the subject you are studying before a session can start.
- Plays a sound and brings the window to the front when a study session or break ends. It can also start the next break or study session for you.
- Shows the countdown in the window title, so you can see it on the taskbar while you work in another app.
- Colours the timer by mode: green for study, blue for a short break and purple for a long break.
- Accepts custom durations in whole minutes, or one of three presets, and rejects zero, negative numbers, decimals and words.
- Keeps time with the computer's clock, so the countdown stays accurate even when it is not checked every second.
- Tracks daily and weekly goal progress (Monday start, 630 minutes by default, configurable in Settings), your study streak, this week against last week, and your all-time total on the dashboard.
- Charts daily and monthly study time and compares subjects in a selected period.
- Lists your sessions by day, lets you search them by subject, remove one saved by mistake, and export them to a CSV file.
- Saves completed study sessions, custom durations, the daily goal, alert choices and your preferred theme locally.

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

The **Pomodoro cycle** card ticks off each finished session and highlights the one in progress. Under the timer, **Study streak** counts the days in a row with at least one completed session. It stays alive until the end of today, so studying yesterday keeps your streak while you have not studied yet today. A reminder appears when your streak needs a session today. **This week** runs from Monday. Monthly reports include year-to-date study time and distinct study days. They show the percentage of elapsed days with a session and list the weekdays with the highest total study time, including ties. They scale your weekly goal to the calendar month, rounding up to whole minutes. The all-subject weekly report shows the minutes still needed and the daily pace through Sunday, including today.

Open **Settings** to:

- pick the **Classic** (25 · 5 · 15), **Deep work** (50 · 10 · 30) or **Quick** (15 · 3 · 10) preset, or enter your own minutes and select **Apply durations**. Durations change before the next countdown, not during one.
- choose what happens **when a countdown ends**: play a sound, bring FocusTime to the front, start breaks automatically, and start the next study session automatically after a break. Skipping a break never starts a session for you.
- switch the dark and light themes, and set your daily goal in whole minutes.

### Keyboard shortcuts

| Key | Action |
|---|---|
| Space | Start, pause or resume the countdown (ignored while you type in a text field) |
| Enter | Start studying from the subject field |
| Ctrl+R | Reset the countdown. After more than one minute of study, confirm before discarding the session. The Reset button asks the same question. |
| Ctrl+L | Return to the Dashboard and focus the Subject field when ready to study |
| Ctrl+S | Skip the break |
| Ctrl+1 to Ctrl+4 | Open Dashboard, Analytics, History or Settings |
| Page Up / Page Down | Scroll the page, for example to reach the charts below the last control |

Press Tab to move between controls and Space or Enter to use the one that is highlighted. Tab skips controls that are greyed out, and the page scrolls to show the control you reach. In a dropdown such as the theme or the Analytics subject, Up and Down choose the previous or next item, and Space, Enter or Alt+Down opens the list. In Analytics, the arrow keys switch between Daily and Monthly.

## Study analytics

Open **Analytics** and select **Daily** or **Monthly**. Use the arrows to move one day or month at a time, or enter a date and select **Go**. The trend ends at the selected day or month and covers up to seven days or six months. The summary and subject breakdown cover the selected day or calendar month. The subject filter applies to both charts and the summary. Hover over a bar to see its value.

**History** groups completed sessions by day, newest first. Use **Older** and **Newer** to browse 50 sessions at a time. Use **From** and **To** with YYYY-MM-DD dates and press **Apply**. Both boundaries are inclusive and optional. **Search subjects** searches across the full history and takes you to the first page of matches. Each day’s heading includes all matching sessions for that day, even when they span two pages. The total at the top covers all saved sessions.

Open **Calendar** in History for a Monday-first heatmap of the current month or a month with saved sessions. Select a subject for its daily minutes or choose All subjects. The calendar compares completed months in full and the current month through the equivalent previous day number, capped at month end. It is independent of search filters. Press Page Up for an older available month, Page Down for a newer one or Home for the current month. Reopen to refresh. **Save PNG** exports the selected month with the subject label and totals, so check the image before sharing.

**Edit** corrects a saved subject, duration (1–1440 minutes) and date through today. Press Escape to cancel. **Remove** deletes a session saved by mistake after you confirm. **Undo removal** restores up to ten removed sessions, newest removal first, until you close the app. The button shows how many removals remain available. Undo requires hard links and never replaces an existing record. A conflicting removal moves behind the others so you can continue undoing. **Export matches** applies the current dates and subject search and exports all matching pages. **Export CSV** saves every session to a .csv file outside the history folder with the date, subject and minutes. FocusTime dates each record by the local time at which its countdown reached 00:00. Pauses, breaks, reset countdowns and time the computer spent asleep add no study minutes.

### When the computer sleeps

Only time the computer is awake counts as study. If the computer sleeps or hibernates during a study session, the countdown stops at the moment of sleep. When the computer wakes, the session stays **paused** and FocusTime shows *Paused while your computer was asleep*. Select **Resume** when you are ready. The time you studied before the sleep is kept, and a session is never completed just because the computer slept through its end.

Breaks keep counting while the computer sleeps, so a break that ends during the sleep is over when you return. Nothing starts by itself just after waking, even with **Start breaks automatically** or **Start the next study session automatically** turned on. A session that reached 00:00 just before a sleep keeps the date it ended on, even if the computer wakes after midnight.

FocusTime tells awake time from sleep by comparing two system clocks:

| Platform | Stops while asleep | Keeps counting while asleep |
|---|---|---|
| Windows | `QueryUnbiasedInterruptTime` | `GetTickCount64` |
| Linux | `CLOCK_MONOTONIC` | `CLOCK_BOOTTIME` |

Limitations:

- On PCs with **Modern Standby**, Windows may count part of a standby as awake time. FocusTime normally checks its clocks ten times a second, so it also treats any gap of more than 60 seconds in which it could not run as sleep. This was checked on a PC with classic S3 sleep, not on a Modern Standby PC.
- On other platforms, such as macOS, FocusTime uses `time.monotonic()` and does not assume whether it counts sleep. It still pauses after a gap of more than 60 seconds in which it could not run.
- The log records which clocks are in use and how long the computer slept, but never your subjects.

FocusTime stores one JSON file per completed session in `~/.focustime/history` and saves settings in `~/.focustime/preferences.json`. Keep the `.focustime` folder to retain both when moving to another computer.

### If something goes wrong

FocusTime writes problems it handles, and any unexpected error, to `~/.focustime/logs/desktop.log`. On Windows that is `%USERPROFILE%\.focustime\logs\desktop.log`. For example, if History shows **History unavailable**, the log names the record file that could not be read and says why. Each start adds one line with the FocusTime, Python, Tk and Windows versions.

The log contains file names, error messages and version numbers. It does not contain your subjects or study minutes. It keeps at most about 750 KB: the current file and two older ones. Attach it when you report a problem.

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
| `main.py` | Creates the Tkinter window, connects buttons and keyboard shortcuts to the cycle, sounds alerts and schedules display updates. |
| `timer.py` | `StudyTimer`: one countdown with start, pause, resume and reset. `format_mmss` shows seconds as MM:SS. |
| `clocks.py` | The awake and elapsed clocks for each platform, and `AwakeClock`, which leaves sleep out of study time. |
| `pomodoro.py` | `PomodoroCycle`: the study and break rules. `parse_minutes` checks the durations a student enters. |
| `history.py` | Saves and reloads completed study sessions as JSON. |
| `preferences.py` | Loads saved durations, goal, alert choices and theme. |
| `diagnostics.py` | Sets up the rotating log file and records start-up details and errors. |
| `desktop.py` | Starts the packaged Windows app and reports start-up failures. |
| `ui.py` | Defines the themes, mode colours, shared widgets, alert sound and countdown ring. |
| `study_views.py` | Displays the daily goal, progress tiles, recent subjects and grouped session history. |
| `analytics.py` | Groups sessions by date and subject, works out streaks and weekly totals, and embeds Matplotlib charts. |
| `scripts/capture_screenshots.py` | Recreates the README screenshots with sample sessions in a temporary folder. |
| `tests/` | Countdown, Pomodoro, history, analytics and Tkinter tests written with `unittest`. |

## Python concepts used

- **Classes and properties:** `StudyTimer` and `PomodoroCycle` keep their state in an object, and properties such as `cycle.phase` check the clock each time they are read.
- **Input validation with exceptions:** bad durations and blank subjects raise `ValueError` with a message a student can understand. `True` and `False` are rejected on purpose, because in Python a `bool` is a kind of `int`.
- **A clock that only moves forward:** the countdown uses clocks that are not affected when the computer's clock is changed, so it cannot jump. Study time uses a clock that also stops while the computer sleeps.
- **Calling Windows from Python with `ctypes`:** `clocks.py` calls `QueryUnbiasedInterruptTime` in `kernel32.dll` and passes a pointer for Windows to fill in.
- **Testing with a fake clock:** the timer accepts a `clock` function, so the tests can move time forward by hand.
- **f-strings** for building messages such as `f"Studying {self.subject}."`.
- **Logging with named loggers:** each module writes to a child logger such as `focustime.history`. Messages pass up to the `focustime` logger, which owns the one rotating log file.

## License

[MIT](LICENSE) © 2026 Venil Chand. You may use, change and share FocusTime, as long as the copyright and license notice stay with it.
