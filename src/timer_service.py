"""Motor do cronômetro, sem dependência de UI.

O tempo é calculado a partir de um relógio monotônico (não de contagem de ticks),
então a precisão não depende da frequência com que a tela é atualizada.
No Android/Linux usa CLOCK_BOOTTIME, que continua contando com o aparelho em
suspensão (tela desligada); time.monotonic() para durante a suspensão.
A UI chama snapshot() num loop asyncio e reage às mudanças de fase.
"""

import time
from dataclasses import dataclass, field
from typing import Callable

from models import TimerConfig

STOPWATCH = "stopwatch"
COUNTDOWN = "countdown"
TABATA = "tabata"
EMOM = "emom"
AMRAP = "amrap"

MODES = {
    STOPWATCH: "Geral",
    COUNTDOWN: "Descanso",
    TABATA: "Intervalado",
    EMOM: "Meta por minuto",
    AMRAP: "Contra o relógio",
}

# Explicação curta de cada modo (aberta pelo ícone "!" na tela).
MODE_HELP = {
    TABATA: (
        "Alterna tempo de esforço e de descanso, repetindo por vários rounds "
        "(ex.: 20 s forte + 10 s parado, 8 vezes).\n\n"
        "Como usar: toque no lápis para definir trabalho, descanso, rounds e "
        "preparação. Aperte play e siga as cores: laranja = esforço, verde = descanso."
    ),
    EMOM: (
        "A cada minuto começa um novo round. Faça a meta de repetições do "
        "exercício e descanse o que sobrar do minuto.\n\n"
        "Como usar: toque no lápis para definir a duração do intervalo e quantos "
        "rounds. Aperte play; o bipe marca o início de cada round."
    ),
    AMRAP: (
        "Faça o máximo de rounds possível dentro do tempo total.\n\n"
        "Como usar: toque no lápis para definir a duração. Aperte play e toque "
        "em +1 sempre que completar um round. No fim aparece o total de rounds."
    ),
}

# Tipos de fase: definem a cor e o som na UI.
PREP = "prep"
WORK = "work"
REST = "rest"

PHASE_LABELS = {PREP: "PREPARAR", WORK: "TRABALHO", REST: "DESCANSO"}

DEFAULT_CONFIGS = {
    STOPWATCH: TimerConfig(mode=STOPWATCH),
    COUNTDOWN: TimerConfig(mode=COUNTDOWN, total_sec=90),
    TABATA: TimerConfig(mode=TABATA, work_sec=20, rest_sec=10, rounds=8, prep_sec=10),
    EMOM: TimerConfig(mode=EMOM, work_sec=60, rounds=10, prep_sec=10),
    AMRAP: TimerConfig(mode=AMRAP, total_sec=12 * 60, prep_sec=10),
}


@dataclass
class Segment:
    kind: str  # PREP | WORK | REST
    duration: float
    round: int = 0  # 0 = fora de round (preparação ou descanso simples)
    label: str = ""


@dataclass
class Snapshot:
    mode: str
    running: bool
    finished: bool
    elapsed: float  # tempo total decorrido (s)
    segment_index: int
    segment: Segment | None
    segment_elapsed: float
    segment_remaining: float  # para o cronômetro geral, é o elapsed
    round: int
    total_rounds: int
    progress: float  # 0..1 dentro da fase atual (geral: posição no minuto)
    laps: list[float] = field(default_factory=list)
    amrap_rounds: int = 0

    @property
    def display_seconds(self) -> float:
        return self.elapsed if self.mode == STOPWATCH else self.segment_remaining


def build_segments(cfg: TimerConfig) -> list[Segment]:
    """Transforma a configuração em uma sequência linear de fases."""
    segs: list[Segment] = []
    if cfg.mode == STOPWATCH:
        return segs
    if cfg.mode == COUNTDOWN:
        return [Segment(REST, float(cfg.total_sec), 0, "DESCANSO")]
    if cfg.prep_sec > 0:
        segs.append(Segment(PREP, float(cfg.prep_sec), 0, "PREPARAR"))
    if cfg.mode == TABATA:
        for r in range(1, cfg.rounds + 1):
            segs.append(Segment(WORK, float(cfg.work_sec), r, "TRABALHO"))
            if r < cfg.rounds and cfg.rest_sec > 0:
                segs.append(Segment(REST, float(cfg.rest_sec), r, "DESCANSO"))
    elif cfg.mode == EMOM:
        for r in range(1, cfg.rounds + 1):
            segs.append(Segment(WORK, float(cfg.work_sec), r, f"MINUTO {r}"))
    elif cfg.mode == AMRAP:
        segs.append(Segment(WORK, float(cfg.total_sec), 1, "CONTRA O RELÓGIO"))
    else:
        raise ValueError(f"modo desconhecido: {cfg.mode}")
    return segs


def _make_clock() -> Callable[[], float]:
    boottime = getattr(time, "CLOCK_BOOTTIME", None)
    if boottime is not None:
        try:
            time.clock_gettime(boottime)
            return lambda: time.clock_gettime(boottime)
        except OSError:
            pass
    return time.monotonic


default_clock = _make_clock()


class TimerEngine:
    def __init__(self, cfg: TimerConfig | None = None, clock: Callable[[], float] = default_clock):
        self._clock = clock
        self.configure(cfg or DEFAULT_CONFIGS[STOPWATCH])

    # ---------- controle ----------

    def configure(self, cfg: TimerConfig) -> None:
        self.cfg = cfg
        self.segments = build_segments(cfg)
        self.reset()

    def reset(self) -> None:
        self._accumulated = 0.0  # tempo corrido antes da última pausa
        self._started_at: float | None = None
        self.laps: list[float] = []
        self.amrap_rounds = 0
        # Ajustes manuais (+15s/+1min) por índice de fase.
        self._extra: dict[int, float] = {}

    @property
    def running(self) -> bool:
        return self._started_at is not None

    def start(self) -> None:
        if not self.running and not self.finished:
            self._started_at = self._clock()

    def pause(self) -> None:
        if self.running:
            self._accumulated += self._clock() - self._started_at
            self._started_at = None

    def toggle(self) -> None:
        self.pause() if self.running else self.start()

    def elapsed(self) -> float:
        extra = self._clock() - self._started_at if self.running else 0.0
        return self._accumulated + extra

    def add_time(self, seconds: float) -> None:
        """Estende (ou encurta, se negativo) a fase atual. Usado nos botões +1/+15."""
        if self.cfg.mode == STOPWATCH:
            return
        idx, _, remaining = self._locate(self.elapsed())
        if idx >= len(self.segments):
            # Já terminou: reabre a última fase com o tempo adicionado.
            idx = len(self.segments) - 1
            remaining = 0.0
        delta = max(seconds, -remaining)
        self._extra[idx] = self._extra.get(idx, 0.0) + delta

    def lap(self) -> None:
        if self.cfg.mode == STOPWATCH and self.elapsed() > 0:
            self.laps.append(self.elapsed())

    def count_round(self) -> None:
        if self.cfg.mode == AMRAP and not self.finished:
            self.amrap_rounds += 1

    # ---------- estado ----------

    def _duration(self, idx: int) -> float:
        return self.segments[idx].duration + self._extra.get(idx, 0.0)

    def total_duration(self) -> float:
        return sum(self._duration(i) for i in range(len(self.segments)))

    def _locate(self, elapsed: float) -> tuple[int, float, float]:
        """Retorna (índice da fase, elapsed na fase, restante na fase)."""
        t = elapsed
        for i in range(len(self.segments)):
            d = self._duration(i)
            if t < d:
                return i, t, d - t
            t -= d
        return len(self.segments), 0.0, 0.0

    def remaining_total(self) -> float:
        """Tempo até o fim do último segmento (0 no cronômetro geral)."""
        if self.cfg.mode == STOPWATCH:
            return 0.0
        return max(0.0, self.total_duration() - self.elapsed())

    @property
    def finished(self) -> bool:
        if self.cfg.mode == STOPWATCH:
            return False
        return self.elapsed() >= self.total_duration()

    def snapshot(self) -> Snapshot:
        el = self.elapsed()
        if self.cfg.mode == STOPWATCH:
            return Snapshot(
                mode=STOPWATCH,
                running=self.running,
                finished=False,
                elapsed=el,
                segment_index=0,
                segment=None,
                segment_elapsed=el,
                segment_remaining=el,
                round=0,
                total_rounds=0,
                progress=(el % 60) / 60,
                laps=list(self.laps),
            )

        total = self.total_duration()
        if el >= total:
            # Fim: congela o relógio para não ficar contando depois do alarme.
            if self.running:
                self._accumulated = total
                self._started_at = None
            el = total
        idx, seg_el, seg_rem = self._locate(el)
        finished = idx >= len(self.segments)
        seg = None if finished else self.segments[idx]
        dur = self._duration(idx) if not finished else 1.0
        total_rounds = max((s.round for s in self.segments), default=0)
        return Snapshot(
            mode=self.cfg.mode,
            running=self.running,
            finished=finished,
            elapsed=el,
            segment_index=idx,
            segment=seg,
            segment_elapsed=seg_el,
            segment_remaining=seg_rem,
            round=seg.round if seg else total_rounds,
            total_rounds=total_rounds,
            progress=1.0 if finished else (seg_rem / dur if dur > 0 else 0.0),
            amrap_rounds=self.amrap_rounds,
        )


def format_time(seconds: float) -> tuple[str, str, str]:
    """Divide em (mm, ss, mmm) para o display grande."""
    seconds = max(0.0, seconds)
    total_ms = int(seconds * 1000)
    m, rem = divmod(total_ms, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{m:02d}", f"{s:02d}", f"{ms:03d}"


def format_short(seconds: float) -> str:
    m, s, _ = format_time(seconds)
    return f"{m}:{s}"
