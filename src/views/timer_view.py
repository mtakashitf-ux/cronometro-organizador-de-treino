"""Tela do cronômetro: Geral, Descanso, Tabata, EMOM e AMRAP.

O loop de atualização roda em uma task asyncio (page.run_task), então a
interface continua livre e o tempo segue correndo em outras abas.
Com o app minimizado, o BackgroundNotifier mantém o processo vivo (foreground
service) e agenda o alarme de fim no sistema para tocar com a tela desligada.
"""

import asyncio
import json
import math

import flet as ft

import theme
from alert_service import AlertService
from database import Database
from models import TimerConfig
from notification_service import BackgroundNotifier, build_running_info
from views.dial import BASE, TimerDial
from timer_service import (
    AMRAP,
    COUNTDOWN,
    DEFAULT_CONFIGS,
    EMOM,
    MODE_HELP,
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
DIAL_W = BASE
# Altura aproximada de tudo que não é o mostrador nem o tempo (cabeçalho,
# chips, textos, atalhos, botões de baixo), usada para caber em telas baixas.
FIXED_H = 330
# Tamanhos base do display (largura de referência ~412 dp).
MM_SIZE, SS_SIZE, MS_SIZE = 60, 88, 36
# Largura que "00:00.000" ocupa no tamanho base, com folga para fonte do
# sistema ampliada (acessibilidade do Android, até ~130%).
TIME_BASE_W = 345
UNLOCK_THRESHOLD = 92  # % do slider para desbloquear o alarme


class TimerView(ft.Column):
    def __init__(self, db: Database, alerts: AlertService, notifier: BackgroundNotifier | None = None):
        super().__init__(expand=True, spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.db = db
        self.alerts = alerts
        self.notifier = notifier
        self.engine = TimerEngine()
        self._loop_active = False
        self._last_segment = -1
        self._last_whole = None
        self._scale = 1.0
        self._bg_lock = asyncio.Lock()
        self.app_visible = True
        self._alarm_dialog: ft.AlertDialog | None = None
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
        self._chip_labels: dict[str, ft.Text] = {}
        self._chip_infos: dict[str, ft.Container] = {}
        for mode, label in MODES.items():
            text = ft.Text(label, weight=ft.FontWeight.W_600)
            parts: list[ft.Control] = [text]
            if mode in MODE_HELP:
                # Ícone "!" com toque próprio: abre a explicação sem trocar de modo.
                info = ft.Container(
                    content=ft.Text("!", size=12, weight=ft.FontWeight.W_900),
                    width=18,
                    height=18,
                    border_radius=9,
                    border=ft.Border.all(1.5, theme.TEXT_MUTED),
                    alignment=ft.Alignment.CENTER,
                    data=mode,
                    on_click=self._on_mode_help,
                    tooltip="Como usar",
                )
                self._chip_infos[mode] = info
                parts.append(info)
            self._chip_labels[mode] = text
            self.mode_chips[mode] = ft.Container(
                content=ft.Row(parts, spacing=6, tight=True),
                padding=ft.Padding.only(left=16, right=12 if mode in MODE_HELP else 16, top=8, bottom=8),
                border_radius=20,
                data=mode,
                on_click=self._on_mode_click,
            )
        chips_row = ft.Row(list(self.mode_chips.values()), scroll=ft.ScrollMode.AUTO, spacing=8)

        self.phase_text = ft.Text("", size=16, weight=ft.FontWeight.W_700)
        self.round_text = ft.Text("", size=16, color=theme.TEXT_MUTED)

        # Um único Text com spans: as partes dividem a mesma linha de base e
        # nunca quebram linha nem ficam presas em caixas de largura fixa
        # (antes o ".000" transbordava com a fonte do sistema ampliada).
        self.mm_span = ft.TextSpan("00", ft.TextStyle(size=MM_SIZE, weight=ft.FontWeight.W_200, color=theme.TEXT))
        self.colon_span = ft.TextSpan(":", ft.TextStyle(size=MM_SIZE, weight=ft.FontWeight.W_200, color=theme.TEXT))
        self.ss_span = ft.TextSpan("00", ft.TextStyle(size=SS_SIZE, weight=ft.FontWeight.W_500, color=theme.ACCENT))
        self.ms_span = ft.TextSpan(".000", ft.TextStyle(size=MS_SIZE, weight=ft.FontWeight.W_500, color=theme.ACCENT))
        self.time_text = ft.Text(
            spans=[self.mm_span, self.colon_span, self.ss_span, self.ms_span],
            no_wrap=True,
            max_lines=1,
            text_align=ft.TextAlign.CENTER,
        )
        time_row = ft.Row([self.time_text], alignment=ft.MainAxisAlignment.CENTER)
        self.sub_text = ft.Text("", size=16, color=theme.TEXT_MUTED, text_align=ft.TextAlign.CENTER)

        # Mostrador: escala 0-60, ponteiros arrastáveis, anel, play e botões laterais.
        self.dial = dial = TimerDial(
            on_play=self._on_play,
            on_left=self._on_left,
            on_right=self._on_right,
            can_drag=self._can_drag,
            current_seconds=lambda: float(self.engine.cfg.total_sec),
            on_drag=self._on_dial_drag,
            on_drag_end=self._on_dial_drag_end,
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
            scroll=ft.ScrollMode.AUTO,  # telas muito estreitas: rola em vez de cortar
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
            on_size_change=self._on_resize,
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

    # ---------- layout responsivo ----------

    def _on_resize(self, e: ft.LayoutSizeChangeEvent) -> None:
        width, height = e.width or 0, e.height or 0
        if width <= 0:
            return
        scale = max(0.6, min(1.0, (width - 32) / TIME_BASE_W))
        dial = min(1.0, (width - 8) / DIAL_W)
        if height > 0:
            dial = min(dial, (height - FIXED_H - 110 * scale) / DIAL_W)
        dial = max(0.55, dial)
        if abs(scale - self._scale) < 0.01 and abs(dial - self.dial.k) < 0.01:
            return
        self._scale = scale
        self.mm_span.style.size = self.colon_span.style.size = MM_SIZE * scale
        self.ss_span.style.size = SS_SIZE * scale
        self.ms_span.style.size = MS_SIZE * scale
        if abs(dial - self.dial.k) >= 0.01:
            self.dial.layout(dial)
            self._render(self.engine.snapshot())
        self._safe_update()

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
            fg = ft.Colors.WHITE if selected else theme.TEXT_MUTED
            chip.bgcolor = theme.ACCENT if selected else theme.SURFACE_ALT
            self._chip_labels[m].color = fg
            if m in self._chip_infos:
                info = self._chip_infos[m]
                info.content.color = fg
                info.border = ft.Border.all(1.5, fg)

        side = {
            STOPWATCH: (None, "Volta"),
            COUNTDOWN: ("+1", "+15"),
            TABATA: (None, None),
            EMOM: (None, None),
            AMRAP: (None, "+1"),
        }[mode]
        for idx, label in enumerate(side):
            self.dial.set_side(idx, label)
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
        self.mm_span.text, self.ss_span.text, self.ms_span.text = mm, ss, f".{ms}"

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
                self.sub_text.value = (
                    "+1 soma 1 min · +15 soma 15 s" if s.running else "Arraste os ponteiros ou use +1 / +15"
                )

        self.phase_text.color = color
        self.ss_span.style.color = color
        self.ms_span.style.color = color
        self.dial.set_ring(max(0.0, min(1.0, s.progress)), color)
        self.dial.set_playing(s.running)
        self.dial.set_time(s.display_seconds)
        self.dial.set_draggable(self._can_drag())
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
                self._open_alarm()
                await self._sync_background()
                await self.alerts.start_alarm()
                await self._flash(theme.ACCENT)
            return
        if self._last_segment not in (-1, s.segment_index):
            await self.alerts.phase_change()
            self.page.run_task(self._sync_background)  # nova fase: atualiza a notificação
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
        self._request_sync()

    # ---------- segundo plano (notificação + alarme do sistema) ----------

    def _request_sync(self) -> None:
        if self.notifier is not None and self.notifier.enabled and self.page is not None:
            self.page.run_task(self._sync_background)

    async def _sync_background(self) -> None:
        """Espelha o estado atual do motor na notificação e no alarme agendado.

        O snapshot é lido dentro do lock: chamadas concorrentes sempre aplicam
        o estado mais recente, na ordem certa.
        """
        if self.notifier is None or not self.notifier.enabled:
            return
        async with self._bg_lock:
            s = self.engine.snapshot()
            if s.running and not s.finished:
                multi_phase = s.mode in (TABATA, EMOM, AMRAP)
                phase = s.segment.label.capitalize() if (multi_phase and s.segment) else ""
                rounds = f"Round {s.round}/{s.total_rounds}" if s.mode in (TABATA, EMOM) and s.round else ""
                info = build_running_info(
                    MODES[s.mode],
                    phase,
                    rounds,
                    count_down=s.mode != STOPWATCH,
                    phase_remaining=s.segment_remaining,
                    elapsed=s.elapsed,
                    total_remaining=self.engine.remaining_total(),
                )
                await self.notifier.show_running(info)
            else:
                # Terminou com o app em segundo plano: o alarme do sistema já
                # disparou e precisa continuar visível até o usuário voltar.
                keep = s.finished and not self.app_visible and self._alarm_dialog is not None
                await self.notifier.stop(keep_alarm_notification=keep)

    def on_app_lifecycle(self, state: ft.AppLifecycleState) -> None:
        self.app_visible = state in (ft.AppLifecycleState.RESUME, ft.AppLifecycleState.SHOW)

    # ---------- janela de alarme ----------

    def _open_alarm(self) -> None:
        if self._alarm_dialog is not None or self.page is None:
            return
        cfg = self.engine.cfg
        if self.mode == COUNTDOWN:
            detail = f"Descanso de {format_short(self.engine.total_duration())} terminou"
        elif self.mode == AMRAP:
            detail = f"{MODES[AMRAP]} terminou · {self.engine.amrap_rounds} rounds"
        else:
            detail = f"{MODES[self.mode]} terminou · {cfg.rounds} rounds"

        slider = ft.Slider(
            min=0,
            max=100,
            value=0,
            active_color=theme.ACCENT,
            inactive_color=theme.SURFACE_ALT,
            thumb_color=ft.Colors.WHITE,
        )

        def on_slide_end(e) -> None:
            if (slider.value or 0) >= UNLOCK_THRESHOLD:
                self.page.run_task(self._dismiss_alarm, False)
            else:
                slider.value = 0  # volta ao início: precisa deslizar até o fim
                slider.update()

        slider.on_change_end = on_slide_end

        dialog = ft.AlertDialog(
            modal=True,
            bgcolor=theme.SURFACE,
            icon=ft.Icon(ft.Icons.ALARM, size=56, color=theme.ACCENT),
            title=ft.Text("TEMPO ESGOTADO", weight=ft.FontWeight.W_700, text_align=ft.TextAlign.CENTER),
            content=ft.Column(
                [
                    ft.Text(detail, color=theme.TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                    ft.Container(height=12),
                    ft.Row(
                        [
                            ft.Text("Deslize para desbloquear", color=theme.TEXT, weight=ft.FontWeight.W_600),
                            ft.Icon(ft.Icons.ARROW_FORWARD, size=18, color=theme.ACCENT),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=6,
                    ),
                    slider,
                ],
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                width=300,
            ),
            actions=[
                ft.FilledButton(
                    "Reset",
                    icon=ft.Icons.REPLAY,
                    style=ft.ButtonStyle(bgcolor=theme.SURFACE_ALT, color=ft.Colors.WHITE),
                    on_click=lambda _: self.page.run_task(self._dismiss_alarm, True),
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.CENTER,
            # Botão "voltar" do Android também desliga o alarme.
            on_dismiss=lambda _: self.page.run_task(self._dismiss_alarm, False, False),
        )
        self._alarm_dialog = dialog
        self.page.show_dialog(dialog)

    async def _dismiss_alarm(self, reset: bool, close: bool = True) -> None:
        dialog, self._alarm_dialog = self._alarm_dialog, None
        await self.alerts.stop_alarm()
        if self.notifier is not None:
            await self.notifier.dismiss_alarm()
        if dialog is not None and close:
            try:
                self.page.pop_dialog()
            except Exception:
                pass
        if reset:
            self._on_reset(None)

    # ---------- arraste dos ponteiros ----------

    def _can_drag(self) -> bool:
        return self.mode == COUNTDOWN and not self.engine.running

    def _on_dial_drag(self, seconds: int) -> None:
        """Durante o arraste: só atualiza o motor e a tela (salva no fim)."""
        cfg = TimerConfig.from_dict(self.engine.cfg.to_dict())
        cfg.total_sec = seconds
        self.engine.configure(cfg)
        self._last_segment = -1
        self._last_whole = None
        self._render(self.engine.snapshot())
        self._safe_update()

    def _on_dial_drag_end(self, seconds: int) -> None:
        cfg = TimerConfig.from_dict(self.engine.cfg.to_dict())
        cfg.total_sec = max(5, seconds)
        self._save_cfg(cfg)
        self.engine.configure(cfg)
        self._render(self.engine.snapshot())
        self._safe_update()

    # ---------- handlers ----------

    def _on_mode_click(self, e: ft.Event[ft.Container]) -> None:
        if self.engine.running:
            return
        self._select_mode(e.control.data)
        self.update()

    def _on_mode_help(self, e: ft.Event[ft.Container]) -> None:
        mode = e.control.data
        dialog = ft.AlertDialog(
            title=ft.Text(MODES[mode]),
            content=ft.Text(MODE_HELP[mode], size=15),
            actions=[ft.TextButton("Entendi", on_click=lambda _: self.page.pop_dialog())],
        )
        self.page.show_dialog(dialog)

    def _on_play(self, e) -> None:
        if self.engine.running:
            self.engine.pause()
            self._request_sync()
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
        self._request_sync()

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
        else:
            self._request_sync()  # fim mudou: reagenda o alarme do sistema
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
        if self._alarm_dialog is not None:
            self.page.run_task(self._dismiss_alarm, False)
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
