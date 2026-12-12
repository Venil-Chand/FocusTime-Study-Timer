"""Check that study time leaves out the time the computer was asleep."""

from datetime import datetime, timedelta
import sys
import time
import unittest

import clocks
from clocks import AwakeClock, FROZEN_AFTER_SECONDS, same_clock, system_clocks, windows_clocks
from pomodoro import PomodoroCycle
from tests.test_pomodoro import FakeClock


class FakeClocks:
    """Awake time, elapsed time and the wall clock, moved by hand.

    advance() is time the computer is awake. sleep() moves only the elapsed
    time and the wall clock, as a real sleep or hibernation does.
    """

    name = "fake clocks"
    detects_sleep = True

    def __init__(self, start=datetime(2026, 12, 11, 9, 0)):
        self.awake_seconds = 500.0
        self.elapsed_seconds = 900.0
        self.now = start

    def awake(self):
        return self.awake_seconds

    def elapsed(self):
        return self.elapsed_seconds

    def wall(self):
        return self.now

    def advance(self, seconds):
        self.awake_seconds += seconds
        self.elapsed_seconds += seconds
        self.now += timedelta(seconds=seconds)

    def sleep(self, seconds):
        self.elapsed_seconds += seconds
        self.now += timedelta(seconds=seconds)


def stay_awake(cycle, fake, seconds, step=10):
    """Keep the computer awake, checking the cycle as the app's refresh does."""
    while seconds > 0:
        fake.advance(min(step, seconds))
        seconds -= step
        cycle.check_sleep()
        cycle.phase


class TestAwakeClock(unittest.TestCase):
    def setUp(self):
        self.fake = FakeClocks()
        self.clock = AwakeClock(self.fake)

    def test_counts_awake_time_and_ignores_tiny_clock_differences(self):
        self.fake.advance(5)
        self.assertEqual(self.clock(), 5)
        self.fake.elapsed_seconds += 0.4  # Reading two clocks is never exactly simultaneous.
        self.fake.advance(1)
        self.assertEqual(self.clock(), 6)
        self.assertEqual(self.clock.take_sleep(), 0)

    def test_leaves_out_sleep_and_reports_it_once(self):
        self.fake.advance(10)
        self.clock()
        self.fake.sleep(3600)
        self.fake.advance(5)
        self.assertEqual(self.clock(), 15)
        self.assertEqual(self.clock.take_sleep(), 3600)
        self.assertEqual(self.clock.take_sleep(), 0)

    def test_several_sleeps_add_up_until_reported(self):
        for hours in (1, 2):
            self.fake.advance(10)
            self.clock()
            self.fake.sleep(hours * 3600)
            self.clock()
        self.assertEqual(self.clock(), 20)
        self.assertEqual(self.clock.take_sleep(), 3 * 3600)

    def test_a_long_gap_without_readings_is_not_counted(self):
        # A standby the awake clock still counts looks like a long gap in which
        # FocusTime, which reads its clocks ten times a second, could not run.
        self.fake.advance(FROZEN_AFTER_SECONDS - 1)
        self.assertEqual(self.clock(), FROZEN_AFTER_SECONDS - 1)
        self.fake.advance(2 * 3600)
        self.assertEqual(self.clock(), FROZEN_AFTER_SECONDS - 1)
        self.assertEqual(self.clock.take_sleep(), 2 * 3600)

    def test_wall_time_puts_counted_time_before_a_sleep(self):
        fake = FakeClocks(start=datetime(2026, 12, 11, 23, 0))
        clock = AwakeClock(fake)
        for _ in range(60):
            fake.advance(10)
            clock()
        fake.sleep(8 * 3600)  # From 23:10 until 07:10 the next morning.
        clock()  # The first reading after waking, as the app's refresh makes.
        fake.advance(60)
        clock()
        self.assertEqual(clock.wall_time_at(300), datetime(2026, 12, 11, 23, 5))
        self.assertEqual(clock.wall_time_at(600), datetime(2026, 12, 11, 23, 10))
        self.assertEqual(clock.wall_time_at(650), datetime(2026, 12, 12, 7, 10, 50))


class TestSleepAwareCycle(unittest.TestCase):
    def make_cycle(self, start=datetime(2026, 12, 11, 9, 0), **minutes):
        self.fake = FakeClocks(start)
        self.completed = []
        cycle = PomodoroCycle(clocks=self.fake, study_minutes=minutes.get("study", 1),
                              short_break_minutes=minutes.get("short", 1),
                              long_break_minutes=minutes.get("long", 2),
                              on_study_completed=lambda subject, length: self.completed.append(
                                  (subject, length, cycle.completed_at)))
        cycle.set_subject("Maths")
        return cycle

    def test_a_normal_session_counts_awake_time_and_records_when_it_ended(self):
        cycle = self.make_cycle()
        cycle.start_study()
        stay_awake(cycle, self.fake, 60)
        self.assertEqual(cycle.phase, "break_suggested")
        self.assertEqual(self.completed, [("Maths", 1, datetime(2026, 12, 11, 9, 1))])

    def test_sleep_pauses_study_keeps_progress_and_waits_for_resume(self):
        cycle = self.make_cycle()
        cycle.start_study()
        stay_awake(cycle, self.fake, 20)
        self.fake.sleep(3 * 3600)
        self.assertEqual(cycle.check_sleep(), (3 * 3600, True))
        self.assertEqual((cycle.phase, cycle.timer_state, cycle.display()),
                         ("studying", "paused", "00:40"))
        stay_awake(cycle, self.fake, 600)
        self.assertEqual((cycle.timer_state, cycle.display()), ("paused", "00:40"))
        self.assertEqual(self.completed, [])
        self.assertTrue(cycle.resume())
        stay_awake(cycle, self.fake, 40)
        self.assertEqual(self.completed, [("Maths", 1, datetime(2026, 12, 11, 12, 11))])

    def test_sleeping_through_the_end_never_completes_a_session(self):
        cycle = self.make_cycle(study=25)
        cycle.start_study()
        stay_awake(cycle, self.fake, 10)
        self.fake.sleep(10 * 3600)
        cycle.check_sleep()
        self.assertEqual(cycle.phase, "studying")
        self.assertEqual(cycle.display(), "24:50")
        self.assertEqual(self.completed, [])

    def test_several_sleep_and_wake_cycles_count_only_awake_time(self):
        cycle = self.make_cycle()
        cycle.start_study()
        for hours in (1, 2):
            stay_awake(cycle, self.fake, 15)
            self.fake.sleep(hours * 3600)
            self.assertEqual(cycle.check_sleep(), (hours * 3600, True))
            cycle.resume()
        stay_awake(cycle, self.fake, 30)
        self.assertEqual(self.completed, [("Maths", 1, datetime(2026, 12, 11, 12, 1))])

    def test_a_session_resumed_after_midnight_is_dated_the_next_day(self):
        cycle = self.make_cycle(start=datetime(2026, 12, 11, 23, 58))
        cycle.start_study()
        stay_awake(cycle, self.fake, 30)
        self.fake.sleep(7 * 3600)  # 23:58:30 until 06:58:30.
        cycle.check_sleep()
        cycle.resume()
        stay_awake(cycle, self.fake, 30)
        self.assertEqual(self.completed[0][2], datetime(2026, 12, 12, 6, 59))

    def test_a_session_that_ended_just_before_a_sleep_over_midnight_keeps_its_date(self):
        cycle = self.make_cycle(start=datetime(2026, 12, 11, 23, 58, 30))
        cycle.start_study()
        stay_awake(cycle, self.fake, 55)
        self.fake.advance(5.5)  # The countdown ends at 23:59:30, before the next check.
        self.fake.sleep(8 * 3600)
        self.assertEqual(cycle.check_sleep(), (8 * 3600, False))
        self.assertEqual(cycle.phase, "break_suggested")
        self.assertEqual(self.completed, [("Maths", 1, datetime(2026, 12, 11, 23, 59, 30))])

    def test_a_paused_session_stays_paused_with_the_same_time(self):
        cycle = self.make_cycle()
        cycle.start_study()
        stay_awake(cycle, self.fake, 20)
        cycle.pause()
        self.fake.sleep(3600)
        self.assertEqual(cycle.check_sleep(), (3600, False))
        self.assertEqual((cycle.timer_state, cycle.display()), ("paused", "00:40"))

    def test_a_session_completed_before_sleep_is_counted_once(self):
        cycle = self.make_cycle()
        cycle.start_study()
        stay_awake(cycle, self.fake, 60)
        self.fake.sleep(3600)
        self.assertEqual(cycle.check_sleep(), (3600, False))
        stay_awake(cycle, self.fake, 30)
        self.assertEqual(len(self.completed), 1)
        self.assertEqual(cycle.phase, "break_suggested")

    def test_a_break_keeps_counting_through_sleep(self):
        cycle = self.make_cycle()
        cycle.start_study()
        stay_awake(cycle, self.fake, 60)
        cycle.start_break()
        stay_awake(cycle, self.fake, 20)
        self.fake.sleep(3600)
        self.assertEqual(cycle.check_sleep(), (3600, False))
        self.assertEqual(cycle.phase, "ready")

    def test_one_injected_clock_keeps_the_old_behaviour(self):
        clock = FakeClock()
        cycle = PomodoroCycle(clock=clock, study_minutes=1)
        cycle.set_subject("Maths")
        cycle.start_study()
        clock.advance(3600)
        self.assertEqual(cycle.check_sleep(), (0.0, False))
        self.assertEqual(cycle.phase, "break_suggested")
        self.assertIsNone(cycle.completed_at)


class TestSystemClocks(unittest.TestCase):
    def test_an_unknown_platform_falls_back_to_the_monotonic_clock(self):
        fallback = system_clocks(platform="sunos5")
        self.assertFalse(fallback.detects_sleep)
        self.assertIs(fallback.awake, time.monotonic)
        self.assertIs(fallback.elapsed, time.monotonic)

    def test_the_fallback_still_does_not_count_a_long_frozen_gap(self):
        fake = FakeClock()
        cycle = PomodoroCycle(clocks=same_clock(fake), study_minutes=25)
        cycle.set_subject("Maths")
        cycle.start_study()
        fake.advance(10)
        cycle.check_sleep()
        fake.advance(3 * 3600)  # A sleep that this platform's clock counted.
        self.assertEqual(cycle.check_sleep(), (3 * 3600, True))
        self.assertEqual(cycle.display(), "24:50")

    def test_windows_clocks_that_cannot_load_fall_back_and_are_logged(self):
        def missing():
            raise OSError("kernel32 unavailable")
        with self.assertLogs("focustime.clocks", "WARNING") as captured:
            fallback = system_clocks(platform="win32", windows_loader=missing)
        self.assertFalse(fallback.detects_sleep)
        self.assertIn("kernel32 unavailable", captured.output[0])

    def test_windows_clocks_convert_interrupt_time_and_ticks_to_seconds(self):
        def unbiased(pointer):
            pointer.contents.value = 123_456_789  # 100-nanosecond units.
            return 1

        def ticks():
            return 98_765  # Milliseconds.

        kernel32 = type("Kernel32", (), {"QueryUnbiasedInterruptTime": staticmethod(unbiased),
                                         "GetTickCount64": staticmethod(ticks)})()
        windows = windows_clocks(kernel32)
        self.assertAlmostEqual(windows.awake(), 12.3456789)
        self.assertEqual(windows.elapsed(), 98.765)
        self.assertTrue(windows.detects_sleep)

    @unittest.skipUnless(sys.platform == "win32", "Windows clocks")
    def test_windows_clocks_on_this_computer(self):
        windows = system_clocks()
        self.assertTrue(windows.detects_sleep)
        awake, elapsed = windows.awake(), windows.elapsed()
        self.assertGreater(awake, 0)
        self.assertGreaterEqual(elapsed + 0.1, awake)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux clocks")
    def test_linux_clocks_on_this_computer(self):
        linux = system_clocks()
        self.assertTrue(linux.detects_sleep)
        self.assertIn("CLOCK_BOOTTIME", linux.name)
        self.assertGreaterEqual(linux.elapsed() + 0.1, linux.awake())


if __name__ == "__main__":
    unittest.main()
