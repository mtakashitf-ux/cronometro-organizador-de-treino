"""Tela do cronômetro: Geral, Descanso, Tabata, EMOM e AMRAP.

O loop de atualização roda em uma task asyncio (page.run_task), então a
interface continua livre e o tempo segue correndo em outras abas.
"""

import asyncio
import json
import math

import flet as ft

import theme
from alert_service import AlertService
from database import Database
from models import TimerConfig
from timer_service import (
    AMRAP,
    COUNTDOWN,
    DEFAULT_CONFIGS,
    EMOM,
    MODES,
    PREP,
    REST,
    STOPWATCH,
    TABATA,
    WORK,
    Snapshot,
    TimerEngine,
    format_short,
    format_time,
)

TICK_SEC = 0.05
PHASE_COLORS = {PREP: theme.WARNING, WORK: theme.ACCENT, REST: theme.REST}
REST_PRESETS = [30, 60, 90, 120, 180]
RING_SIZE = 250
DIAL_W = 360
PLAY_SIZE = 170
SIDE_SIZE = 60


class TimerView(ft.Column):
    def __init__(self, db: Database, alerts: AlertService):
        super().__init__(expand=True, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.db = db
        self.alerts = alerts
        self.engine = TimerEngine()
        self._loop_active = False
        self._last_segment = -1
        self._last_whole = None
        self._build()
        self.alerts.sound_enabled = self.db.get_setting("sound", "1") == "1"
        self._sync_sound_icon()
        self._select_mode(self.db.get_setting("timer_last_mode", COUNTDOWN), save=False)

    # ---------- configuração persistida ----------

    def _load_cfg(self, mode: str) -> TimerConfig:
        raw = self.db.get_setting(f"timer_cfg_{mode}")
        if raw:
            try:
                return TimerConfig.from_dict(json.loads(raw))
            except (ValueError, TypeError):
                pass
        return TimerConfig.from_dict(DEFAULT_CONFIGS[mode].to_dict())

    def _save_cfg(self, cfg: TimerConfig) -> None:
        self.db.set_setting(f"timer_cfg_{cfg.mode}", json.dumps(cfg.to_dict()))

    # ---------- construção da UI ----------

    def _build(self) -> None:
        self.sound_btn = ft.IconButton(icon=ft.Icons.VOLUME_UP, icon_color=theme.TEXT, on_click=self._toggle_sound)

        top = ft.Container(
            padding=ft.Padding.only(left=20, right=8, top=12),
            content=ft.Row(
                [ft.Text("Cronômetro", size=24, weight=ft.FontWeight.W_600, color=theme.TEXT), self.sound_btn],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
        )

        self.mode_chips: dict[str, ft.Container] = {}
        for mode, label in MODES.items():
            self.mode_chips[mode] = ft.Container(
                content=ft.Text(label, weight=ft.FontWeight.W_600),
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                border_radius=20,
                data=mode,
                on_click=self._on_mode_click,
            )
        chips_row = ft.Row(list(self.mode_chips.values()), scroll=ft.ScrollMode.AUTO, spacing=8)

        self.phase_text = ft.Text("", size=16, weight=ft.FontWeight.W_700)
        self.round_text = ft.Text("", size=16, color=theme.TEXT_MUTED)

        self.mm_text = ft.Text("00", size=60, weight=ft.FontWeight.W_200, color=theme.TEXT)
        self.ss_text = ft.Text("00", size=88, weight=ft.FontWeight.W_500, color=theme.ACCENT)
        self.ms_text = ft.Text(".000", size=36, weight=ft.FontWeight.W_500, color=theme.ACCENT)
        # Larguras fixas evitam que os dígitos "pulem" a cada atualização.
        time_row = ft.Row(
            [
                ft.Container(self.mm_text, width=78, alignment=ft.Alignment.BOTTOM_RIGHT),
                ft.Text(":", size=60, weight=ft.FontWeight.W_200, color=theme.TEXT),
                ft.Container(self.ss_text, width=110, alignment=ft.Alignment.BOTTOM_CENTER),
                ft.Container(
                    self.ms_text, width=88, alignment=ft.Alignment.BOTTOM_LEFT, padding=ft.Padding.only(bottom=14)
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.END,
            spacing=0,
        )
        self.sub_text = ft.Text("", size=16, color=theme.TEXT_MUTED, text_align=ft.TextAlign.CENTER)

        # Dial: anel de progresso + botão play central + botões laterais.
        self.ring = ft.ProgressRing(
            value=1.0,
            width=RING_SIZE,
            height=RING_SIZE,
            stroke_width=16,
            color=theme.ACCENT,
            bgcolor=theme.SURFACE_ALT,
            stroke_cap=ft.StrokeCap.ROUND,
        )
        self.play_icon = ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, size=88, color=theme.TEXT)
        play_btn = ft.Container(
            content=self.play_icon,
            width=PLAY_SIZE,
            height=PLAY_SIZE,
            border_radius=PLAY_SIZE / 2,
            bgcolor=theme.SURFACE,
            alignment=ft.Alignment.CENTER,
            on_click=self._on_play,
            ink=True,
        )
        self.left_btn = self._side_button(ft.Colors.WHITE, ft.Colors.BLACK, self._on_left)
        self.right_btn = self._side_button(theme.ACCENT, ft.Colors.WHITE, self._on_right)
        dial = ft.Stack(
            width=DIAL_W,
            height=RING_SIZE,
            controls=[
                ft.Container(self.ring, left=(DIAL_W - RING_SIZE) / 2, top=0),
                ft.Container(play_btn, left=(DIAL_W - PLAY_SIZE) / 2, top=(RING_SIZE - PLAY_SIZE) / 2),
                ft.Container(self.left_btn, left=0, top=(RING_SIZE - SIDE_SIZE) / 2),
                ft.Container(self.right_btn, right=0, top=(RING_SIZE - SIDE_SIZE) / 2),
            ],
        )

        self.presets_row = ft.Row(
            [
                ft.Container(
                    content=ft.Text(format_short(s) if s >= 60 else f"{s}s", color=theme.TEXT),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                    border_radius=16,
                    bgcolor=theme.SURFACE_ALT,
                    data=s,
                    on_click=self._on_preset,
                )
                for s in REST_PRESETS
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=6,
        )

        self.edit_btn = ft.Container(
            content=ft.Icon(ft.Icons.EDIT, color=ft.Colors.WHITE, size=30),
            width=96,
            height=64,
            bgcolor=theme.ACCENT,
            border_radius=ft.BorderRadius.only(top_right=28),
            alignment=ft.Alignment.CENTER,
            on_click=self._open_editor,
            ink=True,
        )
        reset_btn = ft.Container(
            content=ft.Icon(ft.Icons.REPLAY, color=ft.Colors.WHITE, size=30),
            width=96,
            height=64,
            bgcolor=theme.SURFACE_ALT,
            border_radius=ft.BorderRadius.only(top_left=28),
            alignment=ft.Alignment.CENTER,
            on_click=self._on_reset,
            ink=True,
        )

        self.root = ft.Container(
            expand=True,
            bgcolor=theme.BG,
            animate=ft.Animation(250, ft.AnimationCurve.EASE_OUT),
            content=ft.Column(
                [
                    top,
                    ft.Container(chips_row, padding=ft.Padding.symmetric(horizontal=16)),
                    ft.Container(height=8),
                    ft.Row([self.phase_text, self.round_text], alignment=ft.MainAxisAlignment.CENTER, spacing=12),
                    time_row,
                    self.sub_text,
                    ft.Container(height=12),
                    ft.Row([dial], alignment=ft.MainAxisAlignment.CENTER),
                    ft.Container(height=12),
                    self.presets_row,
                    ft.Container(expand=True),
                    ft.Row([self.edit_btn, reset_btn], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        self.controls = [self.root]

    def _side_button(self, bg: str, fg: str, handler) -> ft.Container:
        return ft.Container(
            content=ft.Text("", size=18, weight=ft.FontWeight.W_700, color=fg),
            width=SIDE_SIZE,
            height=SIDE_SIZE,
            border_radius=SIDE_SIZE / 2,
            bgcolor=bg,
            alignment=ft.Alignment.CENTER,
            on_click=handler,
            ink=True,
        )

    # ---------- modo ----------

    def _select_mode(self, mode: str, save: bool = True) -> None:
        if mode not in MODES:
            mode = COUNTDOWN
        self.mode = mode
        self.engine.configure(self._load_cfg(mode))
        self._last_segment = -1
        self._last_whole = None
        if save:
            self.db.set_setting("timer_last_mode", mode)
        for m, chip in self.mode_chips.items():
            selected = m == mode
            chip.bgcolor = theme.ACCENT if selected else theme.SURFACE_ALT
            chip.content.color = ft.Colors.WHITE if selected else theme.TEXT_MUTED

        side = {
            STOPWATCH: (None, "Volta"),
            COUNTDOWN: ("+1", "+15"),
            TABATA: (None, None),
            EMOM: (None, None),
            AMRAP: (None, "+1"),
        }[mode]
        for btn, label in zip((self.left_btn, self.right_btn), side):
            btn.visible = label is not None
            btn.content.value = label or ""
            btn.content.size = 14 if label == "Volta" else 18
        self.presets_row.visible = mode == COUNTDOWN
        self.edit_btn.opacity = 0.35 if mode == STOPWATCH else 1.0
        self._render(self.engine.snapshot())

    def _set_chips_enabled(self, enabled: bool) -> None:
        for chip in self.mode_chips.values():
            chip.disabled = not enabled
            chip.opacity = 1.0 if enabled else 0.5

    # ---------- render ----------

    def _render(self, s: Snapshot) -> None:
        mm, ss, ms = format_time(s.display_seconds)
        self.mm_text.value, self.ss_text.value, self.ms_text.value = mm, ss, f".{ms}"

        if s.mode == STOPWATCH:
            color = theme.ACCENT
            self.phase_text.value = "CRONÔMETRO"
            self.round_text.value = f"VOLTA {len(s.laps) + 1}" if s.laps else ""
            if s.laps:
                last = s.laps[-1] - (s.laps[-2] if len(s.laps) > 1 else 0)
                self.sub_text.value = f"Última volta {format_short(last)} · {len(s.laps)} voltas"
            else:
                self.sub_text.value = "Toque em Volta para marcar parciais"
        elif s.finished:
            color = theme.ACCENT
            self.phase_text.value = "FIM"
            self.round_text.value = ""
            self.sub_text.value = f"{s.amrap_rounds} rounds" if s.mode == AMRAP else "Bom trabalho"
        else:
            seg = s.segment
            color = PHASE_COLORS.get(seg.kind, theme.ACCENT)
            self.phase_text.value = seg.label
            self.round_text.value = f"ROUND {s.round}/{s.total_rounds}" if s.mode in (TABATA, EMOM) and s.round else ""
            if s.mode == AMRAP:
                self.sub_text.value = f"Rounds: {s.amrap_rounds} · toque em +1 a cada round"
            elif s.mode in (TABATA, EMOM):
                self.sub_text.value = f"Total restante {format_short(self.engine.total_duration() - s.elapsed)}"
            else:
                self.sub_text.value = "+1 soma 1 min · +15 soma 15 s"

        self.phase_text.color = color
        self.ss_text.color = color
        self.ms_text.color = color
        self.ring.color = color
        self.ring.value = max(0.0, min(1.0, s.progress))
        self.play_icon.icon = ft.Icons.PAUSE_ROUNDED if s.running else ft.Icons.PLAY_ARROW_ROUNDED
        self._set_chips_enabled(not s.running)

    def _safe_update(self) -> None:
        try:
            self.update()
        except Exception:
            # A view pode estar fora da árvore por um instante (ex.: app em segundo plano).
            pass

    async def _flash(self, color: str) -> None:
        self.root.bgcolor = ft.Colors.with_opacity(0.35, color)
        self._safe_update()
        await asyncio.sleep(0.3)
        self.root.bgcolor = theme.BG
        self._safe_update()

    # ---------- loop assíncrono ----------

    async def _loop(self) -> None:
        if self._loop_active:
            return
        self._loop_active = True
        await self.alerts.keep_screen_on(True)
        try:
            while self.engine.running:
                s = self.engine.snapshot()
                self._render(s)
                self._safe_update()
                await self._check_alerts(s)
                if s.finished:
                    break
                await asyncio.sleep(TICK_SEC)
        finally:
            self._loop_active = False
            await self.alerts.keep_screen_on(False)
            self._render(self.engine.snapshot())
            self._safe_update()

    async def _check_alerts(self, s: Snapshot) -> None:
        if s.mode == STOPWATCH:
            return
        end_idx = len(self.engine.segments)
        if s.finished:
            if self._last_segment != end_idx:
                self._last_segment = end_idx
                await self.alerts.finish()
                await self._flash(theme.ACCENT)
            return
        if self._last_segment not in (-1, s.segment_index):
            await self.alerts.phase_change()
            await self._flash(PHASE_COLORS.get(s.segment.kind, theme.ACCENT))
        self._last_segment = s.segment_index
        whole = math.ceil(s.segment_remaining)
        if whole != self._last_whole and whole in (1, 2, 3) and s.segment_elapsed > 0.2:
            await self.alerts.tick()
        self._last_whole = whole

    def _start(self) -> None:
        self.engine.start()
        if self.engine.running:
            self.page.run_task(self._loop)

    # ---------- handlers ----------

    def _on_mode_click(self, e: ft.Event[ft.Container]) -> None:
        if self.engine.running:
            return
        self._select_mode(e.control.data)
        self.update()

    def _on_play(self, e) -> None:
        if self.engine.running:
            self.engine.pause()
        else:
            if self.engine.finished:
                self.engine.reset()
                self._last_segment = -1
            self._start()
        self._render(self.engine.snapshot())
        self.update()

    def _on_reset(self, e) -> None:
        self.engine.reset()
        self._last_segment = -1
        self._last_whole = None
        self._render(self.engine.snapshot())
        self.update()

    def _on_left(self, e) -> None:
        if self.mode == COUNTDOWN:
            self._extend(60)

    def _on_right(self, e) -> None:
        if self.mode == COUNTDOWN:
            self._extend(15)
            return
        if self.mode == STOPWATCH:
            self.engine.lap()
        elif self.mode == AMRAP:
            self.engine.count_round()
        self._render(self.engine.snapshot())
        self.update()

    def _extend(self, seconds: int) -> None:
        was_finished = self.engine.finished
        self.engine.add_time(seconds)
        if was_finished:
            self._last_segment = -1
            self._start()
        self._render(self.engine.snapshot())
        self.update()

    def _on_preset(self, e: ft.Event[ft.Container]) -> None:
        if self.engine.running:
            return
        cfg = self._load_cfg(COUNTDOWN)
        cfg.total_sec = int(e.control.data)
        self._save_cfg(cfg)
        self.engine.configure(cfg)
        self._last_segment = -1
        self._last_whole = None
        self._start()  # preset já dispara o descanso: menos toques entre séries
        self._render(self.engine.snapshot())
        self.update()

    def start_rest(self, seconds: int) -> None:
        """Chamado pela ficha de treino: inicia o descanso do exercício sem alterar o padrão salvo."""
        self.engine.pause()
        self._select_mode(COUNTDOWN)
        self.engine.configure(TimerConfig(mode=COUNTDOWN, total_sec=max(5, int(seconds))))
        self._last_segment = -1
        self._last_whole = None
        self._start()
        self._render(self.engine.snapshot())

    def _toggle_sound(self, e) -> None:
        self.alerts.sound_enabled = not self.alerts.sound_enabled
        self.db.set_setting("sound", "1" if self.alerts.sound_enabled else "0")
        self._sync_sound_icon()
        self.update()

    def _sync_sound_icon(self) -> None:
        self.sound_btn.icon = ft.Icons.VOLUME_UP if self.alerts.sound_enabled else ft.Icons.VOLUME_OFF
        self.sound_btn.visible = self.alerts.has_sound

    # ---------- editor de configuração ----------

    def _open_editor(self, e) -> None:
        if self.mode == STOPWATCH or self.engine.running:
            return
        cfg = self._load_cfg(self.mode)

        def num_field(label: str, value: int, suffix: str) -> ft.TextField:
            return ft.TextField(
                label=label,
                value=str(value),
                suffix=suffix,
                keyboard_type=ft.KeyboardType.NUMBER,
                input_filter=ft.NumbersOnlyInputFilter(),
                width=130,
            )

        fields: dict[str, ft.TextField] = {}
        if self.mode == COUNTDOWN:
            fields["min"] = num_field("Minutos", cfg.total_sec // 60, "min")
            fields["sec"] = num_field("Segundos", cfg.total_sec % 60, "s")
        elif self.mode == TABATA:
            fields["work_sec"] = num_field("Trabalho", cfg.work_sec, "s")
            fields["rest_sec"] = num_field("Descanso", cfg.rest_sec, "s")
            fields["rounds"] = num_field("Rounds", cfg.rounds, "")
            fields["prep_sec"] = num_field("Preparação", cfg.prep_sec, "s")
        elif self.mode == EMOM:
            fields["work_sec"] = num_field("Intervalo", cfg.work_sec, "s")
            fields["rounds"] = num_field("Rounds", cfg.rounds, "")
            fields["prep_sec"] = num_field("Preparação", cfg.prep_sec, "s")
        elif self.mode == AMRAP:
            fields["min"] = num_field("Duração", cfg.total_sec // 60, "min")
            fields["prep_sec"] = num_field("Preparação", cfg.prep_sec, "s")

        def as_int(name: str, minimum: int, maximum: int) -> int:
            try:
                v = int(fields[name].value or 0)
            except ValueError:
                v = minimum
            return max(minimum, min(maximum, v))

        def save(_):
            if self.mode == COUNTDOWN:
                cfg.total_sec = max(5, as_int("min", 0, 99) * 60 + as_int("sec", 0, 59))
            elif self.mode == AMRAP:
                cfg.total_sec = as_int("min", 1, 99) * 60
            for key in ("work_sec", "rest_sec", "rounds", "prep_sec"):
                if key in fields:
                    lo = 0 if key in ("rest_sec", "prep_sec") else 1
                    setattr(cfg, key, as_int(key, lo, 999))
            self._save_cfg(cfg)
            self.page.pop_dialog()
            self._select_mode(self.mode)
            self.update()

        dialog = ft.AlertDialog(
            title=ft.Text(f"Configurar {MODES[self.mode]}"),
            content=ft.Row(list(fields.values()), wrap=True, spacing=12, run_spacing=12, width=300),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.page.pop_dialog()),
                ft.FilledButton("Salvar", on_click=save),
            ],
        )
        self.page.show_dialog(dialog)
