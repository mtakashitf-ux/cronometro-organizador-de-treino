"""Aba Treinos: lista de fichas (CRUD) e navegação para o detalhe da ficha."""

from typing import Callable

import flet as ft

import theme
from database import Database
from models import CATEGORIES, Workout
from views.common import confirm, empty_state, toast
from views.dashboard import Dashboard
from views.workout_detail_view import WorkoutDetailView


class WorkoutsView(ft.Column):
    def __init__(self, db: Database, on_rest: Callable[[int], None]):
        super().__init__(expand=True, spacing=0)
        self.db = db
        self.on_rest = on_rest
        self.detail: WorkoutDetailView | None = None
        self.refresh()

    # ---------- navegação interna ----------

    def refresh(self) -> None:
        if self.detail is not None:
            self.detail.refresh()
            self.controls = [self.detail]
        else:
            self.controls = [self._build_list()]

    def open_workout(self, workout_id: int) -> None:
        self.detail = WorkoutDetailView(self.db, workout_id, on_back=self.close_workout, on_rest=self.on_rest)
        self.refresh()
        self.update()

    def close_workout(self) -> None:
        self.detail = None
        self.refresh()
        self.update()

    # ---------- lista ----------

    def _build_list(self) -> ft.Control:
        top = ft.Container(
            padding=ft.Padding.only(left=20, right=8, top=12, bottom=4),
            content=ft.Row(
                [
                    ft.Text("Treinos", size=24, weight=ft.FontWeight.W_600, color=theme.TEXT),
                    ft.IconButton(
                        icon=ft.Icons.ADD_CIRCLE,
                        icon_color=theme.ACCENT,
                        icon_size=32,
                        tooltip="Nova ficha",
                        on_click=lambda _: self._open_workout_dialog(None),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
        )
        workouts = self.db.list_workouts()
        if not workouts:
            body = ft.Column(
                [
                    ft.Container(height=40),
                    ft.Icon(ft.Icons.FITNESS_CENTER, size=56, color=theme.TEXT_MUTED),
                    ft.Text("Nenhuma ficha ainda.", color=theme.TEXT_MUTED),
                    ft.FilledButton(
                        "Criar primeira ficha",
                        icon=ft.Icons.ADD,
                        on_click=lambda _: self._open_workout_dialog(None),
                    ),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                expand=True,
            )
        else:
            # Dashboard no topo, fichas logo abaixo (rolam juntos).
            fichas_title = ft.Text("Minhas fichas", size=16, weight=ft.FontWeight.W_600, color=theme.TEXT_MUTED)
            body = ft.ListView(
                expand=True,
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                spacing=10,
                controls=[Dashboard(self.db), ft.Container(fichas_title, padding=ft.Padding.only(top=6, left=4)),
                          *[self._workout_card(w) for w in workouts]],
            )
        return ft.Column([top, body], expand=True, spacing=0)

    def _workout_card(self, w: Workout) -> ft.Control:
        exercises = self.db.list_exercises(w.id)
        names = ", ".join(e.name for e in exercises[:4]) + ("…" if len(exercises) > 4 else "")
        menu = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT,
            icon_color=theme.TEXT_MUTED,
            items=[
                ft.PopupMenuItem("Editar", icon=ft.Icons.EDIT, on_click=lambda _, w=w: self._open_workout_dialog(w)),
                ft.PopupMenuItem("Duplicar", icon=ft.Icons.COPY, on_click=lambda _, w=w: self._duplicate(w)),
                ft.PopupMenuItem("Excluir", icon=ft.Icons.DELETE, on_click=lambda _, w=w: self._delete(w)),
            ],
        )
        return ft.Container(
            bgcolor=theme.SURFACE,
            border_radius=14,
            padding=ft.Padding.only(left=16, top=12, bottom=12, right=4),
            on_click=lambda _, wid=w.id: self.open_workout(wid),
            ink=True,
            content=ft.Row(
                [
                    ft.Container(width=6, height=48, bgcolor=theme.ACCENT, border_radius=3),
                    ft.Column(
                        [
                            ft.Text(w.name, size=18, weight=ft.FontWeight.W_600, color=theme.TEXT),
                            ft.Text(f"{w.category_label} · {len(exercises)} exercícios", color=theme.TEXT_MUTED),
                            ft.Text(names or "Toque para adicionar exercícios", color=theme.TEXT_MUTED, size=12),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    menu,
                ],
                spacing=12,
            ),
        )

    # ---------- ações ----------

    def _open_workout_dialog(self, w: Workout | None) -> None:
        name = ft.TextField(
            label="Nome da ficha",
            value=w.name if w else "",
            autofocus=True,
            capitalization=ft.TextCapitalization.SENTENCES,
        )
        category = ft.Dropdown(
            label="Modalidade",
            value=w.category if w else "musculacao",
            options=[ft.DropdownOption(key=k, text=v) for k, v in CATEGORIES.items()],
            width=320,
        )
        notes = ft.TextField(label="Observações", value=w.notes if w else "", multiline=True, min_lines=1, max_lines=3)

        def save(_):
            if not (name.value or "").strip():
                name.error = "Informe um nome"
                name.update()
                return
            if w is None:
                created = self.db.create_workout(name.value, category.value or "musculacao", notes.value or "")
                self.page.pop_dialog()
                self.open_workout(created.id)
                return
            self.db.update_workout(w.id, name.value, category.value or "musculacao", notes.value or "")
            self.page.pop_dialog()
            self.refresh()
            self.update()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Nova ficha" if w is None else "Editar ficha"),
                content=ft.Column([name, category, notes], tight=True, spacing=12, width=320),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda _: self.page.pop_dialog()),
                    ft.FilledButton("Salvar", on_click=save),
                ],
            )
        )

    def _duplicate(self, w: Workout) -> None:
        self.db.duplicate_workout(w.id)
        self.refresh()
        self.update()
        toast(self.page, "Ficha duplicada")

    def _delete(self, w: Workout) -> None:
        def do_delete():
            self.db.delete_workout(w.id)
            self.refresh()
            self.update()
            toast(self.page, "Ficha excluída")

        confirm(self.page, "Excluir ficha?", f"“{w.name}” e todo o histórico de cargas dela serão apagados.", do_delete)
