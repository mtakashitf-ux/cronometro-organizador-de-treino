import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from stats import frequency_summary, heatmap_grid, nice_range  # noqa: E402

TODAY = date(2026, 12, 10)  # quinta-feira


class StatsTest(unittest.TestCase):
    def test_frequency(self):
        days = {TODAY, TODAY - timedelta(days=1), TODAY - timedelta(days=8), TODAY - timedelta(days=15)}
        f = frequency_summary(days, TODAY)
        self.assertEqual(f["week"], 2)
        self.assertEqual(f["last30"], 4)
        self.assertEqual(f["streak_weeks"], 3)
        self.assertAlmostEqual(f["avg_week"], 0.5)

    def test_open_week_does_not_break_streak(self):
        days = {TODAY - timedelta(days=7), TODAY - timedelta(days=14)}
        self.assertEqual(frequency_summary(days, TODAY)["streak_weeks"], 2)
        self.assertEqual(frequency_summary(set(), TODAY)["streak_weeks"], 0)

    def test_heatmap(self):
        grid = heatmap_grid({TODAY}, weeks=4, today=TODAY)
        self.assertEqual(len(grid), 4)
        self.assertEqual(grid[0][0][0].weekday(), 0)
        last = grid[-1]
        self.assertTrue(last[3][1])  # quinta treinou
        self.assertTrue(last[4][2])  # sexta é futuro

    def test_nice_range(self):
        lo, hi, step = nice_range([57, 83])
        self.assertLessEqual(lo, 57)
        self.assertGreaterEqual(hi, 83)
        self.assertIn(step, (10, 20, 25))
        lo, hi, _ = nice_range([60, 60])
        self.assertLess(lo, 60)
        self.assertGreater(hi, 60)


if __name__ == "__main__":
    unittest.main()
