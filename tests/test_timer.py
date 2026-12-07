"""Tests for the FocusTime countdown.

These tests use a fake clock. The clock does not wait in real time.
Each test moves the clock forward by a chosen number of seconds, then
checks how much time the timer reports.
"""

import unittest

from timer import StudyTimer, format_mmss


class FakeClock:
    """A stand-in for time.monotonic() that tests can move by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestFormatMmss(unittest.TestCase):
    def test_zero_is_00_00(self):
        self.assertEqual(format_mmss(0), "00:00")

    def test_ninety_seconds_is_01_30(self):
        self.assertEqual(format_mmss(90), "01:30")

    def test_twenty_five_minutes(self):
        self.assertEqual(format_mmss(25 * 60), "25:00")

    def test_negative_numbers_display_as_zero(self):
        self.assertEqual(format_mmss(-5), "00:00")


class TestStudyTimer(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.timer = StudyTimer(duration_seconds=10, clock=self.clock)

    def test_new_timer_shows_the_full_duration(self):
        self.assertEqual(self.timer.seconds_left(), 10)
        self.assertEqual(self.timer.display(), "00:10")
        self.assertEqual(self.timer.state, "ready")

    def test_countdown_follows_elapsed_time(self):
        self.assertTrue(self.timer.start())
        self.clock.advance(3)
        self.assertEqual(self.timer.seconds_left(), 7)
        self.assertEqual(self.timer.display(), "00:07")
        self.assertEqual(self.timer.state, "running")

    def test_late_check_is_still_accurate(self):
        # No update at 1s, 2s, 3s... The next check must still be right.
        self.timer.start()
        self.clock.advance(8)
        self.assertEqual(self.timer.seconds_left(), 2)

    def test_part_of_a_second_does_not_drop_the_displayed_second_early(self):
        self.timer.start()
        self.clock.advance(0.4)
        self.assertEqual(self.timer.seconds_left(), 10)
        self.assertEqual(self.timer.display(), "00:10")

    def test_pause_stops_the_countdown(self):
        self.timer.start()
        self.clock.advance(4)
        self.assertTrue(self.timer.pause())
        self.clock.advance(30)
        self.assertEqual(self.timer.seconds_left(), 6)
        self.assertEqual(self.timer.state, "paused")

    def test_pause_at_the_deadline_never_leaves_zero_seconds_paused(self):
        # Consecutive clock reads straddle the deadline.
        readings = iter([0.0, 9.999, 10.001])
        timer = StudyTimer(10, clock=lambda: next(readings))
        timer.start()
        if timer.pause():
            self.assertGreater(timer.seconds_left(), 0)
        else:
            self.assertEqual(timer.state, "finished")

        self.timer.start()
        self.clock.advance(10)
        self.assertFalse(self.timer.pause())
        self.assertEqual(self.timer.state, "finished")

    def test_resume_continues_from_the_paused_time(self):
        self.timer.start()
        self.clock.advance(4)
        self.timer.pause()
        self.clock.advance(30)
        self.assertTrue(self.timer.resume())
        self.clock.advance(2)
        self.assertEqual(self.timer.seconds_left(), 4)
        self.assertEqual(self.timer.state, "running")

    def test_reset_returns_to_the_selected_duration(self):
        self.timer.start()
        self.clock.advance(4)
        self.timer.reset()
        self.clock.advance(20)
        self.assertEqual(self.timer.seconds_left(), 10)
        self.assertEqual(self.timer.display(), "00:10")
        self.assertEqual(self.timer.state, "ready")

    def test_timer_finishes_at_zero_and_stops(self):
        self.timer.start()
        self.clock.advance(10)
        self.assertEqual(self.timer.seconds_left(), 0)
        self.assertEqual(self.timer.display(), "00:00")
        self.assertEqual(self.timer.state, "finished")

    def test_extra_time_after_zero_does_not_go_negative(self):
        self.timer.start()
        self.clock.advance(15)
        self.assertEqual(self.timer.seconds_left(), 0)
        self.assertEqual(self.timer.state, "finished")

    def test_start_while_running_does_not_create_a_second_countdown(self):
        self.timer.start()
        self.clock.advance(3)
        self.assertFalse(self.timer.start())
        self.clock.advance(1)
        # A second start() must not restart the 10 second countdown.
        self.assertEqual(self.timer.seconds_left(), 6)

    def test_start_does_not_work_while_paused(self):
        self.timer.start()
        self.clock.advance(3)
        self.timer.pause()
        self.assertFalse(self.timer.start())
        self.assertEqual(self.timer.state, "paused")
        self.assertEqual(self.timer.seconds_left(), 7)

    def test_resume_does_nothing_before_the_timer_has_been_started(self):
        self.assertFalse(self.timer.resume())
        self.assertEqual(self.timer.state, "ready")

    def test_pause_does_nothing_when_the_timer_is_not_running(self):
        self.assertFalse(self.timer.pause())
        self.assertEqual(self.timer.seconds_left(), 10)

    def test_finished_timer_does_not_resume(self):
        self.timer.start()
        self.clock.advance(10)
        self.assertEqual(self.timer.state, "finished")
        self.assertFalse(self.timer.resume())
        self.clock.advance(5)
        self.assertEqual(self.timer.seconds_left(), 0)
        self.assertEqual(self.timer.state, "finished")

    def test_reset_after_finish_allows_a_new_start(self):
        self.timer.start()
        self.clock.advance(10)
        self.timer.reset()
        self.assertTrue(self.timer.start())
        self.clock.advance(1)
        self.assertEqual(self.timer.seconds_left(), 9)

    def test_duration_must_be_a_positive_whole_number(self):
        for bad_value in (0, -5, 2.5, "10", True, None):
            with self.assertRaises(ValueError):
                StudyTimer(bad_value, clock=self.clock)


if __name__ == "__main__":
    unittest.main()
