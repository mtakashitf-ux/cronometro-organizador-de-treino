"""Dashboard da aba Treinos: frequência (dias treinados) e evolução de carga por exercício.

Mostra só o essencial. Séries de aquecimento não entram em nenhum número daqui.
Gráficos desenhados com flet.canvas (sem dependência extra no APK).
"""

from datetime import date, datetime

import flet as ft
import flet.canvas as cv

import theme
from database import Database
from stats import frequency_summary, heatmap_grid, nice_range
from views.common import fmt_num

CHART_H = 170
MAX_POINTS = 24  # últimas sessões no gráfico, para não poluir
HEAT_WEEKS = 13
CELL = 17
GAP = 4
WEEKDAYS = ["S", "T", "Q", "Q", "S", "S", "D"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
GRID = ft.Colors.with_opacity(0.12, theme.TEXT)


def _card(title: str, icon: ft.IconData, body: list[ft.Control], trailing: ft.Control | None = None) -> ft.Container:
    head = [ft.Icon(icon, color=theme.ACCENT, size=20),
            ft.Text(title, size=16, weight=ft.FontWeight.W_600, color=theme.TEXT, expand=True)]
    if trailing is not None:
        head.append(trailing)
    return ft.Container(
        bgcolor=theme.SURFACE,
        border_radius=14,
        padding=ft.Padding.only(left=14, right=14, top=10, bottom=14),
        content=ft.Column([ft.Row(head, spacing=8), *body], spacing=10),
    )


def _kpi(value: str, label: str) -> ft.Control:
    return ft.Column(
        [
            ft.Text(value, size=22, weight=ft.FontWeight.W_700, color=theme.TEXT),
            ft.Text(label, size=11, color=theme.TEXT_MUTED, text_align=ft.TextAlign.CENTER),
        ],
        spacing=0,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        expand=True,
    )


class LineChart(ft.Container):
    """Linha simples com pontos, 4 linhas de grade e datas na base. Redesenha ao mudar de largura."""

    def __init__(self):
        super().__init__(height=CHART_H)
        self.points: list[tuple[str, float]] = []
        self.unit = "kg"
        self.width_px = 300.0
        self.canvas = cv.Canvas(expand=True, on_resize=self._on_resize, resize_interval=50)
        self.content = self.canvas

    def set_data(self, points: list[tuple[str, float]], unit: str) -> None:
        self.points = points
        self.unit = unit
        self.canvas.shapes = self._shapes()

    def _on_resize(self, e: cv.CanvasResizeEvent) -> None:
        if e.width and abs(e.width - self.width_px) > 1:
            self.width_px = e.width
            self.canvas.shapes = self._shapes()
            self.canvas.update()

    def _shapes(self) -> list:
        pts = self.points
        if not pts:
            return []
        w, h = self.width_px, CHART_H
        left, right, top, bottom = 34, 14, 14, 22
        pw, ph = max(10, w - left - right), h - top - bottom
        values = [v for _, v in pts]
        lo, hi, step = nice_range(values)
        span = hi - lo or 1

        def xy(i: int, v: float) -> tuple[float, float]:
            x = left + (pw * i / (len(pts) - 1) if len(pts) > 1 else pw / 2)
            return x, top + ph * (1 - (v - lo) / span)

        label_style = ft.TextStyle(size=10, color=theme.TEXT_MUTED)
        shapes: list = []
        tick = lo
        while tick <= hi + 1e-9:
            _, y = xy(0, tick)
            shapes.append(cv.Line(left, y, left + pw, y, paint=ft.Paint(color=GRID, stroke_width=1)))
            shapes.append(cv.Text(left - 6, y, fmt_num(round(tick, 1)), style=label_style,
                                  alignment=ft.Alignment.CENTER_RIGHT))
            tick += step

        coords = [xy(i, v) for i, (_, v) in enumerate(pts)]
        if len(coords) > 1:
            # Área sob a linha (gradiente leve) + linha.
            area = [cv.Path.MoveTo(coords[0][0], top + ph)]
            area += [cv.Path.LineTo(x, y) for x, y in coords]
            area += [cv.Path.LineTo(coords[-1][0], top + ph), cv.Path.Close()]
            shapes.append(cv.Path(area, paint=ft.Paint(
                style=ft.PaintingStyle.FILL,
                gradient=ft.PaintLinearGradient(
                    (0, top), (0, top + ph),
                    [ft.Colors.with_opacity(0.35, theme.ACCENT), ft.Colors.with_opacity(0.0, theme.ACCENT)],
                ),
            )))
            line = [cv.Path.MoveTo(*coords[0])] + [cv.Path.LineTo(x, y) for x, y in coords[1:]]
            shapes.append(cv.Path(line, paint=ft.Paint(
                color=theme.ACCENT, stroke_width=2.5, style=ft.PaintingStyle.STROKE,
                stroke_join=ft.StrokeJoin.ROUND, stroke_cap=ft.StrokeCap.ROUND,
            )))
        best = max(values)
        for (x, y), (_, v) in zip(coords, pts):
            shapes.append(cv.Circle(x, y, 3.5, paint=ft.Paint(color=theme.ACCENT if v == best else theme.TEXT)))
        # Valor do último ponto e datas das pontas.
        lx, ly = coords[-1]
        shapes.append(cv.Text(lx, ly - 8, f"{fmt_num(values[-1])} {self.unit}",
                              style=ft.TextStyle(size=11, color=theme.TEXT, weight=ft.FontWeight.W_600),
                              alignment=ft.Alignment.BOTTOM_RIGHT if len(coords) > 1 else ft.Alignment.BOTTOM_CENTER))
        shapes.append(cv.Text(coords[0][0], h - 4, _short_date(pts[0][0]), style=label_style,
                              alignment=ft.Alignment.BOTTOM_LEFT))
        if len(pts) > 1:
            shapes.append(cv.Text(lx, h - 4, _short_date(pts[-1][0]), style=label_style,
                                  alignment=ft.Alignment.BOTTOM_RIGHT))
        return shapes


def _short_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m")
    except ValueError:
        return iso


class Dashboard(ft.Column):
    def __init__(self, db: Database):
        super().__init__(spacing=10)
        self.db = db
        self.chart = LineChart()
        self.selector = ft.Dropdown(dense=True, expand=True, on_select=self._on_select, border_color=theme.SURFACE_ALT)
        self.chart_info = ft.Text("", size=12, color=theme.TEXT_MUTED)
        self.refresh()

    # ---------- dados ----------

    def refresh(self) -> None:
        days = self.db.training_dates()
        self.controls = [self._frequency_card(days), self._progress_card()]

    def _frequency_card(self, days: set[date]) -> ft.Control:
        f = frequency_summary(days)
        kpis = ft.Row(
            [
                _kpi(str(f["week"]), "dias nesta\nsemana"),
                _kpi(str(f["last30"]), "dias nos\núltimos 30"),
                _kpi(fmt_num(round(f["avg_week"], 1)), "média por\nsemana"),
                _kpi(str(f["streak_weeks"]), "semanas\nseguidas"),
            ],
        )
        return _card("Frequência", ft.Icons.CALENDAR_MONTH, [kpis, self._heatmap(days)])

    def _heatmap(self, days: set[date]) -> ft.Control:
        today = date.today()
        grid = heatmap_grid(days, HEAT_WEEKS, today)
        day_labels = ft.Column(
            [ft.Container(ft.Text(d, size=9, color=theme.TEXT_MUTED), height=CELL, alignment=ft.Alignment.CENTER)
             for d in WEEKDAYS],
            spacing=GAP,
        )
        cols = []
        for col in grid:
            cells = []
            for d, trained, future in col:
                cells.append(ft.Container(
                    width=CELL,
                    height=CELL,
                    border_radius=3,
                    bgcolor=None if future else (theme.ACCENT if trained else theme.SURFACE_ALT),
                    border=ft.Border.all(1.5, theme.TEXT) if d == today else None,
                    tooltip=d.strftime("%d/%m") + (" · treinou" if trained else ""),
                ))
            cols.append(ft.Column(cells, spacing=GAP))
        months = []
        last_month = None
        for col in grid:
            m = col[0][0].month
            label = MONTHS[m - 1] if m != last_month else ""
            last_month = m
            months.append(ft.Container(ft.Text(label, size=9, color=theme.TEXT_MUTED, no_wrap=True),
                                       width=CELL, height=12))
        return ft.Column(
            [
                ft.Row([ft.Container(width=12), *months], spacing=GAP, alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([ft.Container(day_labels, width=12), *cols], spacing=GAP,
                       alignment=ft.MainAxisAlignment.CENTER),
            ],
            spacing=2,
        )

    def _progress_card(self) -> ft.Control:
        tracked = self.db.tracked_exercises()
        if not tracked:
            return _card("Evolução de carga", ft.Icons.SHOW_CHART, [
                ft.Text("Registre um exercício para ver a evolução da carga aqui.", color=theme.TEXT_MUTED, size=13)
            ])
        names = [n for n, _ in tracked]
        saved = self.db.get_setting("dash_exercise")
        current = saved if saved in names else names[0]
        self.selector.options = [ft.DropdownOption(key=n, text=f"{n} ({c})") for n, c in tracked]
        self.selector.value = current
        self._load(current)
        return _card("Evolução de carga", ft.Icons.SHOW_CHART, [ft.Row([self.selector]), self.chart, self.chart_info])

    def _load(self, name: str) -> None:
        series = self.db.exercise_series(name)[-MAX_POINTS:]
        if series and any(p["weight"] > 0 for p in series):
            pts = [(p["date"], p["weight"]) for p in series]
            unit = "kg"
            best = max(v for _, v in pts)
            info = f"Recorde {fmt_num(best)} kg"
            if len(pts) > 1:
                diff = pts[-1][1] - pts[0][1]
                since = _short_date(pts[0][0])
                if diff:
                    sign = "+" if diff > 0 else ""
                    info += f" · {sign}{fmt_num(round(diff, 2))} kg desde {since}"
                else:
                    info += f" · estável desde {since}"
            e1 = series[-1]["e1rm"]
            if e1:
                info += f" · 1RM estimado {fmt_num(round(e1, 1))} kg"
        else:
            # Exercício sem carga (peso corporal): acompanha as repetições.
            pts = [(p["date"], float(p["reps"])) for p in series]
            unit = "reps"
            info = f"Peso corporal · melhor {max((int(v) for _, v in pts), default=0)} reps"
        self.chart.set_data(pts, unit)
        self.chart_info.value = info + " · sem aquecimento"

    def _on_select(self, e) -> None:
        name = self.selector.value
        if not name:
            return
        self.db.set_setting("dash_exercise", name)
        self._load(name)
        self.chart.update()
        self.chart_info.update()

