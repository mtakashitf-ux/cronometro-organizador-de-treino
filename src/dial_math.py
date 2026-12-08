"""Matemática do mostrador com ponteiros (sem UI, testável).

Ponteiro pequeno = segundos: 1 volta (360°) = 1 minuto.
Ponteiro grande = minutos: 1 volta (360°) = 1 hora.
Ângulos em graus, sentido horário, 0° = 12 horas.
"""

import math

SECONDS_HAND = "seconds"
MINUTES_HAND = "minutes"

SECONDS_PER_DEGREE = {SECONDS_HAND: 60 / 360, MINUTES_HAND: 3600 / 360}
MAX_SECONDS = 99 * 60 + 59  # display mostra minutos com 2 dígitos
SNAP_STEP = 15  # corretor de 15 s
SNAP_RANGE = 3  # ímã leve: só puxa quando está a até 3 s de um múltiplo de 15


def angle_at(x: float, y: float, cx: float, cy: float) -> float:
    """Ângulo do ponto (x, y) em relação ao centro, 0..360, horário a partir das 12h."""
    return math.degrees(math.atan2(x - cx, -(y - cy))) % 360


def angle_delta(prev: float, now: float) -> float:
    """Menor diferença angular com sinal (-180, 180]: atravessar o 12 não dá salto."""
    d = (now - prev) % 360
    return d - 360 if d > 180 else d


def hand_angles(seconds: float) -> tuple[float, float]:
    """(ângulo do ponteiro de segundos, ângulo do ponteiro de minutos)."""
    seconds = max(0.0, seconds)
    return (seconds % 60) * 6, (seconds % 3600) / 10


def snap_seconds(raw: float, hand: str) -> int:
    """Arredonda o valor arrastado aplicando o corretor de 15 s.

    Ponteiro de minutos: sempre em passos de 15 s (1° = 10 s, sem precisão fina).
    Ponteiro de segundos: precisão de 1 s, puxado para o múltiplo de 15 mais
    próximo quando estiver a até SNAP_RANGE segundos dele.
    """
    raw = max(0.0, min(float(MAX_SECONDS), raw))
    if hand == MINUTES_HAND:
        value = round(raw / SNAP_STEP) * SNAP_STEP
    else:
        value = round(raw)
        nearest = round(value / SNAP_STEP) * SNAP_STEP
        if abs(value - nearest) <= SNAP_RANGE:
            value = nearest
    return int(max(0, min(MAX_SECONDS, value)))


class HandDrag:
    """Acumula o arraste de um ponteiro, contando voltas completas."""

    def __init__(self, hand: str, start_seconds: float, start_angle: float):
        self.hand = hand
        self.raw = float(start_seconds)
        self._last_angle = start_angle

    def move(self, angle: float) -> int:
        self.raw += angle_delta(self._last_angle, angle) * SECONDS_PER_DEGREE[self.hand]
        self.raw = max(0.0, min(float(MAX_SECONDS), self.raw))
        self._last_angle = angle
        return snap_seconds(self.raw, self.hand)
