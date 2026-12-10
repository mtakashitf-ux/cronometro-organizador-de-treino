import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from database import Database  # noqa: E402
from models import SetEntry  # noqa: E402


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

    def test_session_excludes_warmup(self):
        w = self.db.create_workout("Treino F")
        e = self.db.add_exercise(w.id, "Supino", 3, 8, 80, warmup_sets=2)
        self.assertEqual(self.db.get_exercise(e.id).warmup_sets, 2)
        sets = [
            SetEntry(12, 40, "aquecimento"),
            SetEntry(6, 100, "aquecimento"),  # aquecimento pesado não vira recorde
            SetEntry(8, 80),
            SetEntry(8, 80),
            SetEntry(6, 82.5, "falha"),
            SetEntry(10, 60, "drop"),
        ]
        rec = self.db.log_session(e.id, sets, "2026-12-01T10:00:00")
        self.assertEqual((rec.sets, rec.reps, rec.weight), (4, 6, 82.5))
        self.assertEqual(len(self.db.set_logs(rec.id)), 6)
        self.assertEqual(self.db.best_weight(e.id), 82.5)
        self.assertEqual(self.db.recent_history()[0]["warmups"], 2)
        series = self.db.exercise_series("supino ")
        self.assertEqual(series[0]["weight"], 82.5)
        self.assertAlmostEqual(series[0]["e1rm"], 80 * (1 + 8 / 30))
        self.db.delete_load(rec.id)
        self.assertEqual(self.db.set_logs(rec.id), [])

    def test_series_groups_by_name_and_old_records(self):
        a = self.db.create_workout("A")
        b = self.db.create_workout("B")
        e1 = self.db.add_exercise(a.id, "Agachamento")
        e2 = self.db.add_exercise(b.id, "agachamento")
        self.db.log_load(e1.id, 4, 10, 80, "2026-12-01T10:00:00")  # registro antigo, sem séries
        self.db.log_session(e2.id, [SetEntry(5, 90)], "2026-12-03T10:00:00")
        self.db.log_session(e1.id, [SetEntry(5, 95)], "2026-12-03T18:00:00")
        series = self.db.exercise_series("Agachamento")
        self.assertEqual([p["weight"] for p in series], [80, 95])
        self.assertEqual(self.db.tracked_exercises()[0][1], 2)
        self.assertEqual(len(self.db.sets_for_record(self.db.load_history(e1.id)[-1])), 4)

    def test_wods_and_training_dates(self):
        w = self.db.create_workout("WOD", "crossfit")
        e = self.db.add_exercise(w.id, "Thruster")
        r = self.db.log_wod(w.id, "for_time", time_sec=372, rx=False, when="2026-12-02T07:00:00")
        self.assertEqual(r.score, "6:12")
        self.assertFalse(r.rx)
        self.db.log_wod(w.id, "amrap", rounds=5, reps=12, when="2026-12-04T07:00:00")
        self.assertEqual(self.db.list_wods(w.id)[0].score, "5 rounds + 12 reps")
        self.db.log_load(e.id, 3, 10, 40, "2026-12-02T07:30:00")
        from datetime import date

        self.assertEqual(self.db.training_dates(), {date(2026, 12, 2), date(2026, 12, 4)})
        self.assertEqual(self.db.training_dates(date(2026, 12, 3)), {date(2026, 12, 4)})
        self.db.delete_wod(r.id)
        self.assertEqual(len(self.db.recent_wods()), 1)

    def test_migrates_v1_database(self):
        import sqlite3
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            c = sqlite3.connect(path)
            c.executescript(
                "CREATE TABLE workouts (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,"
                " category TEXT NOT NULL DEFAULT 'musculacao', notes TEXT NOT NULL DEFAULT '',"
                " created_at TEXT NOT NULL, updated_at TEXT NOT NULL);"
                "CREATE TABLE exercises (id INTEGER PRIMARY KEY AUTOINCREMENT, workout_id INTEGER NOT NULL,"
                " name TEXT NOT NULL, sets INTEGER NOT NULL DEFAULT 3, reps INTEGER NOT NULL DEFAULT 10,"
                " weight REAL NOT NULL DEFAULT 0, rest_sec INTEGER NOT NULL DEFAULT 60,"
                " notes TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0);"
                "INSERT INTO workouts VALUES (1, 'Velho', 'musculacao', '', 'x', 'x');"
                "INSERT INTO exercises (workout_id, name) VALUES (1, 'Rosca');"
                "PRAGMA user_version = 1;"
            )
            c.commit()
            c.close()
            db = Database(path)
            self.assertEqual(db.list_exercises(1)[0].warmup_sets, 0)
            db.close()


if __name__ == "__main__":
    unittest.main()
