"""Tests for FocusTime study and break cycles.

The countdown itself is already tested in test_timer.py.
These tests check the Pomodoro rules around that countdown:
which session comes next, which durations are accepted, and
which subject is being studied.
"""

import unittest

from pomodoro import PomodoroCycle, parse_minutes


class FakeClock:
    """A stand-in for time.monotonic() that tests can move by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestParseMinutes(unittest.TestCase):
    def test_duration_errors_do_not_echo_input_or_python_limits(self):
        with self.assertRaisesRegex(ValueError, "positive whole number"):
            parse_minutes("\u00b2")
        self.assertEqual(parse_minutes("\uff12\uff15"), 25)

    def test_accepts_positive_whole_numbers_and_numeric_text(self):
        self.assertEqual(parse_minutes(25), 25)
        self.assertEqual(parse_minutes("5"), 5)
        self.assertEqual(parse_minutes(" 15 "), 15)

    def test_rejects_zero_negative_and_non_numeric_values(self):
        for bad_value in (0, -1, "0", "-5", "5.5", "abc", "", "  ", None, True, False, 2.5):
            with self.assertRaises(ValueError):
                parse_minutes(bad_value)


class TestPomodoroCycle(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.cycle = PomodoroCycle(
            clock=self.clock,
            study_minutes=1,
            short_break_minutes=2,
            long_break_minutes=3,
        )

    def test_defaults_are_the_standard_pomodoro_lengths(self):
        cycle = PomodoroCycle(clock=self.clock)
        self.assertEqual(cycle.study_minutes, 25)
        self.assertEqual(cycle.short_break_minutes, 5)
        self.assertEqual(cycle.long_break_minutes, 15)
        self.assertEqual(cycle.display(), "25:00")
        self.assertEqual(cycle.phase, "ready")
        self.assertEqual(cycle.completed_in_cycle, 0)
        self.assertEqual(cycle.mode_label, "Study")

    def test_study_does_not_start_without_a_subject(self):
        self.assertFalse(self.cycle.start_study())
        self.assertEqual(self.cycle.phase, "ready")
        self.assertEqual(self.cycle.timer_state, "ready")
        self.assertEqual(
            self.cycle.status_message,
            "Enter a subject, then start a study session.",
        )

    def test_subject_is_stored_without_extra_spaces(self):
        self.cycle.set_subject("  Python Programming  ")
        self.assertEqual(self.cycle.subject, "Python Programming")

    def test_blank_subject_is_rejected(self):
        for bad_name in ("", "   ", None, 25):
            with self.assertRaises(ValueError):
                self.cycle.set_subject(bad_name)

    def test_start_study_uses_the_subject_and_study_duration(self):
        self.cycle.set_subject("Mathematics")
        self.assertTrue(self.cycle.start_study())
        self.assertEqual(self.cycle.phase, "studying")
        self.assertEqual(self.cycle.mode_label, "Study")
        self.assertEqual(self.cycle.subject, "Mathematics")
        self.assertEqual(self.cycle.display(), "01:00")
        self.assertEqual(self.cycle.timer_state, "running")

    def test_second_start_does_not_create_another_countdown(self):
        self.cycle.set_subject("Operating Systems")
        self.assertTrue(self.cycle.start_study())
        self.clock.advance(10)
        self.assertFalse(self.cycle.start_study())
        self.clock.advance(10)
        self.assertEqual(self.cycle.display(), "00:40")

    def test_pause_and_resume_during_study(self):
        self.cycle.set_subject("Database Fundamentals")
        self.cycle.start_study()
        self.clock.advance(15)
        self.assertTrue(self.cycle.pause())
        self.clock.advance(100)
        self.assertEqual(self.cycle.display(), "00:45")
        self.assertTrue(self.cycle.resume())
        self.clock.advance(15)
        self.assertEqual(self.cycle.display(), "00:30")
        self.assertEqual(self.cycle.phase, "studying")

    def test_reset_cancels_a_study_session_without_counting_it(self):
        self.cycle.set_subject("Mathematics")
        self.cycle.start_study()
        self.clock.advance(20)
        self.cycle.reset()
        self.clock.advance(120)
        self.assertEqual(self.cycle.phase, "ready")
        self.assertEqual(self.cycle.completed_in_cycle, 0)
        self.assertIsNone(self.cycle.suggested_break)
        self.assertEqual(self.cycle.display(), "01:00")

    def test_finished_study_suggests_a_short_break(self):
        self.cycle.set_subject("Python Programming")
        self.cycle.start_study()
        self.clock.advance(60)
        self.assertEqual(self.cycle.phase, "break_suggested")
        self.assertEqual(self.cycle.suggested_break, "short")
        self.assertEqual(self.cycle.completed_in_cycle, 1)
        self.assertEqual(self.cycle.mode_label, "Short break suggested")
        self.assertEqual(self.cycle.display(), "02:00")
        self.assertEqual(self.cycle.timer_state, "ready")
        self.assertEqual(
            self.cycle.status_message,
            "Study session complete. Start a 2 minute break, or skip it.",
        )

    def test_student_can_start_the_suggested_break(self):
        self._finish_one_study()
        self.assertTrue(self.cycle.start_break())
        self.assertEqual(self.cycle.phase, "on_break")
        self.assertEqual(self.cycle.mode_label, "Short break")
        self.assertEqual(self.cycle.display(), "02:00")
        self.assertFalse(self.cycle.start_study())
        self.assertFalse(self.cycle.start_break())

    def test_student_can_skip_the_suggested_break(self):
        self._finish_one_study()
        self.assertTrue(self.cycle.skip_break())
        self.assertEqual(self.cycle.phase, "ready")
        self.assertIsNone(self.cycle.suggested_break)
        self.assertEqual(self.cycle.completed_in_cycle, 1)
        self.assertEqual(self.cycle.display(), "01:00")
        self.assertEqual(self.cycle.mode_label, "Study")

    def test_a_break_does_not_count_as_another_study_session(self):
        self._finish_one_study()
        self.cycle.start_break()
        self.clock.advance(2 * 60)
        self.assertEqual(self.cycle.phase, "ready")
        self.assertEqual(self.cycle.completed_in_cycle, 1)
        self.assertEqual(self.cycle.display(), "01:00")

    def test_fourth_completed_study_offers_a_long_break(self):
        self.cycle.set_subject("Artificial Intelligence")
        for completed in (1, 2, 3):
            self.assertTrue(self.cycle.start_study())
            self.clock.advance(60)
            self.assertEqual(self.cycle.suggested_break, "short")
            self.assertEqual(self.cycle.completed_in_cycle, completed)
            self.assertTrue(self.cycle.skip_break())

        self.assertTrue(self.cycle.start_study())
        self.clock.advance(60)
        self.assertEqual(self.cycle.suggested_break, "long")
        self.assertEqual(self.cycle.completed_in_cycle, 4)
        self.assertEqual(self.cycle.mode_label, "Long break suggested")
        self.assertEqual(self.cycle.display(), "03:00")
        self.assertEqual(
            self.cycle.status_message,
            "Four study sessions complete. Start a 3 minute break, or skip it.",
        )

    def test_finishing_a_long_break_starts_a_new_cycle(self):
        self._reach_long_break()
        self.assertTrue(self.cycle.start_break())
        self.assertEqual(self.cycle.mode_label, "Long break")
        self.clock.advance(3 * 60)
        self.assertEqual(self.cycle.phase, "ready")
        self.assertEqual(self.cycle.completed_in_cycle, 0)
        self.assertEqual(self.cycle.display(), "01:00")

    def test_skipping_a_long_break_also_starts_a_new_cycle(self):
        self._reach_long_break()
        self.assertTrue(self.cycle.skip_break())
        self.assertEqual(self.cycle.completed_in_cycle, 0)
        self.assertEqual(self.cycle.phase, "ready")

    def test_study_cannot_start_while_a_break_is_waiting(self):
        self._finish_one_study()
        self.assertFalse(self.cycle.start_study())
        self.assertEqual(self.cycle.phase, "break_suggested")

    def test_skip_and_break_do_nothing_when_no_break_is_suggested(self):
        self.cycle.set_subject("Mathematics")
        self.assertFalse(self.cycle.skip_break())
        self.assertFalse(self.cycle.start_break())
        self.assertTrue(self.cycle.start_study())
        self.assertFalse(self.cycle.skip_break())
        self.assertFalse(self.cycle.start_break())

    def test_custom_durations_are_used_for_the_next_session(self):
        self.cycle.set_durations("10", 4, "6")
        self.assertEqual(self.cycle.study_minutes, 10)
        self.assertEqual(self.cycle.short_break_minutes, 4)
        self.assertEqual(self.cycle.long_break_minutes, 6)
        self.assertEqual(self.cycle.display(), "10:00")
        self.cycle.set_subject("Python Programming")
        self.cycle.start_study()
        self.clock.advance(10 * 60)
        self.assertEqual(self.cycle.display(), "04:00")

    def test_invalid_custom_durations_do_not_replace_the_old_ones(self):
        with self.assertRaises(ValueError):
            self.cycle.set_durations(0, 5, 15)
        with self.assertRaises(ValueError):
            self.cycle.set_durations(25, "nope", 15)
        self.assertEqual(self.cycle.study_minutes, 1)
        self.assertEqual(self.cycle.short_break_minutes, 2)
        self.assertEqual(self.cycle.long_break_minutes, 3)

    def test_durations_cannot_change_while_a_countdown_is_active(self):
        self.cycle.set_subject("Mathematics")
        self.cycle.start_study()
        with self.assertRaises(ValueError):
            self.cycle.set_durations(30, 5, 15)
        self.cycle.pause()
        with self.assertRaises(ValueError):
            self.cycle.set_durations(30, 5, 15)
        self.assertEqual(self.cycle.study_minutes, 1)
        self.assertEqual(self.cycle.display(), "01:00")

    def test_countdown_kind_names_study_and_each_break(self):
        self.assertEqual(self.cycle.countdown_kind, "study")
        self._finish_one_study()
        self.assertEqual(self.cycle.countdown_kind, "short_break")
        self.cycle.start_break()
        self.assertEqual(self.cycle.countdown_kind, "short_break")
        self.cycle.skip_break()
        self.assertEqual(self.cycle.countdown_kind, "study")
        self.cycle.set_subject("Artificial Intelligence")
        for _ in range(3):
            self.cycle.start_study()
            self.clock.advance(60)
            if self.cycle.completed_in_cycle < 4:
                self.cycle.skip_break()
        self.assertEqual(self.cycle.countdown_kind, "long_break")

    def test_break_completed_callback_runs_only_when_a_break_reaches_zero(self):
        finished = []
        self.cycle.on_break_completed = lambda: finished.append(self.cycle.phase)
        self._finish_one_study()
        self.cycle.start_break()
        self.clock.advance(60)
        self.assertEqual(self.cycle.phase, "on_break")
        self.cycle.skip_break()
        self.assertEqual(finished, [])
        self.cycle.start_study()
        self.clock.advance(60)
        self.cycle.start_break()
        self.clock.advance(2 * 60)
        self.assertEqual(self.cycle.phase, "ready")
        self.assertEqual(len(finished), 1)

    def _finish_one_study(self):
        self.cycle.set_subject("Python Programming")
        self.assertTrue(self.cycle.start_study())
        self.clock.advance(60)

    def _reach_long_break(self):
        self.cycle.set_subject("Artificial Intelligence")
        for _ in range(3):
            self.cycle.start_study()
            self.clock.advance(60)
            self.cycle.skip_break()
        self.cycle.start_study()
        self.clock.advance(60)


if __name__ == "__main__":
    unittest.main()
