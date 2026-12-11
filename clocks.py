"""Clocks that tell the time the computer was awake from the time it slept.

FocusTime credits study time only while the computer is awake. Python's
time.monotonic() cannot decide that on its own, because whether it counts
sleep depends on the operating system. On Windows (Python 3.14 uses
QueryPerformanceCounter) it keeps counting while the computer sleeps, and on
Linux (CLOCK_MONOTONIC) it stops.

So each platform supplies two clocks:

- awake(): seconds that stop while the computer sleeps or hibernates.
- elapsed(): seconds that keep counting while it sleeps.

Their difference grows only while the computer sleeps, which is how FocusTime
notices a sleep. A platform without both clocks falls back to
time.monotonic() for both, and FocusTime then relies on noticing a long gap
in which it could not run.
"""

from datetime import datetime, timedelta
import sys
import time

from diagnostics import describe, get_logger

logger = get_logger("clocks")

# A difference this large between the two clocks means the computer slept.
SLEEP_AFTER_SECONDS = 1.0
# FocusTime reads its clocks about ten times a second. A longer gap in awake
# time means FocusTime could not run, for example during a standby that the
# awake clock still counts, so that gap is treated like sleep.
FROZEN_AFTER_SECONDS = 60.0
# Enough history to date a session that ran across several sleeps.
KEPT_STRETCHES = 16


class Clocks:
    """The awake, elapsed and wall clocks for one platform."""

    def __init__(self, awake, elapsed, name, detects_sleep=True, wall=datetime.now):
        self.awake = awake
        self.elapsed = elapsed
        self.wall = wall
        self.name = name
        self.detects_sleep = detects_sleep


def same_clock(clock, name="time.monotonic only"):
    """Use one clock for both readings, where no sleep-aware pair exists."""
    return Clocks(clock, clock, name, detects_sleep=False)


def linux_clocks():
    """CLOCK_MONOTONIC stops during suspend. CLOCK_BOOTTIME keeps counting."""
    return Clocks(lambda: time.clock_gettime(time.CLOCK_MONOTONIC),
                  lambda: time.clock_gettime(time.CLOCK_BOOTTIME),
                  "Linux CLOCK_MONOTONIC and CLOCK_BOOTTIME")


def windows_clocks(kernel32=None):
    """QueryUnbiasedInterruptTime stops during sleep and hibernation. GetTickCount64 does not.

    Both functions are in kernel32.dll on every supported version of Windows.
    """
    import ctypes  # Only Windows needs it, and only this function uses it.

    if kernel32 is None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    unbiased = kernel32.QueryUnbiasedInterruptTime
    unbiased.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]
    unbiased.restype = ctypes.c_int
    ticks = kernel32.GetTickCount64
    ticks.argtypes = []
    ticks.restype = ctypes.c_ulonglong

    def awake():
        value = ctypes.c_ulonglong()
        if not unbiased(ctypes.pointer(value)):
            raise OSError("QueryUnbiasedInterruptTime failed")
        return value.value / 10_000_000  # The count is in 100-nanosecond units.

    def elapsed():
        return ticks() / 1000  # Milliseconds since Windows started.

    return Clocks(awake, elapsed, "Windows QueryUnbiasedInterruptTime and GetTickCount64")


def system_clocks(platform=None, windows_loader=windows_clocks):
    """Choose the clocks for this computer, falling back to time.monotonic()."""
    platform = sys.platform if platform is None else platform
    try:
        if platform == "win32":
            return windows_loader()
        if platform.startswith("linux") and hasattr(time, "CLOCK_BOOTTIME"):
            return linux_clocks()
    except (OSError, AttributeError) as error:
        logger.warning("Sleep-aware clocks are unavailable, so FocusTime will only notice "
                       "long gaps in which it could not run: %s", describe(error))
    return same_clock(time.monotonic)


class AwakeClock:
    """Study time that stops while the computer sleeps.

    Call it like time.monotonic(): it returns seconds. Unlike monotonic, it
    leaves out time the computer spent asleep, and any long gap in which
    FocusTime could not run. take_sleep() then reports how long that was, so
    the app can pause the study session and tell the student.

    Leaving the time out here, in the clock, means a study countdown cannot
    reach 00:00 during a sleep, whichever part of the app reads it first.
    """

    def __init__(self, clocks):
        self.clocks = clocks
        self._seconds = 0.0
        self._asleep = 0.0
        self._last = self._read()
        # Each (seconds, wall time) pair starts a stretch with no sleep in it,
        # so a reading inside a stretch converts to wall time by simple adding.
        self._stretches = [(0.0, self._last[2])]

    def __call__(self):
        self._update()
        return self._seconds

    def take_sleep(self):
        """Seconds asleep since the last call. Returns 0.0 if there was no sleep."""
        self._update()
        asleep, self._asleep = self._asleep, 0.0
        return asleep

    def wall_time_at(self, seconds):
        """The wall-clock time at which this clock showed `seconds`."""
        start, wall = self._stretches[0]
        for stretch_start, stretch_wall in self._stretches:
            if stretch_start < seconds:
                start, wall = stretch_start, stretch_wall
        return wall + timedelta(seconds=seconds - start)

    def _read(self):
        return self.clocks.awake(), self.clocks.elapsed(), self.clocks.wall()

    def _update(self):
        awake, elapsed, wall = self._read()
        last_awake, last_elapsed, _ = self._last
        self._last = (awake, elapsed, wall)
        step = max(0.0, awake - last_awake)
        slept = max(0.0, (elapsed - last_elapsed) - step)
        if step > FROZEN_AFTER_SECONDS:
            # FocusTime could not run, so the student may not have been studying.
            slept += step
            step = 0.0
        elif slept < SLEEP_AFTER_SECONDS:
            slept = 0.0
        self._seconds += step
        if slept:
            self._asleep += slept
            # The awake time counted in this step came before the sleep, so the
            # stretch after waking starts at this reading.
            self._stretches.append((self._seconds, wall))
            del self._stretches[:-KEPT_STRETCHES]
