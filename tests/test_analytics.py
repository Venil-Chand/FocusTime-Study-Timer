"""Check date grouping and subject filtering for the dashboard."""

from datetime import date
import unittest

from analytics import monthly_report, weekly_report, ranked_subjects, period_report, study_streak, study_totals, week_totals
from analytics import yearly_report
from history import StudySession


class TestStudyTotals(unittest.TestCase):
    def test_annual_subjects_use_selected_period_and_rank_ties(self):
        day = date(2026, 3, 1)
        rows = [StudySession("Math", 20, day), StudySession("Art", 10, day),
                StudySession("Art", 10, day), StudySession("Other", 40, date(2025, 3, 1)),
                StudySession("Other", 40, date(2026, 3, 2))]
        report = yearly_report(iter(rows), day)
        self.assertTrue(report.endswith("Art: 20 min\nMath: 20 min"))
        self.assertNotIn("Other", report)

    def test_monthly_percentage_uses_rounded_full_month_target(self):
        day = date(2024, 2, 1)
        for minutes, expected in [(17, "50.0%"), (34, "100.0%"), (51, "150.0%")]:
            report = monthly_report([StudySession("Art", minutes, day)], day, 8)
            self.assertIn("Monthly goal achieved: " + expected, report)
        self.assertNotIn("goal achieved", monthly_report([], day, 0))

    def test_annual_rollover_resets_streak_and_limits_previous_year(self):
        rows = [StudySession("Art", 10, date(2025, 1, 1)),
                StudySession("Art", 20, date(2025, 12, 31)),
                StudySession("Art", 30, date(2026, 1, 1))]
        report = yearly_report(iter(rows), date(2026, 1, 1))
        self.assertIn("Longest streak: 1 day", report)
        self.assertIn("10 min (change: +20 min)", report)
        self.assertIn("2026-01 | 30 min | 1 | 1", report)

    def test_previous_leap_day_enters_comparison_only_in_march(self):
        rows = [StudySession("Math", 15, date(2024, 2, 29))]
        feb = yearly_report(rows, date(2025, 2, 28))
        march = yearly_report(rows, date(2025, 3, 1))
        self.assertIn("0 min (change: +0 min)", feb)
        self.assertIn("15 min (change: -15 min)", march)

    def test_month_comparison_handles_new_year_and_short_months(self):
        rows = [StudySession("A", 25, date(2025, 12, 1)),
                StudySession("A", 90, date(2025, 12, 3)),
                StudySession("B", 10, date(2026, 1, 2))]
        text = monthly_report(iter(rows), date(2026, 1, 2))
        self.assertIn("2025-12-01 to 2025-12-02: 25 min", text)
        self.assertIn("Change: 15 min less", text)
        self.assertIn("2024-02-29: 0 min", monthly_report([], date(2024, 3, 31)))
        self.assertNotIn("Change:", monthly_report([], date.min))

    def test_month_report_leap_day_and_ties(self):
        today = date(2024, 2, 29)
        rows = [StudySession("Art", 20, today), StudySession("Art", 10, today),
                StudySession("Biology", 30, date(2024, 2, 1)),
                StudySession("Other", 100, date(2024, 1, 31)),
                StudySession("Future", 100, date(2024, 3, 1))]
        text = monthly_report(rows, today)
        self.assertIn("Month to date: 1h 00m", text)
        self.assertIn("Sessions: 3 | Active days: 2 of 29", text)
        self.assertIn("Best day: 2024-02-01", text)
        self.assertLess(text.index("Art"), text.index("Biology"))
        self.assertNotIn("Best day", monthly_report([], today))

    def test_top_weekday_combines_dates_and_shows_tied_totals_in_week_order(self):
        rows = [StudySession("Art", minutes, date(2026, 12, day))
                for day, minutes in [(7, 15), (14, 20), (8, 35), (16, 60)]]
        report = monthly_report(rows, date(2026, 12, 15))
        self.assertIn("Top weekday by total time: Monday, Tuesday (35 min)", report)
        self.assertNotIn("Top weekday", monthly_report([], date.today()))

    def test_year_to_date_uses_distinct_dates_and_excludes_future_rows(self):
        rows = [StudySession("A", 10, day) for day in (
            date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 1),
            date(2026, 3, 3), date(2026, 3, 4))]
        report = monthly_report(iter(rows), date(2026, 3, 3))
        self.assertIn("Year to date (2026): 30 min", report)
        self.assertIn("Study days this year: 2", report)

    def test_consistency_counts_distinct_elapsed_days_only(self):
        rows = [StudySession("Art", 10, date(2026, 3, day)) for day in (1, 1, 3, 5)]
        self.assertIn("Study consistency: 50.0%", monthly_report(rows, date(2026, 3, 4)))
        self.assertIn("Study consistency: 0.0%", monthly_report([], date.min))

    def test_monthly_target_scales_to_leap_february_and_rounds_up(self):
        day = date(2024, 2, 29)
        self.assertIn("Monthly goal: 34 min (34 min left)", monthly_report([], day, 8))
        self.assertIn("34 min (reached)", monthly_report([StudySession("Art", 35, day)], day, 8))

    def test_weekly_goal_pace_rounds_up_and_includes_today(self):
        monday = date(2026, 12, 14)
        self.assertIn("2 min/day", weekly_report([], monday, goal=8))
        sunday = date(2026, 12, 20)
        rows = [StudySession("Art", 10, monday)]
        self.assertIn("5 min/day", weekly_report(rows, sunday, goal=15))
        self.assertIn("Weekly goal reached", weekly_report(rows, sunday, goal=9))

    def test_weekly_report_counts_active_days_and_excludes_other_weeks(self):
        sessions = [StudySession("Maths", 10, date(2026, 12, 14)),
                    StudySession("English", 15, date(2026, 12, 14)),
                    StudySession("Science", 35, date(2026, 12, 16)),
                    StudySession("Other", 50, date(2026, 12, 13)),
                    StudySession("Future", 60, date(2026, 12, 17))]
        report = weekly_report(iter(sessions), date(2026, 12, 16))
        self.assertIn("1h 00m (3 sessions)", report)
        self.assertIn("Active days: 2 of 3 | Average per active day: 30 min", report)
        self.assertIn("Previous full week: 50 min", report)

    def test_empty_week_has_no_active_day_average(self):
        report = weekly_report([], date.min)
        self.assertIn("Active days: 0 of 1 | Average per active day: N/A", report)

    def test_report_crosses_year_and_ignores_future_sessions(self):
        report = weekly_report([StudySession("A", 10, date(2025, 12, 28)),
                                StudySession("B", 30, date(2025, 12, 29)),
                                StudySession("C", 50, date(2026, 1, 2))], date(2026, 1, 1))
        self.assertIn("Week to date: 30 min", report)
        self.assertIn("Previous full week: 10 min", report)
        self.assertEqual(len(report.splitlines()[4:]), 4)

    def test_first_calendar_week_has_no_previous_week(self):
        sessions = [StudySession("Maths", 20, date.min)]
        self.assertEqual(week_totals(sessions, date.min), (20, 0))
        self.assertEqual(week_totals(sessions, date(1, 1, 8)), (0, 20))

    def test_equal_totals_and_casefolded_names_have_a_stable_order(self):
        expected = [("Python", 20), ("python", 20)]
        self.assertEqual(ranked_subjects(dict(reversed(expected))), expected)
        self.assertEqual(ranked_subjects(dict(expected)), expected)

    def test_daily_and_monthly_buckets_cross_the_year_boundary(self):
        today = date(2026, 1, 2)
        sessions = [
            StudySession("Maths", 20, date(2025, 12, 28)),
            StudySession("Maths", 30, date(2026, 1, 2)),
            StudySession("Python", 25, date(2026, 1, 2)),
            StudySession("Python", 15, date(2025, 7, 1)),
            StudySession("Maths", 60, date(2026, 1, 3)),
        ]
        totals = study_totals(sessions, today)
        self.assertEqual(totals["today"], 55)
        self.assertEqual(totals["month"], 55)
        self.assertEqual(totals["sessions"], 4)
        self.assertEqual([minutes for _, minutes in totals["daily"]], [0, 20, 0, 0, 0, 0, 55])
        self.assertEqual(totals["monthly"][-2:], [("Dec '25", 20), ("Jan '26", 55)])
        self.assertEqual(sum(minutes for _, minutes in totals["monthly"]), 75)

        maths = study_totals(sessions, today, subject="Maths")
        self.assertEqual(maths["today"], 30)
        self.assertEqual(maths["sessions"], 2)
        self.assertEqual(maths["subjects"], [("Maths", 50), ("Python", 40)])

    def test_empty_history_keeps_zero_buckets_for_both_charts(self):
        totals = study_totals([], date(2024, 2, 29))
        self.assertEqual(totals["sessions"], 0)
        self.assertEqual(len(totals["daily"]), 7)
        self.assertEqual(len(totals["monthly"]), 6)
        self.assertFalse(any(minutes for _, minutes in totals["monthly"]))

    def test_period_report_uses_exact_bounds_and_does_not_include_future_dates(self):
        today = date(2024, 3, 2)
        sessions = [
            StudySession("Maths", 10, date(2024, 2, 28)),
            StudySession("Maths", 20, date(2024, 2, 29)),
            StudySession("Python", 15, date(2024, 2, 29)),
            StudySession("Python", 60, date(2024, 3, 3)),
        ]
        daily = period_report(sessions, today, date(2024, 2, 29), False)
        self.assertEqual((daily["minutes"], daily["count"]), (35, 2))
        self.assertEqual(daily["subjects"], [("Maths", 20), ("Python", 15)])
        self.assertEqual([amount for _, amount in daily["trend"][-2:]], [10, 35])
        february = period_report(sessions, today, date(2024, 2, 1), True, "Maths")
        self.assertEqual((february["minutes"], february["count"]), (30, 2))
        march = period_report(sessions, today, today, True)
        self.assertEqual(march["minutes"], 0)
        self.assertEqual(march["trend"][-2:], [("Feb '24", 45), ("Mar '24", 0)])


class TestProgressInsights(unittest.TestCase):
    def test_streak_counts_consecutive_study_days(self):
        today = date(2026, 3, 2)
        sessions = [
            StudySession("Maths", 25, date(2026, 2, 20)),
            StudySession("Maths", 25, date(2026, 2, 21)),
            StudySession("Maths", 25, date(2026, 2, 22)),
            StudySession("Maths", 25, date(2026, 2, 23)),
            StudySession("Python", 25, date(2026, 2, 28)),
            StudySession("Python", 10, date(2026, 3, 1)),
            StudySession("Maths", 15, date(2026, 3, 1)),
            StudySession("Maths", 30, date(2026, 3, 2)),
            StudySession("Maths", 30, date(2026, 3, 9)),
        ]
        self.assertEqual(study_streak(sessions, today), (3, 4))

    def test_streak_stays_alive_until_the_end_of_today(self):
        sessions = [StudySession("Maths", 25, date(2026, 3, 1))]
        self.assertEqual(study_streak(sessions, date(2026, 3, 2)), (1, 1))
        self.assertEqual(study_streak(sessions, date(2026, 3, 3)), (0, 1))
        self.assertEqual(study_streak([], date(2026, 3, 3)), (0, 0))

    def test_week_totals_start_on_monday_and_ignore_future_dates(self):
        today = date(2026, 12, 3)  # Thursday
        sessions = [
            StudySession("Maths", 20, date(2026, 11, 30)),  # Monday this week
            StudySession("Maths", 40, date(2026, 12, 3)),
            StudySession("Maths", 90, date(2026, 12, 4)),   # tomorrow
            StudySession("Python", 30, date(2026, 11, 29)),  # Sunday last week
            StudySession("Python", 15, date(2026, 11, 23)),  # Monday last week
            StudySession("Python", 50, date(2026, 11, 22)),  # two weeks ago
        ]
        self.assertEqual(week_totals(sessions, today), (60, 45))
