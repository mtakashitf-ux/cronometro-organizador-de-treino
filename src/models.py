"""Modelos de dados (dataclasses simples, sem ORM)."""

import sqlite3
from dataclasses import asdict, dataclass, fields

CATEGORIES = {
    "musculacao": "Musculação",
    "crossfit": "CrossFit",
    "funcional": "Funcional",
    "cardio": "Cardio",
    "outro": "Outro",
}


@dataclass
class Workout:
    id: int
    name: str
    category: str = "musculacao"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""

    @property
    def category_label(self) -> str:
        return CATEGORIES.get(self.category, self.category)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Workout":
        return cls(
            id=row["id"],
            name=row["name"],
            category=row["category"],
            notes=row["notes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


@dataclass
class Exercise:
    id: int
    workout_id: int
    name: str
    sets: int = 3
    reps: int = 10
    weight: float = 0.0
    rest_sec: int = 60
    notes: str = ""
    position: int = 0

    @property
    def summary(self) -> str:
        peso = f"{self.weight:g} kg" if self.weight else "peso corporal"
        return f"{self.sets} x {self.reps} · {peso} · descanso {self.rest_label}"

    @property
    def rest_label(self) -> str:
        """Descanso no formato m:ss (ex.: 90 -> '1:30')."""
        m, s = divmod(max(0, self.rest_sec), 60)
        return f"{m}:{s:02d}"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Exercise":
        return cls(
            id=row["id"],
            workout_id=row["workout_id"],
            name=row["name"],
            sets=row["sets"],
            reps=row["reps"],
            weight=row["weight"],
            rest_sec=row["rest_sec"],
            notes=row["notes"],
            position=row["position"],
        )


@dataclass
class LoadRecord:
    id: int
    exercise_id: int
    sets: int
    reps: int
    weight: float
    performed_at: str

    @property
    def volume(self) -> float:
        """Volume total = séries x reps x carga. Usado para comparar evolução."""
        return self.sets * self.reps * self.weight

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "LoadRecord":
        return cls(
            id=row["id"],
            exercise_id=row["exercise_id"],
            sets=row["sets"],
            reps=row["reps"],
            weight=row["weight"],
            performed_at=row["performed_at"],
        )


@dataclass
class TimerConfig:
    """Configuração de um modo de cronômetro. Salva em settings como JSON."""

    mode: str = "stopwatch"  # stopwatch | countdown | tabata | emom | amrap
    work_sec: int = 20  # Tabata: trabalho; EMOM: duração de cada intervalo
    rest_sec: int = 10  # Tabata: descanso entre rounds
    rounds: int = 8
    total_sec: int = 600  # Descanso e AMRAP: tempo total
    prep_sec: int = 10  # contagem de preparação antes de Tabata/EMOM/AMRAP

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "TimerConfig":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
