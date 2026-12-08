"""Camada de persistência SQLite (100% local).

O arquivo do banco fica em FLET_APP_STORAGE_DATA quando o app roda empacotado
(Android/desktop build). Em desenvolvimento, cai para ./storage/data.
"""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from models import Exercise, LoadRecord, Workout

DB_FILENAME = "treino.db"
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS workouts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    category    TEXT    NOT NULL DEFAULT 'musculacao',
    notes       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS exercises (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    workout_id  INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    name        TEXT    NOT NULL,
    sets        INTEGER NOT NULL DEFAULT 3,
    reps        INTEGER NOT NULL DEFAULT 10,
    weight      REAL    NOT NULL DEFAULT 0,
    rest_sec    INTEGER NOT NULL DEFAULT 60,
    notes       TEXT    NOT NULL DEFAULT '',
    position    INTEGER NOT NULL DEFAULT 0
);

-- Histórico de carga: uma linha cada vez que o exercício é registrado num treino.
CREATE TABLE IF NOT EXISTS load_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id  INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE,
    sets         INTEGER NOT NULL,
    reps         INTEGER NOT NULL,
    weight       REAL    NOT NULL,
    performed_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_exercises_workout ON exercises(workout_id, position);
CREATE INDEX IF NOT EXISTS idx_history_exercise ON load_history(exercise_id, performed_at);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def default_db_path() -> Path:
    base = os.getenv("FLET_APP_STORAGE_DATA")
    folder = Path(base) if base else Path(__file__).resolve().parent.parent / "storage" / "data"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / DB_FILENAME


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str | None = None):
        self.path = str(path) if path else str(default_db_path())
        # check_same_thread=False: o timer roda em tasks asyncio que podem ler settings.
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self._migrate()

    @contextmanager
    def tx(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _migrate(self) -> None:
        with self.tx() as c:
            c.executescript(SCHEMA)
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        self.conn.close()

    # ---------- Workouts ----------

    def create_workout(self, name: str, category: str = "musculacao", notes: str = "") -> Workout:
        now = _now()
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO workouts (name, category, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (name.strip(), category, notes, now, now),
            )
        return self.get_workout(cur.lastrowid)

    def get_workout(self, workout_id: int) -> Workout | None:
        row = self.conn.execute("SELECT * FROM workouts WHERE id = ?", (workout_id,)).fetchone()
        return Workout.from_row(row) if row else None

    def list_workouts(self) -> list[Workout]:
        rows = self.conn.execute("SELECT * FROM workouts ORDER BY updated_at DESC, id DESC").fetchall()
        return [Workout.from_row(r) for r in rows]

    def update_workout(self, workout_id: int, name: str, category: str, notes: str) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE workouts SET name = ?, category = ?, notes = ?, updated_at = ? WHERE id = ?",
                (name.strip(), category, notes, _now(), workout_id),
            )

    def delete_workout(self, workout_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM workouts WHERE id = ?", (workout_id,))

    # ---------- Exercises ----------

    def add_exercise(
        self,
        workout_id: int,
        name: str,
        sets: int = 3,
        reps: int = 10,
        weight: float = 0.0,
        rest_sec: int = 60,
        notes: str = "",
    ) -> Exercise:
        with self.tx() as c:
            pos = c.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM exercises WHERE workout_id = ?", (workout_id,)
            ).fetchone()[0]
            cur = c.execute(
                "INSERT INTO exercises (workout_id, name, sets, reps, weight, rest_sec, notes, position)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (workout_id, name.strip(), sets, reps, weight, rest_sec, notes, pos),
            )
            c.execute("UPDATE workouts SET updated_at = ? WHERE id = ?", (_now(), workout_id))
        return self.get_exercise(cur.lastrowid)

    def get_exercise(self, exercise_id: int) -> Exercise | None:
        row = self.conn.execute("SELECT * FROM exercises WHERE id = ?", (exercise_id,)).fetchone()
        return Exercise.from_row(row) if row else None

    def list_exercises(self, workout_id: int) -> list[Exercise]:
        rows = self.conn.execute(
            "SELECT * FROM exercises WHERE workout_id = ? ORDER BY position, id", (workout_id,)
        ).fetchall()
        return [Exercise.from_row(r) for r in rows]

    def update_exercise(self, ex: Exercise) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE exercises SET name = ?, sets = ?, reps = ?, weight = ?, rest_sec = ?, notes = ?"
                " WHERE id = ?",
                (ex.name.strip(), ex.sets, ex.reps, ex.weight, ex.rest_sec, ex.notes, ex.id),
            )
            c.execute("UPDATE workouts SET updated_at = ? WHERE id = ?", (_now(), ex.workout_id))

    def move_exercise(self, exercise_id: int, direction: int) -> None:
        """Troca a posição do exercício com o vizinho (direction = -1 sobe, +1 desce)."""
        ex = self.get_exercise(exercise_id)
        if ex is None:
            return
        items = self.list_exercises(ex.workout_id)
        idx = next(i for i, e in enumerate(items) if e.id == exercise_id)
        target = idx + direction
        if not 0 <= target < len(items):
            return
        items[idx], items[target] = items[target], items[idx]
        with self.tx() as c:
            for pos, item in enumerate(items):
                c.execute("UPDATE exercises SET position = ? WHERE id = ?", (pos, item.id))

    def duplicate_workout(self, workout_id: int) -> Workout:
        src = self.get_workout(workout_id)
        copy = self.create_workout(f"{src.name} (cópia)", src.category, src.notes)
        for e in self.list_exercises(workout_id):
            self.add_exercise(copy.id, e.name, e.sets, e.reps, e.weight, e.rest_sec, e.notes)
        return copy

    def delete_exercise(self, exercise_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))

    # ---------- Histórico de carga ----------

    def log_load(self, exercise_id: int, sets: int, reps: int, weight: float, when: str | None = None) -> LoadRecord:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO load_history (exercise_id, sets, reps, weight, performed_at) VALUES (?, ?, ?, ?, ?)",
                (exercise_id, sets, reps, weight, when or _now()),
            )
        row = self.conn.execute("SELECT * FROM load_history WHERE id = ?", (cur.lastrowid,)).fetchone()
        return LoadRecord.from_row(row)

    def load_history(self, exercise_id: int, limit: int = 50) -> list[LoadRecord]:
        rows = self.conn.execute(
            "SELECT * FROM load_history WHERE exercise_id = ? ORDER BY performed_at DESC, id DESC LIMIT ?",
            (exercise_id, limit),
        ).fetchall()
        return [LoadRecord.from_row(r) for r in rows]

    def last_load(self, exercise_id: int) -> LoadRecord | None:
        hist = self.load_history(exercise_id, limit=1)
        return hist[0] if hist else None

    def previous_load(self, exercise_id: int) -> LoadRecord | None:
        """Penúltimo registro: base de comparação com o último."""
        hist = self.load_history(exercise_id, limit=2)
        return hist[1] if len(hist) > 1 else None

    def best_weight(self, exercise_id: int) -> float:
        row = self.conn.execute(
            "SELECT COALESCE(MAX(weight), 0) FROM load_history WHERE exercise_id = ?", (exercise_id,)
        ).fetchone()
        return float(row[0])

    def delete_load(self, record_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM load_history WHERE id = ?", (record_id,))

    def recent_history(self, limit: int = 100) -> list[dict]:
        """Histórico geral (todas as fichas) para a aba Histórico."""
        rows = self.conn.execute(
            "SELECT h.*, e.name AS exercise_name, w.name AS workout_name"
            " FROM load_history h"
            " JOIN exercises e ON e.id = h.exercise_id"
            " JOIN workouts w ON w.id = e.workout_id"
            " ORDER BY h.performed_at DESC, h.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ---------- Settings ----------

    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
