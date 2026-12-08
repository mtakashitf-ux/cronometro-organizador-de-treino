import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dial_math import (  # noqa: E402
    MAX_SECONDS, MINUTES_HAND, SECONDS_HAND, HandDrag, angle_at, angle_delta, hand_angles, snap_seconds,
)


class DialMathTest(unittest.TestCase):
    def test_angle_at_clockwise_from_twelve(self):
        self.assertAlmostEqual(angle_at(0, -10, 0, 0), 0)
        self.assertAlmostEqual(angle_at(10, 0, 0, 0), 90)
        self.assertAlmostEqual(angle_at(0, 10, 0, 0), 180)
        self.assertAlmostEqual(angle_at(-10, 0, 0, 0), 270)

    def test_angle_delta_crosses_twelve(self):
        self.assertAlmostEqual(angle_delta(350, 10), 20)
        self.assertAlmostEqual(angle_delta(10, 350), -20)

    def test_hand_angles(self):
        self.assertEqual(hand_angles(15), (90, 1.5))
        self.assertEqual(hand_angles(90), (180, 9))  # 1:30 -> segundos em 30, minutos em 1,5 min
        self.assertEqual(hand_angles(3600 + 900), (0, 90))

    def test_snap_light_magnet_on_seconds_hand(self):
        self.assertEqual(snap_seconds(62, SECONDS_HAND), 60)
        self.assertEqual(snap_seconds(72, SECONDS_HAND), 75)
        self.assertEqual(snap_seconds(67, SECONDS_HAND), 67)  # longe do múltiplo: mantém 1 s de precisão

    def test_snap_minutes_hand_steps_of_15(self):
        self.assertEqual(snap_seconds(67, MINUTES_HAND), 60)
        self.assertEqual(snap_seconds(83, MINUTES_HAND), 90)

    def test_drag_seconds_full_lap_adds_a_minute(self):
        drag = HandDrag(SECONDS_HAND, 5, start_angle=30)
        value = 0
        for a in range(40, 30 + 360 + 61, 10):  # volta completa + 60°
            value = drag.move(a % 360)
        self.assertEqual(value, 75)

    def test_drag_minutes_quarter_adds_15_minutes(self):
        drag = HandDrag(MINUTES_HAND, 75, start_angle=7.5)
        value = 0
        for a in (30, 60, 97.5):
            value = drag.move(a)
        self.assertEqual(value, 75 + 15 * 60)

    def test_drag_clamps(self):
        drag = HandDrag(SECONDS_HAND, 5, start_angle=30)
        self.assertEqual(drag.move(0), 0)
        drag = HandDrag(MINUTES_HAND, MAX_SECONDS - 10, start_angle=0)
        self.assertEqual(drag.move(90), MAX_SECONDS)


if __name__ == "__main__":
    unittest.main()
