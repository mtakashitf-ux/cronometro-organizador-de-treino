"""Cálculos do dashboard (puros, sem Flet): frequência de treino e tendência de carga."""

from datetime import date, timedelta


def week_start(d: date) -> date:
    """Segunda-feira da semana de `d`."""
    return d - timedelta(days=d.weekday())


def frequency_summary(days: set[date], today: date | None = None) -> dict:
    """Indicadores de frequência: semana atual, últimos 30 dias, média semanal e semanas seguidas."""
    today = today or date.today()
    this_week = week_start(today)
    week_days = sum(1 for d in days if this_week <= d <= today)
    last30 = sum(1 for d in days if today - timedelta(days=29) <= d <= today)

    # Semanas seguidas com pelo menos 1 treino. A semana atual ainda em aberto não quebra a sequência.
    weeks = {week_start(d) for d in days if d <= today}
    streak = 0
    cursor = this_week if this_week in weeks else this_week - timedelta(weeks=1)
    while cursor in weeks:
        streak += 1
        cursor -= timedelta(weeks=1)

    # Média das últimas 4 semanas fechadas + a atual proporcional não distorce: usa 4 semanas fechadas.
    closed = [this_week - timedelta(weeks=i) for i in range(1, 5)]
    per_week = [sum(1 for d in days if w <= d < w + timedelta(days=7)) for w in closed]
    avg = sum(per_week) / len(per_week)
    return {"week": week_days, "last30": last30, "avg_week": avg, "streak_weeks": streak}


def heatmap_grid(days: set[date], weeks: int = 13, today: date | None = None) -> list[list[tuple[date, bool, bool]]]:
    """Colunas = semanas (antiga -> atual), linhas = seg..dom. Cada célula: (data, treinou, futuro)."""
    today = today or date.today()
    first = week_start(today) - timedelta(weeks=weeks - 1)
    grid = []
    for w in range(weeks):
        col = []
        for wd in range(7):
            d = first + timedelta(weeks=w, days=wd)
            col.append((d, d in days, d > today))
        grid.append(col)
    return grid


def nice_range(values: list[float], ticks: int = 3) -> tuple[float, float, float]:
    """Limites e passo "redondos" para o eixo Y (ex.: 57..83 -> 50..90 de 20 em 20)."""
    lo, hi = min(values), max(values)
    if lo == hi:
        pad = max(1.0, abs(hi) * 0.1)
        lo, hi = lo - pad, hi + pad
    raw = (hi - lo) / ticks
    mag = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 1
    step = mag
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    start = (lo // step) * step
    end = start + step * ticks
    while end < hi:
        end += step
    return max(0.0, start) if lo >= 0 else start, end, step
