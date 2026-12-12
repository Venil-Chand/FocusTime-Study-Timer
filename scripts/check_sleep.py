"""Manual check for issue #15: put the computer to sleep during a study session.

This runs FocusTime's real study and break rules with the real system clocks,
but without a window, so it also works where Tk cannot load (for example under
Windows Smart App Control). It saves nothing.

    python scripts/check_sleep.py            # a 2-minute study session
    python scripts/check_sleep.py 5          # a 5-minute study session

1. Start it and wait for a few "studying" lines.
2. Put the computer to sleep for at least one minute, then wake it.
3. Expect "Woke after ... asleep" and "paused", with the time left from before the sleep.
4. The script resumes 10 seconds later, as a student would, and prints when the
   session reached 00:00. That time must not include the sleep.
"""

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pomodoro import PomodoroCycle, parse_minutes  # noqa: E402


def main():
    minutes = parse_minutes(sys.argv[1]) if len(sys.argv) > 1 else 2
    cycle = PomodoroCycle(study_minutes=minutes)
    print(f"Clocks: {cycle.clock_name}")
    cycle.set_subject("Sleep check")
    cycle.start_study()
    print(f"{time.strftime('%H:%M:%S')}  started a {minutes}-minute study session")
    resume_at = None
    last_line = 0.0
    while cycle.phase == "studying":
        asleep, paused = cycle.check_sleep()
        if asleep:
            print(f"{time.strftime('%H:%M:%S')}  Woke after {asleep:.0f} s asleep; "
                  f"{'paused' if paused else 'not paused'} with {cycle.display()} left")
            resume_at = time.monotonic() + 10 if paused else resume_at
        if resume_at is not None and time.monotonic() >= resume_at:
            cycle.resume()
            resume_at = None
            print(f"{time.strftime('%H:%M:%S')}  resumed with {cycle.display()} left")
        if time.monotonic() - last_line >= 5:
            print(f"{time.strftime('%H:%M:%S')}  {cycle.timer_state:8} {cycle.display()} left")
            last_line = time.monotonic()
        time.sleep(0.1)
    print(f"{time.strftime('%H:%M:%S')}  session reached 00:00 at {cycle.completed_at:%Y-%m-%d %H:%M:%S}")


if __name__ == "__main__":
    main()
