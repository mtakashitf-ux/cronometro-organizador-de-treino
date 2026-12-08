"""Alertas sonoros e de vibração.

Os bipes são gerados em memória (WAV PCM via biblioteca padrão), então o app
não depende de arquivos de áudio. Se o pacote flet-audio não estiver
disponível, o app funciona só com alerta visual e vibração.
"""

import io
import math
import struct
import wave

import flet as ft

try:
    import flet_audio as fa
except ImportError:  # pragma: no cover - depende do ambiente
    fa = None

SAMPLE_RATE = 22050


def make_beep(freq: float, ms: int, volume: float = 0.6, repeats: int = 1, gap_ms: int = 80) -> bytes:
    """Gera um WAV mono 16-bit com `repeats` bipes de onda senoidal."""
    frames = bytearray()
    n = int(SAMPLE_RATE * ms / 1000)
    fade = max(1, int(SAMPLE_RATE * 0.005))  # 5 ms de fade evita estalo
    silence = b"\x00\x00" * int(SAMPLE_RATE * gap_ms / 1000)
    for r in range(repeats):
        for i in range(n):
            env = min(1.0, i / fade, (n - i) / fade)
            sample = volume * env * math.sin(2 * math.pi * freq * i / SAMPLE_RATE)
            frames += struct.pack("<h", int(sample * 32767))
        if r < repeats - 1:
            frames += silence
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(frames))
    return buf.getvalue()


class AlertService:
    """Precisa ser criado dentro de main() (contexto da página), e mantido vivo."""

    def __init__(self):
        self.sound_enabled = True
        self.vibration_enabled = True
        self.haptics = ft.HapticFeedback()
        self.wakelock = ft.Wakelock()
        self._sounds: dict[str, object] = {}
        if fa is not None:
            ctx = fa.AudioContext(focus=fa.AudioFocus.DUCK_OTHERS)  # abaixa a música em vez de pausar
            specs = {
                "tick": make_beep(880, 120),
                "phase": make_beep(1320, 350),
                "finish": make_beep(1320, 250, repeats=3),
            }
            for name, data in specs.items():
                self._sounds[name] = fa.Audio(src=data, release_mode=fa.ReleaseMode.STOP, context=ctx)

    @property
    def has_sound(self) -> bool:
        return bool(self._sounds)

    async def _play(self, name: str) -> None:
        audio = self._sounds.get(name)
        if audio is None or not self.sound_enabled:
            return
        try:
            await audio.play()
        except Exception:
            # Falha de áudio nunca pode derrubar o cronômetro.
            pass

    async def _vibrate(self, strong: bool) -> None:
        if not self.vibration_enabled:
            return
        try:
            if strong:
                await self.haptics.heavy_impact()
            else:
                await self.haptics.light_impact()
        except Exception:
            pass

    async def tick(self) -> None:
        """Contagem 3-2-1 antes da troca de fase."""
        await self._play("tick")
        await self._vibrate(False)

    async def phase_change(self) -> None:
        await self._play("phase")
        await self._vibrate(True)

    async def finish(self) -> None:
        await self._play("finish")
        await self._vibrate(True)

    async def keep_screen_on(self, enabled: bool) -> None:
        try:
            if enabled:
                await self.wakelock.enable()
            else:
                await self.wakelock.disable()
        except Exception:
            pass
