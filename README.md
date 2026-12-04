# FocusTime Study Timer

A beginner-friendly Pomodoro study timer written in Python. You study in focused blocks with short breaks between them, and take a longer break after every four finished study sessions.

**Status:** the timer logic and its tests are finished. There is no window yet, so for now you use FocusTime from Python, as shown below.

## What it does

- Counts down a study session (25 minutes by default), a short break (5 minutes) and a long break (15 minutes).
- Suggests a short break after each finished study session, and a long break after four. You can start the break or skip it.
- Lets you pause, resume and reset the countdown. Resetting a study session cancels it, so it is not counted.
- Asks for the subject you are studying before a session can start.
- Accepts custom durations in whole minutes, and rejects zero, negative numbers, decimals and words.
- Keeps time with the computer's clock, so the countdown stays accurate even when it is not checked every second.

## Requirements

Python 3.12 or newer (tested on Python 3.12 and 3.14). FocusTime uses only Python's standard library, so there is nothing else to install.

## Run the tests

Open a terminal in the project folder and run:

```bash
python -m unittest
```

On macOS and Linux, use `python3` instead of `python`. All 42 tests should pass. They use a fake clock, so they finish instantly instead of waiting in real time.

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
| `timer.py` | `StudyTimer`: one countdown with start, pause, resume and reset. `format_mmss` shows seconds as MM:SS. |
| `pomodoro.py` | `PomodoroCycle`: the study and break rules. `parse_minutes` checks the durations a student enters. |
| `tests/` | Tests for both files, written with `unittest`. |

## Python concepts used

- **Classes and properties:** `StudyTimer` and `PomodoroCycle` keep their state in an object, and properties such as `cycle.phase` check the clock each time they are read.
- **Input validation with exceptions:** bad durations and blank subjects raise `ValueError` with a message a student can understand. `True` and `False` are rejected on purpose, because in Python a `bool` is a kind of `int`.
- **A clock that only moves forward:** `time.monotonic()` is not affected when the computer's clock is changed, so the countdown cannot jump.
- **Testing with a fake clock:** the timer accepts a `clock` function, so the tests can move time forward by hand.
- **f-strings** for building messages such as `f"Studying {self.subject}."`.

## Not built yet

- A window to show the timer and its buttons.

## License

[MIT](LICENSE) © 2026 Venil Chand. You may use, change and share FocusTime, as long as the copyright and license notice stay with it.
