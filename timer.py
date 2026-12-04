"""Countdown used by FocusTime.

This module does not draw any windows. It only answers questions such as
"how many seconds are left?" and "what happens if the student presses pause?"

The countdown is based on the real clock, not on counting interface updates.
That means a late screen refresh cannot make the timer drift.
"""

import math
import time


def format_mmss(total_seconds):
    """Return a duration as a MM:SS string, for example 90 -> '01:30'.

    Minutes may be greater than 59. A 90 minute session is shown as 90:00.
    Negative values are shown as 00:00 so the display never goes backwards.
    """
    if total_seconds < 0:
        total_seconds = 0

    whole_seconds = int(total_seconds)
    minutes = whole_seconds // 60
    seconds = whole_seconds % 60
    return f"{minutes:02d}:{seconds:02d}"


def _require_positive_whole_seconds(duration_seconds):
    """Reject durations the countdown cannot use.

    True and False are rejected on purpose. In Python, bool is a kind of int,
    so True would otherwise sneak through a plain "is this an int?" check.
    """
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int):
        raise ValueError("Duration must be a positive whole number of seconds.")
    if duration_seconds <= 0:
        raise ValueError("Duration must be greater than zero.")


class StudyTimer:
    """One countdown with start, pause, resume, and reset.

    Only one countdown runs at a time because there is only one StudyTimer
    object, and start() refuses to begin again while that object is running.

    States:
    - ready: waiting for Start. The full duration is on the clock.
    - running: time is passing.
    - paused: time is frozen until Resume.
    - finished: the clock reached 00:00. Reset is required before another run.
    """

    def __init__(self, duration_seconds, clock=None):
        _require_positive_whole_seconds(duration_seconds)
        self.duration_seconds = duration_seconds
        # Tests pass a fake clock. The real app uses time.monotonic, which
        # moves only forward and is not affected by changing the system clock.
        self._clock = time.monotonic if clock is None else clock
        self._seconds_left_when_paused = float(duration_seconds)
        self._segment_started_at = None
        self._state = "ready"

    @property
    def state(self):
        """Current state: ready, running, paused, or finished.

        This checks the clock first. If the deadline has passed, the state
        changes from running to finished even when no button was pressed.
        """
        self._finish_if_time_is_up()
        return self._state

    def seconds_left(self):
        """Whole seconds still remaining, suitable for an MM:SS display.

        A fraction of a second does not reduce the number early. 9.2 seconds
        left is shown as 10, and 0.0 seconds left is shown as 0.

        The interface can ask for the time once a second, or much later, and
        the answer is still based on the clock. Asking for the time also
        marks the timer finished once the deadline has passed.
        """
        self._finish_if_time_is_up()
        exact_seconds = self._exact_seconds_left()
        if exact_seconds <= 0:
            return 0
        return math.ceil(exact_seconds)

    def display(self):
        """Remaining time as MM:SS."""
        return format_mmss(self.seconds_left())

    def start(self):
        """Start the countdown from the ready state.

        Returns True when a countdown begins.
        Returns False when a countdown is already running, paused, or finished.
        That False result is how the app avoids two countdowns at once.
        """
        if self.state != "ready":
            return False

        self._segment_started_at = self._clock()
        self._state = "running"
        return True

    def pause(self):
        """Freeze the remaining time. Returns False if nothing is running."""
        if self.state != "running":
            return False

        self._seconds_left_when_paused = self._exact_seconds_left()
        self._segment_started_at = None
        self._state = "paused"
        return True

    def resume(self):
        """Continue a paused countdown. Returns False in every other state."""
        if self.state != "paused":
            return False

        self._segment_started_at = self._clock()
        self._state = "running"
        return True

    def reset(self):
        """Stop the countdown and restore the selected duration."""
        self._seconds_left_when_paused = float(self.duration_seconds)
        self._segment_started_at = None
        self._state = "ready"

    def _finish_if_time_is_up(self):
        """Switch a running timer to finished when the deadline has passed."""
        if self._state != "running":
            return

        if self._exact_seconds_left() <= 0:
            self._seconds_left_when_paused = 0.0
            self._segment_started_at = None
            self._state = "finished"

    def _exact_seconds_left(self):
        """Return the precise remaining time, including fractions of a second.

        This method does not change the state. state() decides when to finish.
        """
        if self._state != "running":
            return self._seconds_left_when_paused

        elapsed = self._clock() - self._segment_started_at
        return self._seconds_left_when_paused - elapsed
