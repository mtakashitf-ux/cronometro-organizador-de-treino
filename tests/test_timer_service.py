import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from models import TimerConfig  # noqa: E402
from timer_service import (  # noqa: E402
    AMRAP, COUNTDOWN, EMOM, PREP, REST, STOPWATCH, TABATA, WORK,
    TimerEngine, build_segments, format_time,
)


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


class TimerEngineTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()

    def engine(self, **kw):
        return TimerEngine(TimerConfig(**kw), clock=self.clock)

    def test_stopwatch_pause_resume_laps(self):
        e = self.engine(mode=STOPWATCH)
        e.start(); self.clock.advance(5); e.lap()
        e.pause(); self.clock.advance(100)
        self.assertAlmostEqual(e.snapshot().elapsed, 5)
        e.start(); self.clock.advance(2.5)
        s = e.snapshot()
        self.assertAlmostEqual(s.elapsed, 7.5)
        self.assertEqual(s.laps, [5])
        self.assertFalse(s.finished)

    def test_countdown_add_time_and_finish(self):
        e = self.engine(mode=COUNTDOWN, total_sec=60)
        e.start(); self.clock.advance(50)
        self.assertAlmostEqual(e.snapshot().segment_remaining, 10)
        e.add_time(15)
        self.assertAlmostEqual(e.snapshot().segment_remaining, 25)
        self.clock.advance(30)
        s = e.snapshot()
        self.assertTrue(s.finished)
        self.assertFalse(s.running)
        self.assertAlmostEqual(s.elapsed, 75)
        # +15 depois do fim reabre o descanso
        e.add_time(15); e.start()
        self.assertAlmostEqual(e.snapshot().segment_remaining, 15)

    def test_negative_add_time_is_clamped(self):
        e = self.engine(mode=COUNTDOWN, total_sec=10)
        e.add_time(-60)
        self.assertTrue(e.snapshot().finished)

    def test_tabata_sequence(self):
        cfg = TimerConfig(mode=TABATA, work_sec=20, rest_sec=10, rounds=8, prep_sec=10)
        segs = build_segments(cfg)
        self.assertEqual(segs[0].kind, PREP)
        self.assertEqual(sum(1 for s in segs if s.kind == WORK), 8)
        self.assertEqual(sum(1 for s in segs if s.kind == REST), 7)  # sem descanso após o último
        e = TimerEngine(cfg, clock=self.clock)
        self.assertEqual(e.total_duration(), 10 + 8 * 20 + 7 * 10)
        e.start(); self.clock.advance(10 + 20 + 10 + 5)
        s = e.snapshot()
        self.assertEqual((s.segment.kind, s.round, s.total_rounds), (WORK, 2, 8))
        self.assertAlmostEqual(s.segment_remaining, 15)
        self.clock.advance(1000)
        self.assertTrue(e.snapshot().finished)

    def test_emom_rounds(self):
        e = self.engine(mode=EMOM, work_sec=60, rounds=5, prep_sec=0)
        e.start(); self.clock.advance(61)
        s = e.snapshot()
        self.assertEqual(s.round, 2)
        self.assertAlmostEqual(s.segment_remaining, 59)

    def test_amrap_round_counter(self):
        e = self.engine(mode=AMRAP, total_sec=300, prep_sec=10)
        e.start(); self.clock.advance(15)
        e.count_round(); e.count_round()
        s = e.snapshot()
        self.assertEqual((s.segment.kind, s.amrap_rounds), (WORK, 2))
        self.assertAlmostEqual(s.segment_remaining, 295)

    def test_format_time(self):
        self.assertEqual(format_time(125.5), ("02", "05", "500"))
        self.assertEqual(format_time(-1), ("00", "00", "000"))

    def test_config_roundtrip(self):
        cfg = TimerConfig(mode=TABATA, work_sec=30)
        self.assertEqual(TimerConfig.from_dict({**cfg.to_dict(), "lixo": 1}), cfg)


if __name__ == "__main__":
    unittest.main()
