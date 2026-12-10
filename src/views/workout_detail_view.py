"""Detalhe da ficha: exercícios editáveis, registro de carga e comparação com o treino anterior."""

from datetime import date, datetime
from typing import Callable

import flet as ft

import theme
from database import Database
from models import Exercise, LoadRecord, SetEntry
from views.common import (
    confirm,
    empty_state,
    fmt_num,
    number_field,
    parse_float,
    parse_int,
    toast,
)
from views.session_dialog import open_session_dialog, open_wod_dialog, planned_sets, sets_text

# Modalidades que mostram o bloco de WOD (placar de CrossFit) na ficha.
WOD_CATEGORIES = {"crossfit", "funcional", "cardio", "outro"}

WEIGHT_STEP = 2.5
UP = "#66BB6A"
DOWN = "#EF5350"


def _fmt_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m")
    except ValueError:
        return iso


def _is_today(iso: str) -> bool:
    try:
        return datetime.fromisoformat(iso).date() == date.today()
    except ValueError:
        return False


def compare(last: LoadRecord | None, prev: LoadRecord | None) -> tuple[str, str, ft.IconData | None]:
    """Texto, cor e ícone da evolução entre dois registros (carga pesa mais que reps)."""
    if last is None or prev is None:
        return "", theme.TEXT_MUTED, None
    dw = last.weight - prev.weight
    dr = last.reps - prev.reps
    if dw > 0:
        return f"+{fmt_num(dw)} kg", UP, ft.Icons.ARROW_UPWARD
    if dw < 0:
        return f"{fmt_num(dw)} kg", DOWN, ft.Icons.ARROW_DOWNWARD
    if dr > 0:
        return f"+{dr} reps", UP, ft.Icons.ARROW_UPWARD
    if dr < 0:
        return f"{dr} reps", DOWN, ft.Icons.ARROW_DOWNWARD
    return "mesma carga", theme.TEXT_MUTED, ft.Icons.DRAG_HANDLE


def delta_badge(last: LoadRecord | None, prev: LoadRecord | None) -> ft.Control:
    text, color, icon = compare(last, prev)
    if not text:
        return ft.Container()
    return ft.Row(
        [ft.Icon(icon, color=color, size=14), ft.Text(text, color=color, size=13, weight=ft.FontWeight.W_600)],
        spacing=2,
        tight=True,
    )


class WorkoutDetailView(ft.Column):
    def __init__(
        self,
        db: Database,
        workout_id: int,
        on_back: Callable[[], None],
        on_rest: Callable[[int], None],
    ):
        super().__init__(expand=True, spacing=0)
        self.db = db
        self.workout_id = workout_id
        self.on_back = on_back
        self.on_rest = on_rest
        self.refresh()

    # ---------- construção ----------

    def refresh(self) -> None:
        w = self.db.get_workout(self.workout_id)
        if w is None:
            self.controls = [empty_state(ft.Icons.ERROR_OUTLINE, "Ficha não encontrada.")]
            return
        top = ft.Container(
            padding=ft.Padding.only(left=4, right=4, top=8),
            content=ft.Row(
                [
                    ft.IconButton(ft.Icons.ARROW_BACK, icon_color=theme.TEXT, on_click=lambda _: self.on_back()),
                    ft.Column(
                        [
                            ft.Text(w.name, size=22, weight=ft.FontWeight.W_600, color=theme.TEXT, max_lines=1),
                            ft.Text(w.category_label, color=theme.TEXT_MUTED, size=13),
                        ],
                        spacing=0,
                        expand=True,
                    ),
                    ft.IconButton(
                        ft.Icons.ADD_CIRCLE,
                        icon_color=theme.ACCENT,
                        icon_size=32,
                        tooltip="Adicionar exercício",
                        on_click=lambda _: self._open_exercise_dialog(None),
                    ),
                ],
            ),
        )
        rows: list[ft.Control] = []
        if w.notes:
            rows.append(ft.Text(w.notes, color=theme.TEXT_MUTED, italic=True))
        if w.category in WOD_CATEGORIES:
            rows.append(self._wod_card())
        exercises = self.db.list_exercises(self.workout_id)
        if not exercises:
            rows.append(
                ft.Container(
                    padding=32,
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.FITNESS_CENTER, size=56, color=theme.TEXT_MUTED),
                            ft.Text("Nenhum exercício nesta ficha.", color=theme.TEXT_MUTED),
                            ft.FilledButton(
                                "Adicionar exercício",
                                icon=ft.Icons.ADD,
                                on_click=lambda _: self._open_exercise_dialog(None),
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12,
                    ),
                )
            )
        for i, ex in enumerate(exercises):
            rows.append(self._exercise_card(ex, first=i == 0, last=i == len(exercises) - 1))
        body = ft.ListView(rows, expand=True, spacing=10, padding=ft.Padding.only(left=16, right=16, top=8, bottom=24))
        self.controls = [top, body]

    def _exercise_card(self, ex: Exercise, first: bool, last: bool) -> ft.Control:
        last_rec = self.db.last_load(ex.id)
        prev_rec = self.db.previous_load(ex.id)
        done_today = last_rec is not None and _is_today(last_rec.performed_at)

        if last_rec:
            warm = sum(1 for st in self.db.set_logs(last_rec.id) if st.is_warmup)
            warm_txt = f" +{warm} aquec." if warm else ""
            history_line = ft.Row(
                [
                    ft.Text(
                        f"Último: {fmt_num(last_rec.weight)} kg · {last_rec.sets}x{last_rec.reps}{warm_txt} em "
                        f"{_fmt_date(last_rec.performed_at)}",
                        color=theme.TEXT_MUTED,
                        size=13,
                    ),
                    delta_badge(last_rec, prev_rec),
                ],
                spacing=8,
                wrap=True,
            )
        else:
            history_line = ft.Text("Sem registro ainda", color=theme.TEXT_MUTED, size=13)

        menu_items = [
            ft.PopupMenuItem("Editar", icon=ft.Icons.EDIT, on_click=lambda _, ex=ex: self._open_exercise_dialog(ex)),
            ft.PopupMenuItem("Histórico", icon=ft.Icons.SHOW_CHART, on_click=lambda _, ex=ex: self._open_history(ex)),
        ]
        if not first:
            menu_items.append(
                ft.PopupMenuItem("Mover para cima", icon=ft.Icons.ARROW_UPWARD, on_click=lambda _, ex=ex: self._move(ex, -1))
            )
        if not last:
            menu_items.append(
                ft.PopupMenuItem(
                    "Mover para baixo", icon=ft.Icons.ARROW_DOWNWARD, on_click=lambda _, ex=ex: self._move(ex, 1)
                )
            )
        menu_items.append(
            ft.PopupMenuItem("Excluir", icon=ft.Icons.DELETE, on_click=lambda _, ex=ex: self._delete_exercise(ex))
        )

        weight_text = ft.Text(f"{fmt_num(ex.weight)} kg", size=20, weight=ft.FontWeight.W_700, color=theme.TEXT)

        def step_weight(delta: float, ex=ex):
            ex.weight = max(0.0, round(ex.weight + delta, 2))
            self.db.update_exercise(ex)
            weight_text.value = f"{fmt_num(ex.weight)} kg"
            weight_text.update()

        weight_row = ft.Row(
            [
                ft.IconButton(
                    ft.Icons.REMOVE,
                    icon_color=theme.TEXT,
                    bgcolor=theme.SURFACE_ALT,
                    on_click=lambda _: step_weight(-WEIGHT_STEP),
                ),
                ft.Container(weight_text, width=100, alignment=ft.Alignment.CENTER),
                ft.IconButton(
                    ft.Icons.ADD,
                    icon_color=theme.TEXT,
                    bgcolor=theme.SURFACE_ALT,
                    on_click=lambda _: step_weight(WEIGHT_STEP),
                ),
                ft.Column(
                    [
                        ft.Text(f"{ex.sets} x {ex.reps}", size=18, color=theme.TEXT),
                        ft.Text(f"+{ex.warmup_sets} aquec.", size=12, color=theme.WARNING, visible=ex.warmup_sets > 0),
                    ],
                    spacing=0,
                    expand=True,
                    horizontal_alignment=ft.CrossAxisAlignment.END,
                ),
            ],
            spacing=4,
        )

        rest_button = (
            ft.OutlinedButton(
                f"Descanso {ex.rest_label}",
                icon=ft.Icons.TIMER_OUTLINED,
                on_click=lambda _, s=ex.rest_sec: self.on_rest(s),
                expand=True,
            )
            if ex.rest_sec > 0
            else None
        )
        actions = ft.Row(
            [
                rest_button,
                ft.FilledButton(
                    "Atualizar hoje" if done_today else "Registrar",
                    icon=ft.Icons.CHECK_CIRCLE if done_today else ft.Icons.CHECK,
                    on_click=lambda _, ex=ex: self._register(ex),
                    style=ft.ButtonStyle(bgcolor=theme.REST if done_today else theme.ACCENT, color=ft.Colors.WHITE),
                    expand=True,
                ),
            ],
            spacing=8,
        )
        actions.controls = [c for c in actions.controls if c is not None]

        children: list[ft.Control] = [
            ft.Row(
                [
                    ft.Text(ex.name, size=18, weight=ft.FontWeight.W_600, color=theme.TEXT, expand=True),
                    ft.PopupMenuButton(icon=ft.Icons.MORE_VERT, icon_color=theme.TEXT_MUTED, items=menu_items),
                ],
            ),
            history_line,
            weight_row,
        ]
        if ex.notes:
            children.append(ft.Text(ex.notes, color=theme.TEXT_MUTED, italic=True, size=13))
        children.append(actions)

        return ft.Container(
            bgcolor=theme.SURFACE,
            border_radius=14,
            border=ft.Border.all(1, theme.REST) if done_today else None,
            padding=ft.Padding.only(left=16, right=8, top=6, bottom=12),
            content=ft.Column(children, spacing=6),
        )

    # ---------- ações ----------

    def _reload(self) -> None:
        self.refresh()
        self.update()

    def _register(self, ex: Exercise) -> None:
        """Abre o editor de séries: hoje já registrado -> edita; senão parte do previsto na ficha."""
        ex = self.db.get_exercise(ex.id)
        last = self.db.last_load(ex.id)
        today_rec = last if last is not None and _is_today(last.performed_at) else None
        initial = self.db.sets_for_record(today_rec) if today_rec else planned_sets(ex)

        def save(sets: list[SetEntry]) -> None:
            if today_rec is not None:
                # Um registro por dia por exercício: atualizar substitui o de hoje.
                self.db.delete_load(today_rec.id)
            rec = self.db.log_session(ex.id, sets)
            delta, _, _ = compare(rec, self.db.previous_load(ex.id))
            self._reload()
            suffix = f" ({delta})" if delta else ""
            warm = sum(1 for st in sets if st.is_warmup)
            warm_txt = f" +{warm} aquec." if warm else ""
            toast(self.page, f"{ex.name}: {fmt_num(rec.weight)} kg {rec.sets}x{rec.reps}{warm_txt} registrado{suffix}")

        open_session_dialog(self.page, ex, initial, save)

    # ---------- WOD ----------

    def _wod_card(self) -> ft.Control:
        wods = self.db.list_wods(self.workout_id, limit=2)
        last = wods[0] if wods else None
        if last:
            rx = "Rx" if last.rx else "Adaptado"
            info = ft.Text(
                f"Último: {last.score} · {rx} · {_fmt_date(last.performed_at)}", color=theme.TEXT_MUTED, size=13
            )
        else:
            info = ft.Text("Registre o placar do WOD: tempo, rounds + reps ou carga.", color=theme.TEXT_MUTED, size=13)
        return ft.Container(
            bgcolor=theme.SURFACE,
            border_radius=14,
            padding=ft.Padding.only(left=16, right=8, top=10, bottom=12),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.SPORTS_SCORE, color=theme.ACCENT),
                            ft.Text("WOD", size=18, weight=ft.FontWeight.W_600, color=theme.TEXT, expand=True),
                            ft.TextButton("Resultados", on_click=lambda _: self._open_wod_history()),
                        ]
                    ),
                    info,
                    ft.FilledButton(
                        "Registrar WOD",
                        icon=ft.Icons.CHECK,
                        on_click=lambda _: self._register_wod(),
                        style=ft.ButtonStyle(bgcolor=theme.ACCENT, color=ft.Colors.WHITE),
                    ),
                ],
                spacing=6,
            ),
        )

    def _register_wod(self) -> None:
        wods = self.db.list_wods(self.workout_id, limit=1)

        def save(values: dict) -> None:
            r = self.db.log_wod(self.workout_id, **values)
            self._reload()
            toast(self.page, f"WOD registrado: {r.score}")

        open_wod_dialog(self.page, save, wods[0] if wods else None)

    def _open_wod_history(self) -> None:
        wods = self.db.list_wods(self.workout_id)

        def delete(wid: int) -> None:
            self.db.delete_wod(wid)
            self.page.pop_dialog()
            self._reload()
            self._open_wod_history()

        tiles: list[ft.Control] = [
            ft.ListTile(
                dense=True,
                title=ft.Text(f"{r.score} · {'Rx' if r.rx else 'Adaptado'}", color=theme.TEXT),
                subtitle=ft.Text(
                    f"{_fmt_date(r.performed_at)} · {r.type_label}" + (f"\n{r.notes}" if r.notes else ""),
                    color=theme.TEXT_MUTED,
                ),
                trailing=ft.IconButton(
                    ft.Icons.DELETE_OUTLINE, icon_color=theme.TEXT_MUTED, on_click=lambda _, i=r.id: delete(i)
                ),
            )
            for r in wods
        ] or [ft.Text("Nenhum resultado ainda.", color=theme.TEXT_MUTED)]
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Resultados do WOD"),
                content=ft.Column(tiles, scroll=ft.ScrollMode.AUTO, height=360, width=320),
                actions=[ft.TextButton("Fechar", on_click=lambda _: self.page.pop_dialog())],
            )
        )

    def _move(self, ex: Exercise, direction: int) -> None:
        self.db.move_exercise(ex.id, direction)
        self._reload()

    def _delete_exercise(self, ex: Exercise) -> None:
        def do_delete():
            self.db.delete_exercise(ex.id)
            self._reload()

        confirm(self.page, "Excluir exercício?", f"“{ex.name}” e o histórico de cargas dele serão apagados.", do_delete)

    def _open_exercise_dialog(self, ex: Exercise | None) -> None:
        name = ft.TextField(
            label="Exercício",
            value=ex.name if ex else "",
            autofocus=ex is None,
            capitalization=ft.TextCapitalization.SENTENCES,
        )
        sets = number_field("Séries", ex.sets if ex else 3)
        reps = number_field("Reps", ex.reps if ex else 10)
        warmups = number_field("Aquecimento", ex.warmup_sets if ex else 0, "séries")
        weight = number_field("Carga", ex.weight if ex else 0, "kg", decimal=True)
        rest_total = ex.rest_sec if ex else 60
        rest_min = number_field("Descanso (min)", rest_total // 60, "min")
        rest_s = number_field("Descanso (seg)", rest_total % 60, "s")
        notes = ft.TextField(
            label="Observações", value=ex.notes if ex else "", multiline=True, min_lines=1, max_lines=4
        )

        def save(_):
            if not (name.value or "").strip():
                name.error = "Informe o nome"
                name.update()
                return
            values = dict(
                name=name.value,
                sets=parse_int(sets.value, 3, 1, 99),
                reps=parse_int(reps.value, 10, 1, 999),
                weight=max(0.0, parse_float(weight.value)),
                rest_sec=parse_int(rest_min.value, 0, 0, 59) * 60 + parse_int(rest_s.value, 0, 0, 59),
                notes=notes.value or "",
                warmup_sets=parse_int(warmups.value, 0, 0, 9),
            )
            if ex is None:
                self.db.add_exercise(self.workout_id, **values)
            else:
                for k, v in values.items():
                    setattr(ex, k, v)
                self.db.update_exercise(ex)
            self.page.pop_dialog()
            self._reload()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Novo exercício" if ex is None else "Editar exercício"),
                content=ft.Column(
                    [
                        name,
                        ft.Row([sets, reps], spacing=12),
                        ft.Row([weight, warmups], spacing=12),
                        ft.Row([rest_min, rest_s], spacing=12),
                        notes,
                    ],
                    tight=True,
                    spacing=12,
                    width=320,
                ),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda _: self.page.pop_dialog()),
                    ft.FilledButton("Salvar", on_click=save),
                ],
            )
        )

    def _open_history(self, ex: Exercise) -> None:
        records = self.db.load_history(ex.id)
        best = self.db.best_weight(ex.id)

        def delete_record(rec: LoadRecord):
            self.db.delete_load(rec.id)
            self.page.pop_dialog()
            self._reload()
            self._open_history(ex)

        tiles: list[ft.Control] = []
        # records vem do mais novo para o mais antigo; compara cada um com o seguinte.
        for i, rec in enumerate(records):
            prev = records[i + 1] if i + 1 < len(records) else None
            tiles.append(
                ft.ListTile(
                    dense=True,
                    title=ft.Text(f"{fmt_num(rec.weight)} kg · {rec.sets}x{rec.reps}", color=theme.TEXT),
                    subtitle=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(_fmt_date(rec.performed_at), color=theme.TEXT_MUTED),
                                    delta_badge(rec, prev),
                                ],
                                spacing=8,
                            ),
                            ft.Text(sets_text(self.db.sets_for_record(rec)), color=theme.TEXT_MUTED, size=12),
                        ],
                        spacing=0,
                    ),
                    trailing=ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        icon_color=theme.TEXT_MUTED,
                        on_click=lambda _, r=rec: delete_record(r),
                    ),
                )
            )
        if not tiles:
            tiles.append(ft.Text("Nenhum registro ainda. Use o botão Registrar no treino.", color=theme.TEXT_MUTED))

        header = ft.Text(
            f"Recorde: {fmt_num(best)} kg · {len(records)} registros" if records else "",
            color=theme.ACCENT,
            weight=ft.FontWeight.W_600,
        )
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(ex.name),
                content=ft.Column([header, ft.Column(tiles, scroll=ft.ScrollMode.AUTO, height=320)], tight=True, width=320),
                actions=[ft.TextButton("Fechar", on_click=lambda _: self.page.pop_dialog())],
            )
        )
