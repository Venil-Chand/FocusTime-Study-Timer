"""Pomodoro study and break rules for FocusTime.

timer.py knows how to count down. This module decides what that countdown
means: a study session, a short break, or a long break.

A study session is counted only when its countdown reaches 00:00.
Reset and skipped time do not add a completed session.

Study countdowns use an AwakeClock, so time the computer spends asleep is
never study time. Breaks keep counting while it sleeps.
"""

from clocks import AwakeClock, system_clocks
from timer import StudyTimer


def parse_minutes(value):
    """Turn a student's entry into a positive whole number of minutes.

    Accepts 25 or the text "25". Text is allowed because a future text box
    gives us a string, not a number.

    Rejects zero, negative numbers, decimals, and words. True and False are
    rejected because, in Python, a bool is a kind of int.
    """
    if isinstance(value, bool):
        raise ValueError("Enter a positive whole number of minutes.")

    if isinstance(value, int):
        minutes = value
    elif isinstance(value, str):
        text = value.strip()
        if not text.isdecimal():
            raise ValueError("Enter a positive whole number of minutes.")
        try:
            minutes = int(text)
        except ValueError:
            raise ValueError("Enter a smaller number of minutes.") from None
    else:
        raise ValueError("Enter a positive whole number of minutes.")

    if minutes <= 0:
        raise ValueError("Duration must be greater than zero.")
    return minutes


class PomodoroCycle:
    """One cycle of study sessions and the breaks between them.

    The standard lengths are 25 minutes of study, a 5 minute short break,
    and a 15 minute long break after four finished study sessions.

    Phases:
    - ready: waiting for a study session.
    - studying: a study countdown is running or paused.
    - break_suggested: a study session finished, and the student can start
      or skip the break.
    - on_break: a break countdown is running or paused.

    This object owns one StudyTimer. Starting a new countdown replaces that
    timer, so two countdowns cannot run together.
    """

    def __init__(
        self,
        clock=None,
        study_minutes=25,
        short_break_minutes=5,
        long_break_minutes=15,
        on_study_completed=None,
        on_break_completed=None,
        clocks=None,
    ):
        if clock is not None:
            # One clock for every countdown, as the tests and packaging check use.
            # It cannot tell awake time from sleep.
            self._study_clock = self._break_clock = clock
            self.clock_name = "one injected clock"
        else:
            clocks = system_clocks() if clocks is None else clocks
            self._study_clock = AwakeClock(clocks)
            self._break_clock = clocks.elapsed
            self.clock_name = clocks.name
        # When the last study session reached 00:00, as a wall-clock datetime.
        # None when the clock cannot convert to wall time.
        self.completed_at = None
        self.on_study_completed = on_study_completed
        self.on_break_completed = on_break_completed
        self.study_minutes = parse_minutes(study_minutes)
        self.short_break_minutes = parse_minutes(short_break_minutes)
        self.long_break_minutes = parse_minutes(long_break_minutes)
        self.subject = ""
        self._completed_in_cycle = 0
        self._suggested_break = None
        self._break_kind = None
        self._phase = "ready"
        self.timer = None
        self._prepare_timer(self.study_minutes)

    @property
    def completed_in_cycle(self):
        """Finished study sessions in the current group of four."""
        self._refresh()
        return self._completed_in_cycle

    @property
    def suggested_break(self):
        """None, 'short', or 'long'. Reading this also checks the clock."""
        self._refresh()
        return self._suggested_break

    @property
    def phase(self):
        """ready, studying, break_suggested, or on_break."""
        self._refresh()
        return self._phase

    @property
    def mode_label(self):
        """Short description of what the countdown currently represents."""
        self._refresh()
        if self._phase == "break_suggested" and self._suggested_break == "long":
            return "Long break suggested"
        if self._phase == "break_suggested":
            return "Short break suggested"
        if self._phase == "on_break" and self._break_kind == "long":
            return "Long break"
        if self._phase == "on_break":
            return "Short break"
        return "Study"

    @property
    def countdown_kind(self):
        """study, short_break, or long_break: what the countdown is for."""
        self._refresh()
        if self._phase in ("break_suggested", "on_break"):
            return "long_break" if self._break_kind == "long" else "short_break"
        return "study"

    @property
    def timer_state(self):
        """ready, running, paused, or finished, from the current countdown."""
        self._refresh()
        return self.timer.state

    @property
    def status_message(self):
        """One plain sentence the window can show under the timer."""
        self._refresh()
        if self._phase == "ready" and self.subject == "":
            return "Enter a subject, then start a study session."
        if self._phase == "ready":
            return f"Ready to study {self.subject}."
        if self._phase == "studying" and self.timer.state == "paused":
            return f"Paused. {self.subject} will continue when you resume."
        if self._phase == "studying":
            return f"Studying {self.subject}."
        if self._phase == "break_suggested" and self._suggested_break == "long":
            return (
                "Four study sessions complete. "
                f"Start a {self.long_break_minutes} minute break, or skip it."
            )
        if self._phase == "break_suggested":
            return (
                "Study session complete. "
                f"Start a {self.short_break_minutes} minute break, or skip it."
            )
        if self._break_kind == "long":
            return "Long break."
        return "Short break."

    def display(self):
        """Remaining time of the current countdown, as MM:SS."""
        self._refresh()
        return self.timer.display()

    def set_subject(self, name):
        """Save the subject for the next study session.

        Extra spaces at the ends are removed. A blank name is rejected.
        """
        if not isinstance(name, str):
            raise ValueError("Enter a subject name.")
        cleaned = name.strip()
        if cleaned == "":
            raise ValueError("Enter a subject name.")

        self._refresh()
        if self._phase in ("studying", "on_break"):
            raise ValueError("Change the subject before the next session.")
        self.subject = cleaned

    def set_durations(self, study_minutes, short_break_minutes, long_break_minutes):
        """Replace the three durations, in minutes.

        All three values are checked before any of them is saved. A bad value
        leaves the previous durations unchanged.

        Durations stay fixed while a countdown is running or paused, so the
        session the student started keeps the length it had at the start.
        """
        study = parse_minutes(study_minutes)
        short_break = parse_minutes(short_break_minutes)
        long_break = parse_minutes(long_break_minutes)

        self._refresh()
        if self.timer.state in ("running", "paused") or self._phase == "on_break":
            raise ValueError("Change durations before the next countdown.")

        self.study_minutes = study
        self.short_break_minutes = short_break
        self.long_break_minutes = long_break

        if self._phase == "ready":
            self._prepare_timer(self.study_minutes)
        elif self._phase == "break_suggested" and self._suggested_break == "long":
            self._prepare_timer(self.long_break_minutes, for_break=True)
        elif self._phase == "break_suggested":
            self._prepare_timer(self.short_break_minutes, for_break=True)

    def start_study(self):
        """Start one study countdown. Returns False if that is not allowed."""
        self._refresh()
        if self._phase != "ready" or self.subject == "":
            return False
        if self.timer.state != "ready":
            return False

        started = self.timer.start()
        if started:
            self._phase = "studying"
        return started

    def start_break(self):
        """Start the break that was offered. Returns False otherwise."""
        self._refresh()
        if self._phase == "break_suggested" and self.timer.state == "ready":
            self._phase = "on_break"
            return self.timer.start()
        if self._phase == "on_break" and self.timer.state == "ready":
            return self.timer.start()
        return False

    def skip_break(self):
        """Leave the offered break and return to a ready study countdown.

        Skipping a short break keeps the cycle count. Skipping a long break
        starts a new cycle of four study sessions. An unfinished break can
        also be skipped.
        """
        self._refresh()
        if self._phase not in ("break_suggested", "on_break"):
            return False

        if self._break_kind == "long":
            self._completed_in_cycle = 0
        self._suggested_break = None
        self._phase = "ready"
        self._prepare_timer(self.study_minutes)
        return True

    def pause(self):
        """Pause the current study session or break."""
        self._refresh()
        if self._phase not in ("studying", "on_break"):
            return False
        return self.timer.pause()

    def resume(self):
        """Continue a paused study session or break."""
        self._refresh()
        if self._phase not in ("studying", "on_break"):
            return False
        return self.timer.resume()

    def reset(self):
        """Restore the current countdown to its full duration.

        Reset during study cancels that session. It is not counted.
        Reset during a break keeps the student on that break.
        """
        self._refresh()
        if self._phase == "studying":
            self._phase = "ready"
            self._prepare_timer(self.study_minutes)
            return
        self.timer.reset()

    def check_sleep(self):
        """Pause a running study session if the computer slept since the last check.

        Returns (seconds asleep, whether a study session was paused). The study
        countdown already left the sleep out; pausing lets the student decide
        when to carry on. A paused session stays paused, and breaks keep going.
        """
        take_sleep = getattr(self._study_clock, "take_sleep", None)
        asleep = take_sleep() if take_sleep is not None else 0.0
        if not asleep:
            return 0.0, False
        self._refresh()  # A session that ran out before the sleep still counts.
        paused = self._phase == "studying" and self.timer.pause()
        return asleep, paused

    def _prepare_timer(self, minutes, for_break=False):
        """Create the one countdown used by this cycle."""
        clock = self._break_clock if for_break else self._study_clock
        self.timer = StudyTimer(minutes * 60, clock=clock)

    def _refresh(self):
        """Notice a countdown that reached 00:00 since the last check."""
        if self.timer is None:
            return
        if self._phase == "studying" and self.timer.state == "finished":
            self._offer_break()
        elif self._phase == "on_break" and self.timer.state == "finished":
            self._finish_break()

    def _offer_break(self):
        """Count the finished study session and choose the next break."""
        study_minutes = self.timer.duration_seconds // 60
        wall_time_at = getattr(self._study_clock, "wall_time_at", None)
        self.completed_at = (wall_time_at(self.timer.finished_at)
                             if wall_time_at is not None else None)
        self._completed_in_cycle += 1
        if self._completed_in_cycle >= 4:
            self._suggested_break = "long"
            self._break_kind = "long"
            minutes = self.long_break_minutes
        else:
            self._suggested_break = "short"
            self._break_kind = "short"
            minutes = self.short_break_minutes
        self._phase = "break_suggested"
        self._prepare_timer(minutes, for_break=True)
        if self.on_study_completed is not None:
            self.on_study_completed(self.subject, study_minutes)

    def _finish_break(self):
        """Return to study after a break reaches 00:00."""
        if self._break_kind == "long":
            self._completed_in_cycle = 0
        self._suggested_break = None
        self._phase = "ready"
        self._prepare_timer(self.study_minutes)
        if self.on_break_completed is not None:
            self.on_break_completed()
