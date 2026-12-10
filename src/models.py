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
    warmup_sets: int = 0

    @property
    def summary(self) -> str:
        peso = f"{self.weight:g} kg" if self.weight else "peso corporal"
        aquec = f" (+{self.warmup_sets} aquec.)" if self.warmup_sets else ""
        return f"{self.sets} x {self.reps}{aquec} · {peso} · descanso {self.rest_label}"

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
            warmup_sets=row["warmup_sets"],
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


# Tipos de série (modelo Hevy/Strong). Só "aquecimento" fica fora das estatísticas.
SET_KINDS = {
    "normal": "Normal",
    "aquecimento": "Aquecimento",
    "falha": "Até a falha",
    "drop": "Drop set",
}
WARMUP = "aquecimento"


@dataclass
class SetEntry:
    """Uma série executada: carga, repetições e tipo."""

    reps: int
    weight: float
    kind: str = "normal"
    id: int = 0
    position: int = 0

    @property
    def is_warmup(self) -> bool:
        return self.kind == WARMUP

    @property
    def e1rm(self) -> float:
        """1RM estimado (Epley). Só faz sentido até ~12 reps."""
        if self.reps <= 0 or self.weight <= 0:
            return 0.0
        if self.reps == 1:
            return self.weight
        return self.weight * (1 + self.reps / 30)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "SetEntry":
        return cls(
            id=row["id"],
            position=row["position"],
            reps=row["reps"],
            weight=row["weight"],
            kind=row["kind"],
        )


def summarize_sets(sets: list[SetEntry]) -> tuple[int, int, float]:
    """Resumo (séries, reps, carga) usando só séries válidas: carga máxima e reps feitas nela."""
    work = [s for s in sets if not s.is_warmup]
    if not work:
        return 0, 0, 0.0
    top = max(work, key=lambda s: (s.weight, s.reps))
    return len(work), top.reps, top.weight


# Formatos de resultado de WOD (modelo Wodify/SugarWOD), com os nomes usados no cronômetro.
WOD_TYPES = {
    "for_time": "Por tempo (For Time)",
    "amrap": "Contra o relógio (AMRAP)",
    "emom": "Meta por minuto (EMOM)",
    "intervalado": "Intervalado (Tabata)",
    "carga": "Carga máxima",
    "outro": "Outro",
}


@dataclass
class WodResult:
    id: int
    workout_id: int
    performed_at: str
    wod_type: str = "for_time"
    time_sec: int = 0
    rounds: int = 0
    reps: int = 0
    weight: float = 0.0
    rx: bool = True
    notes: str = ""

    @property
    def type_label(self) -> str:
        return WOD_TYPES.get(self.wod_type, self.wod_type)

    @property
    def score(self) -> str:
        """Placar no formato usual do CrossFit."""
        t = self.wod_type
        if t == "for_time":
            m, s = divmod(max(0, self.time_sec), 60)
            return f"{m}:{s:02d}"
        if t == "amrap":
            return f"{self.rounds} rounds + {self.reps} reps" if self.reps else f"{self.rounds} rounds"
        if t in ("emom", "intervalado"):
            base = f"{self.rounds} rounds"
            return f"{base} · {self.reps} reps" if self.reps else base
        if t == "carga":
            return f"{self.weight:g} kg".replace(".", ",")
        return self.notes.splitlines()[0] if self.notes else "feito"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "WodResult":
        return cls(
            id=row["id"],
            workout_id=row["workout_id"],
            performed_at=row["performed_at"],
            wod_type=row["wod_type"],
            time_sec=row["time_sec"],
            rounds=row["rounds"],
            reps=row["reps"],
            weight=row["weight"],
            rx=bool(row["rx"]),
            notes=row["notes"],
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
