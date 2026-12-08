import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from database import Database  # noqa: E402


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def test_workout_crud(self):
        w = self.db.create_workout("Treino A", "musculacao", "peito e tríceps")
        self.assertEqual(self.db.get_workout(w.id).name, "Treino A")
        self.db.update_workout(w.id, "Treino A1", "crossfit", "")
        self.assertEqual(self.db.get_workout(w.id).category, "crossfit")
        self.db.delete_workout(w.id)
        self.assertIsNone(self.db.get_workout(w.id))

    def test_exercise_crud_and_cascade(self):
        w = self.db.create_workout("Treino B")
        e1 = self.db.add_exercise(w.id, "Supino", 4, 8, 60)
        e2 = self.db.add_exercise(w.id, "Crucifixo", 3, 12, 14)
        self.assertEqual([e.position for e in self.db.list_exercises(w.id)], [0, 1])
        e1.weight = 62.5
        self.db.update_exercise(e1)
        self.assertEqual(self.db.get_exercise(e1.id).weight, 62.5)
        self.db.delete_exercise(e2.id)
        self.assertEqual(len(self.db.list_exercises(w.id)), 1)
        self.db.log_load(e1.id, 4, 8, 62.5)
        self.db.delete_workout(w.id)
        self.assertIsNone(self.db.get_exercise(e1.id))
        self.assertEqual(self.db.recent_history(), [])

    def test_load_history_order(self):
        w = self.db.create_workout("Treino C")
        e = self.db.add_exercise(w.id, "Agachamento")
        self.db.log_load(e.id, 4, 10, 80, "2026-12-01T10:00:00")
        self.db.log_load(e.id, 4, 10, 85, "2026-12-03T10:00:00")
        self.assertEqual(self.db.last_load(e.id).weight, 85)
        self.assertEqual(self.db.last_load(e.id).volume, 4 * 10 * 85)
        self.assertEqual(self.db.recent_history()[0]["exercise_name"], "Agachamento")

    def test_settings(self):
        self.assertEqual(self.db.get_setting("x", "padrao"), "padrao")
        self.db.set_setting("x", "1")
        self.db.set_setting("x", "2")
        self.assertEqual(self.db.get_setting("x"), "2")

    def test_persists_on_disk(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.db"
            db = Database(path)
            db.create_workout("Persistente")
            db.close()
            db = Database(path)
            self.assertEqual(db.list_workouts()[0].name, "Persistente")
            db.close()

    def test_move_and_duplicate(self):
        w = self.db.create_workout("Treino D")
        a = self.db.add_exercise(w.id, "A")
        b = self.db.add_exercise(w.id, "B")
        self.db.move_exercise(b.id, -1)
        self.assertEqual([e.name for e in self.db.list_exercises(w.id)], ["B", "A"])
        self.db.move_exercise(b.id, -1)  # já é o primeiro: nada muda
        self.assertEqual([e.name for e in self.db.list_exercises(w.id)], ["B", "A"])
        copy = self.db.duplicate_workout(w.id)
        self.assertEqual([e.name for e in self.db.list_exercises(copy.id)], ["B", "A"])

    def test_previous_and_best(self):
        w = self.db.create_workout("Treino E")
        e = self.db.add_exercise(w.id, "Remada")
        self.assertIsNone(self.db.previous_load(e.id))
        self.db.log_load(e.id, 3, 10, 50, "2026-12-01T10:00:00")
        r = self.db.log_load(e.id, 3, 10, 45, "2026-12-02T10:00:00")
        self.assertEqual(self.db.previous_load(e.id).weight, 50)
        self.assertEqual(self.db.best_weight(e.id), 50)
        self.db.delete_load(r.id)
        self.assertEqual(self.db.last_load(e.id).weight, 50)


if __name__ == "__main__":
    unittest.main()
