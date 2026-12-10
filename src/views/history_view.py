"""Histórico geral de cargas registradas."""

from datetime import datetime

import flet as ft

import theme
from database import Database
from models import WodResult
from views.common import empty_state, fmt_num, header


def _fmt_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")
    except ValueError:
        return iso


class HistoryView(ft.Column):
    def __init__(self, db: Database):
        super().__init__(expand=True, spacing=0)
        self.db = db
        self.refresh()

    def refresh(self) -> None:
        items = [("load", r) for r in self.db.recent_history()] + [("wod", r) for r in self.db.recent_wods()]
        items.sort(key=lambda it: it[1]["performed_at"], reverse=True)
        if not items:
            body = empty_state(ft.Icons.HISTORY, "Nenhum registro ainda.")
        else:
            body = ft.ListView(expand=True, padding=16, spacing=4, controls=[self._tile(k, r) for k, r in items[:150]])
        self.controls = [header("Histórico"), body]

    def _tile(self, kind: str, r: dict) -> ft.Control:
        if kind == "wod":
            res = WodResult.from_row(r)
            return ft.ListTile(
                leading=ft.Icon(ft.Icons.SPORTS_SCORE, color=theme.ACCENT),
                title=ft.Text(f"{r['workout_name']} · {res.score}", color=theme.TEXT),
                subtitle=ft.Text(
                    f"{res.type_label} · {'Rx' if res.rx else 'Adaptado'} · {_fmt_date(r['performed_at'])}",
                    color=theme.TEXT_MUTED,
                ),
            )
        warm = f" +{r['warmups']} aquec." if r.get("warmups") else ""
        return ft.ListTile(
            leading=ft.Icon(ft.Icons.FITNESS_CENTER, color=theme.TEXT_MUTED),
            title=ft.Text(f"{r['exercise_name']} · {fmt_num(r['weight'])} kg", color=theme.TEXT),
            subtitle=ft.Text(
                f"{r['workout_name']} · {r['sets']}x{r['reps']}{warm} · {_fmt_date(r['performed_at'])}",
                color=theme.TEXT_MUTED,
            ),
        )
