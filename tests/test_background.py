import io
import sys
import unittest
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from alert_service import SAMPLE_RATE, make_beep  # noqa: E402
from models import TimerConfig  # noqa: E402
from notification_service import build_running_info  # noqa: E402
from timer_service import COUNTDOWN, STOPWATCH, TimerEngine, default_clock  # noqa: E402

NOW = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)


class RunningInfoTest(unittest.TestCase):
    def test_countdown_targets_phase_end_and_schedules_alarm_at_total_end(self):
        info = build_running_info("Tabata", "Trabalho", "Round 2/8", True, 12.5, 40, 150, now=NOW)
        self.assertTrue(info.count_down)
        self.assertEqual(info.when, NOW + timedelta(seconds=12.5))
        self.assertEqual(info.alarm_at, NOW + timedelta(seconds=150))
        self.assertEqual(info.title, "Tabata · Trabalho")
        self.assertEqual(info.body, "Round 2/8")

    def test_stopwatch_counts_up_from_start_without_alarm(self):
        info = build_running_info("Geral", "", "", False, 0, 75, 0, now=NOW)
        self.assertFalse(info.count_down)
        self.assertEqual(info.when, NOW - timedelta(seconds=75))
        self.assertIsNone(info.alarm_at)
        self.assertEqual(info.title, "Geral")


class EngineExtrasTest(unittest.TestCase):
    def test_remaining_total(self):
        t = [100.0]
        eng = TimerEngine(TimerConfig(mode=COUNTDOWN, total_sec=90), clock=lambda: t[0])
        eng.start()
        t[0] += 30
        self.assertAlmostEqual(eng.remaining_total(), 60)
        eng.add_time(15)
        self.assertAlmostEqual(eng.remaining_total(), 75)
        eng.configure(TimerConfig(mode=STOPWATCH))
        self.assertEqual(eng.remaining_total(), 0.0)

    def test_default_clock_is_monotonic(self):
        a = default_clock()
        b = default_clock()
        self.assertGreaterEqual(b, a)


class AlarmSoundTest(unittest.TestCase):
    def test_tail_adds_silence(self):
        base = make_beep(1000, 100)
        with_tail = make_beep(1000, 100, tail_ms=500)
        with wave.open(io.BytesIO(base)) as w1, wave.open(io.BytesIO(with_tail)) as w2:
            self.assertEqual(w2.getnframes() - w1.getnframes(), SAMPLE_RATE // 2)


if __name__ == "__main__":
    unittest.main()
