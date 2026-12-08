"""Histórico geral de cargas registradas."""

from datetime import datetime

import flet as ft

import theme
from database import Database
from views.common import empty_state, header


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
        rows = self.db.recent_history()
        if not rows:
            body = empty_state(ft.Icons.HISTORY, "Nenhum registro de carga ainda.")
        else:
            body = ft.ListView(
                expand=True,
                padding=16,
                spacing=4,
                controls=[
                    ft.ListTile(
                        title=ft.Text(f"{r['exercise_name']} · {r['weight']:g} kg", color=theme.TEXT),
                        subtitle=ft.Text(
                            f"{r['workout_name']} · {r['sets']}x{r['reps']} · {_fmt_date(r['performed_at'])}",
                            color=theme.TEXT_MUTED,
                        ),
                    )
                    for r in rows
                ],
            )
        self.controls = [header("Histórico"), body]
