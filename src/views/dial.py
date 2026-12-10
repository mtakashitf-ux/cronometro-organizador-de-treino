"""Mostrador do cronômetro: escala 0-60, dois ponteiros, anel de progresso e botões.

- Ponteiro pequeno (branco, com pegador) = segundos: 1 volta = 1 minuto.
- Ponteiro grande (laranja) = minutos: 1 volta = 1 hora.
- Os ponteiros andam com o tempo e, quando `can_drag()` é verdadeiro, podem ser
  arrastados para ajustar o tempo (com o corretor de 15 s de dial_math).
"""

import math
from typing import Callable

import flet as ft
import flet.canvas as cv

import theme
from dial_math import MINUTES_HAND, SECONDS_HAND, HandDrag, angle_at, hand_angles

BASE = 360  # diâmetro de referência do mostrador (dp)
TICK_COLOR = "#8A8480"
NUMBER_COLOR = "#BDB7B2"
SECONDS_HAND_COLOR = "#E0E0E0"


class TimerDial(ft.Container):
    def __init__(
        self,
        on_play: Callable,
        on_left: Callable,
        on_right: Callable,
        can_drag: Callable[[], bool],
        current_seconds: Callable[[], float],
        on_drag: Callable[[int], None],
        on_drag_end: Callable[[int], None],
    ):
        super().__init__()
        self._on_play = on_play
        self._on_left = on_left
        self._on_right = on_right
        self._can_drag = can_drag
        self._current_seconds = current_seconds
        self._on_drag = on_drag
        self._on_drag_end = on_drag_end
        self._drag: HandDrag | None = None
        self._seconds = 0.0
        self.k = 1.0
        # Estado visual preservado entre reconstruções (mudança de escala).
        self._ring_value, self._ring_color = 1.0, theme.ACCENT
        self._play_icon = ft.Icons.PLAY_ARROW_ROUNDED
        self._side = [(True, "+1", 18), (True, "+15", 18)]
        self.layout(1.0)

    # ---------- geometria ----------

    def _g(self) -> dict:
        k = self.k
        d = BASE * k
        c = d / 2
        return {
            "d": d,
            "c": c,
            "num_r": c - 14 * k,
            "tick_out": c - 32 * k,
            "tick_major": c - 46 * k,
            "tick_minor": c - 40 * k,
            "ring": 196 * k,
            "play": 140 * k,
            "hand_base": 98 * k,
            "min_tip": c - 34 * k,
            "sec_tip": 136 * k,
            "knob_r": 116 * k,
            "knob": 26 * k,
            "side": 52 * k,
            "side_r": c - 26 * k,
        }

    # ---------- construção ----------

    def layout(self, k: float) -> None:
        """(Re)constrói todos os elementos na escala k."""
        self.k = k
        g = self._g()
        d, c = g["d"], g["c"]
        self.width = self.height = d

        face = cv.Canvas(width=d, height=d, shapes=self._face_shapes(g))

        self.min_hand = self._hand(g, g["min_tip"], 5 * k, theme.ACCENT, base_w=16 * k)
        self.sec_hand = self._hand(g, g["sec_tip"], 4 * k, SECONDS_HAND_COLOR, knob=True)
        ring_d = g["ring"]
        self.ring = ft.ProgressRing(
            value=self._ring_value,
            width=ring_d,
            height=ring_d,
            stroke_width=13 * k,
            stroke_align=-1,
            color=self._ring_color,
            bgcolor=theme.SURFACE_ALT,
            stroke_cap=ft.StrokeCap.ROUND,
        )
        self.play_icon = ft.Icon(self._play_icon, size=72 * k, color=theme.TEXT)
        play_d = g["play"]
        play_btn = ft.Container(
            content=self.play_icon,
            width=play_d,
            height=play_d,
            border_radius=play_d / 2,
            bgcolor=theme.SURFACE,
            alignment=ft.Alignment.CENTER,
            on_click=self._on_play,
            ink=True,
        )
        side = g["side"]
        self.left_btn = self._side_button(side, ft.Colors.WHITE, ft.Colors.BLACK, self._on_left, self._side[0])
        self.right_btn = self._side_button(side, theme.ACCENT, ft.Colors.WHITE, self._on_right, self._side[1])
        side_top = c - side / 2

        bg_d = ring_d + 18 * k
        # Tudo que fica dentro do detector de arraste: as caixas são retangulares,
        # então anel e play precisam estar aqui dentro para não bloquear o arraste
        # perto dos cantos. O toque simples no play continua indo para o botão.
        dial_layer = ft.GestureDetector(
            content=ft.Stack(
                [
                    face,
                    ft.Container(
                        width=bg_d, height=bg_d, border_radius=bg_d / 2, bgcolor="#1A1715",
                        left=c - bg_d / 2, top=c - bg_d / 2,
                    ),
                    ft.Container(self.ring, width=ring_d, height=ring_d, left=c - ring_d / 2, top=c - ring_d / 2),
                    ft.Container(play_btn, left=c - play_d / 2, top=c - play_d / 2),
                    # Ponteiros por último: ficam desenhados por cima do círculo e do anel.
                    # TransparentPointer deixa o toque passar para o play que está embaixo.
                    ft.TransparentPointer(self.min_hand, left=0, top=0),
                    ft.TransparentPointer(self.sec_hand, left=0, top=0),
                ],
                width=d,
                height=d,
            ),
            on_pan_start=self._pan_start,
            on_pan_update=self._pan_update,
            on_pan_end=self._pan_end,
            drag_interval=20,
        )
        self.content = ft.Stack(
            width=d,
            height=d,
            controls=[
                dial_layer,
                ft.Container(self.left_btn, left=c - g["side_r"] - side / 2, top=side_top),
                ft.Container(self.right_btn, left=c + g["side_r"] - side / 2, top=side_top),
            ],
        )
        self.set_time(self._seconds)

    def _face_shapes(self, g: dict) -> list:
        c, k = g["c"], self.k
        shapes = []
        for i in range(60):
            a = math.radians(i * 6)
            sx, sy = math.sin(a), -math.cos(a)
            major = i % 5 == 0
            r_in = g["tick_major"] if major else g["tick_minor"]
            shapes.append(
                cv.Line(
                    c + sx * r_in,
                    c + sy * r_in,
                    c + sx * g["tick_out"],
                    c + sy * g["tick_out"],
                    paint=ft.Paint(
                        color=TICK_COLOR if major else ft.Colors.with_opacity(0.55, TICK_COLOR),
                        stroke_width=(3 if major else 1.4) * k,
                        stroke_cap=ft.StrokeCap.ROUND,
                    ),
                )
            )
            # 15 e 45 ficam sob os botões laterais.
            if major and i not in (15, 45):
                label = "60" if i == 0 else str(i)
                shapes.append(
                    cv.Text(
                        c + sx * g["num_r"],
                        c + sy * g["num_r"],
                        label,
                        style=ft.TextStyle(size=15 * k, color=NUMBER_COLOR, weight=ft.FontWeight.W_300),
                        alignment=ft.Alignment.CENTER,
                    )
                )
        return shapes

    def _hand(self, g: dict, tip_r: float, width: float, color: str, base_w: float = 0, knob: bool = False):
        """Ponteiro desenhado apontando para as 12h numa caixa do tamanho do mostrador; gira pelo centro."""
        d, c = g["d"], g["c"]
        base_r = g["hand_base"]
        parts = [
            ft.Container(
                left=c - width / 2,
                top=c - tip_r,
                width=width,
                height=tip_r - base_r,
                bgcolor=color,
                border_radius=width / 2,
            )
        ]
        if base_w:
            h = 18 * self.k
            parts.append(
                ft.Container(
                    left=c - base_w / 2,
                    top=c - base_r - h,
                    width=base_w,
                    height=h + 4 * self.k,
                    bgcolor=color,
                    border_radius=ft.BorderRadius.only(top_left=base_w / 2, top_right=base_w / 2),
                )
            )
        if knob:
            kd = g["knob"]
            parts.append(
                ft.Container(
                    left=c - kd / 2,
                    top=c - g["knob_r"] - kd / 2,
                    width=kd,
                    height=kd,
                    border_radius=kd / 2,
                    bgcolor="#BDBDBD",
                    border=ft.Border.all(4 * self.k, SECONDS_HAND_COLOR),
                )
            )
        return ft.Container(
            content=ft.Stack(parts, width=d, height=d),
            width=d,
            height=d,
        )

    def _side_button(self, size, bg, fg, handler, state) -> ft.Container:
        visible, label, font = state
        return ft.Container(
            content=ft.Text(label, size=font * self.k, weight=ft.FontWeight.W_700, color=fg),
            width=size,
            height=size,
            border_radius=size / 2,
            bgcolor=bg,
            alignment=ft.Alignment.CENTER,
            on_click=handler,
            ink=True,
            visible=visible,
        )

    # ---------- estado ----------

    def set_side(self, idx: int, label: str | None) -> None:
        font = 14 if label == "Volta" else 18
        self._side[idx] = (label is not None, label or "", font)
        btn = (self.left_btn, self.right_btn)[idx]
        btn.visible = label is not None
        btn.content.value = label or ""
        btn.content.size = font * self.k

    def set_ring(self, value: float, color: str) -> None:
        self._ring_value, self._ring_color = value, color
        self.ring.value, self.ring.color = value, color

    def set_playing(self, playing: bool) -> None:
        self._play_icon = ft.Icons.PAUSE_ROUNDED if playing else ft.Icons.PLAY_ARROW_ROUNDED
        self.play_icon.icon = self._play_icon

    def set_time(self, seconds: float) -> None:
        self._seconds = seconds
        sec_a, min_a = hand_angles(seconds)
        self.sec_hand.rotate = ft.Rotate(math.radians(sec_a), alignment=ft.Alignment.CENTER)
        self.min_hand.rotate = ft.Rotate(math.radians(min_a), alignment=ft.Alignment.CENTER)

    def set_draggable(self, enabled: bool) -> None:
        # Pegador do ponteiro de segundos some quando não dá para arrastar.
        self.sec_hand.opacity = 1.0 if enabled else 0.75

    # ---------- arraste ----------

    def _pick_hand(self, x: float, y: float) -> str | None:
        g = self._g()
        c = g["c"]
        dist = math.hypot(x - c, y - c)
        if dist < g["play"] / 2:
            return None  # centro: é o botão play
        sec_a, min_a = (math.radians(a) for a in hand_angles(self._seconds))
        knob = (c + math.sin(sec_a) * g["knob_r"], c - math.cos(sec_a) * g["knob_r"])
        tip = (c + math.sin(min_a) * (g["min_tip"] - 8 * self.k), c - math.cos(min_a) * (g["min_tip"] - 8 * self.k))
        d_sec = math.hypot(x - knob[0], y - knob[1])
        d_min = math.hypot(x - tip[0], y - tip[1])
        return SECONDS_HAND if d_sec <= d_min else MINUTES_HAND

    def _pan_start(self, e: ft.DragStartEvent) -> None:
        if not self._can_drag():
            self._drag = None
            return
        x, y = e.local_position.x, e.local_position.y
        hand = self._pick_hand(x, y)
        if hand is None:
            self._drag = None
            return
        c = self._g()["c"]
        self._drag = HandDrag(hand, self._current_seconds(), angle_at(x, y, c, c))

    def _pan_update(self, e: ft.DragUpdateEvent) -> None:
        if self._drag is None:
            return
        c = self._g()["c"]
        value = self._drag.move(angle_at(e.local_position.x, e.local_position.y, c, c))
        self._on_drag(value)

    def _pan_end(self, e) -> None:
        if self._drag is None:
            return
        value = self._drag.move(self._drag._last_angle)
        self._drag = None
        self._on_drag_end(value)
