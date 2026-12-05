"""Check date grouping and subject filtering for the dashboard."""

from datetime import date
import unittest

from analytics import period_report, study_totals
from history import StudySession


class TestStudyTotals(unittest.TestCase):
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
