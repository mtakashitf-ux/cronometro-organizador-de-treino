"""Notificação com o tempo correndo e alarme do sistema (só Android).

- Enquanto o timer roda, um foreground service mantém o processo vivo com o
  app minimizado e mostra uma notificação cujo cronômetro é desenhado pelo
  próprio Android (não depende do Python atualizar a tela).
- O fim do timer também é agendado no AlarmManager (modo alarm_clock), que
  acorda o aparelho com a tela desligada e abre o app em tela cheia.

Em qualquer outra plataforma, ou sem o pacote flet-android-notifications,
tudo vira no-op. Falhas nativas nunca derrubam o cronômetro.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import flet as ft

try:
    from flet_android_notifications import FletAndroidNotifications
except ImportError:  # pragma: no cover - depende do ambiente
    FletAndroidNotifications = None

RUNNING_ID = 1001
ALARM_ID = 1002
RUNNING_CHANNEL = "timer_running_v1"
ALARM_CHANNEL = "timer_alarm_v1"
APP_COLOR = "#FF5722"


@dataclass
class RunningInfo:
    """O que a notificação de timer em andamento deve mostrar."""

    title: str
    body: str
    count_down: bool
    when: datetime  # alvo do cronômetro: fim da fase (regressivo) ou início (geral)
    alarm_at: datetime | None  # fim do timer inteiro (None no cronômetro geral)


def build_running_info(
    mode_label: str,
    phase_label: str,
    round_text: str,
    count_down: bool,
    phase_remaining: float,
    elapsed: float,
    total_remaining: float,
    now: datetime | None = None,
) -> RunningInfo:
    """Função pura (testável) que converte o estado do timer em horários absolutos."""
    now = now or datetime.now(timezone.utc)
    title = f"{mode_label} · {phase_label}" if phase_label else mode_label
    body = round_text or "Toque para voltar ao treino"
    if count_down:
        when = now + timedelta(seconds=phase_remaining)
        alarm_at = now + timedelta(seconds=total_remaining)
    else:
        when = now - timedelta(seconds=elapsed)
        alarm_at = None
    return RunningInfo(title=title, body=body, count_down=count_down, when=when, alarm_at=alarm_at)


class BackgroundNotifier:
    """Precisa ser criado dentro de main() e mantido vivo (é um ft.Service)."""

    def __init__(self, page: ft.Page):
        self.enabled = FletAndroidNotifications is not None and page.platform == ft.PagePlatform.ANDROID
        self._svc = FletAndroidNotifications() if self.enabled else None
        self._lock = asyncio.Lock()
        self._permissions_checked = False
        self._exact_allowed = False
        self._service_on = False
        self._alarm_at: datetime | None = None

    async def _ensure_permissions(self) -> None:
        if self._permissions_checked:
            return
        self._permissions_checked = True
        try:
            await self._svc.request_permissions()
        except Exception:
            pass
        try:
            self._exact_allowed = await self._svc.can_schedule_exact_notifications()
            if not self._exact_allowed:
                self._exact_allowed = bool(await self._svc.request_exact_alarm_permission())
        except Exception:
            self._exact_allowed = False

    async def show_running(self, info: RunningInfo) -> None:
        if not self.enabled:
            return
        async with self._lock:
            await self._ensure_permissions()
            try:
                await self._svc.start_foreground_service(
                    RUNNING_ID,
                    info.title,
                    info.body,
                    foreground_service_types=["special_use"],
                    when=info.when,
                    show_when=True,
                    uses_chronometer=True,
                    chronometer_count_down=info.count_down,
                    channel_id=RUNNING_CHANNEL,
                    channel_name="Timer em andamento",
                    channel_description="Mostra o tempo correndo com o app minimizado",
                    importance="low",
                    play_sound=False,
                    enable_vibration=False,
                    ongoing=True,
                    auto_cancel=False,
                    silent=True,
                    only_alert_once=True,
                    visibility="public",
                    category="stopwatch",
                    color=APP_COLOR,
                )
                self._service_on = True
            except Exception:
                pass
            await self._schedule_alarm(info.alarm_at)

    async def _schedule_alarm(self, at: datetime | None) -> None:
        if at == self._alarm_at:
            return
        try:
            await self._svc.cancel(ALARM_ID)
        except Exception:
            pass
        self._alarm_at = None
        if at is None or at <= datetime.now(timezone.utc):
            return
        try:
            await self._svc.schedule_notification(
                ALARM_ID,
                "Tempo esgotado!",
                "Toque para desligar o alarme",
                at,
                schedule_mode="alarm_clock" if self._exact_allowed else "inexact_allow_while_idle",
                channel_id=ALARM_CHANNEL,
                channel_name="Alarme do timer",
                channel_description="Toca quando o descanso ou o treino termina",
                importance="max",
                play_sound=True,
                enable_vibration=True,
                vibration_pattern=[0, 600, 300, 600, 300, 600],
                full_screen_intent=True,
                category="alarm",
                visibility="public",
                auto_cancel=True,
                color=APP_COLOR,
            )
            self._alarm_at = at
        except Exception:
            pass

    async def stop(self, keep_alarm_notification: bool = False) -> None:
        """Para o foreground service e cancela o alarme agendado.

        keep_alarm_notification=True deixa o alarme do sistema já disparado na
        bandeja (usado quando o timer acaba e o app ainda está em segundo plano).
        """
        if not self.enabled:
            return
        async with self._lock:
            if self._service_on:
                try:
                    await self._svc.stop_foreground_service()
                except Exception:
                    pass
                self._service_on = False
            if not keep_alarm_notification:
                try:
                    await self._svc.cancel(ALARM_ID)
                except Exception:
                    pass
            self._alarm_at = None

    async def dismiss_alarm(self) -> None:
        if not self.enabled:
            return
        async with self._lock:
            try:
                await self._svc.cancel(ALARM_ID)
            except Exception:
                pass
            self._alarm_at = None
