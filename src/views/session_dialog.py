"""Diálogos de registro: séries do exercício (com aquecimento) e resultado de WOD."""

from typing import Callable

import flet as ft

import theme
from models import SET_KINDS, WARMUP, WOD_TYPES, Exercise, SetEntry, WodResult
from views.common import DECIMAL_FILTER, fmt_num, parse_float, parse_int

# Cor e sigla de cada tipo de série no selo à esquerda da linha.
KIND_STYLE = {
    "normal": (theme.SURFACE_ALT, theme.TEXT),
    WARMUP: (theme.WARNING, "#231F1C"),
    "falha": ("#C62828", ft.Colors.WHITE),
    "drop": ("#6A1B9A", ft.Colors.WHITE),
}
KIND_ORDER = ["normal", WARMUP, "falha", "drop"]
KIND_SHORT = {WARMUP: "A", "falha": "F", "drop": "D"}


def _round_plate(value: float, step: float = 2.5) -> float:
    return round(value / step) * step


def planned_sets(ex: Exercise) -> list[SetEntry]:
    """Séries previstas pela ficha: aquecimento em rampa (40-80% da carga) + séries válidas."""
    out: list[SetEntry] = []
    n = max(0, ex.warmup_sets)
    for i in range(n):
        pct = 0.4 + 0.4 * (i + 1) / (n + 1) if n > 1 else 0.5
        out.append(SetEntry(reps=ex.reps, weight=_round_plate(ex.weight * pct), kind=WARMUP))
    out.extend(SetEntry(reps=ex.reps, weight=ex.weight) for _ in range(max(1, ex.sets)))
    return out


def set_labels(sets: list[SetEntry]) -> list[str]:
    """Sigla de cada série: aquecimento = A, válidas numeradas 1..n (falha/drop com sufixo)."""
    labels, n = [], 0
    for st in sets:
        if st.kind == WARMUP:
            labels.append("A")
            continue
        n += 1
        labels.append(f"{n}{KIND_SHORT.get(st.kind, '')}")
    return labels


def sets_text(sets: list[SetEntry]) -> str:
    """Resumo compacto: '40×12 A · 80×8 · 80×8 · 82,5×6 F'."""
    parts = []
    for st in sets:
        tag = f" {KIND_SHORT[st.kind]}" if st.kind in KIND_SHORT else ""
        parts.append(f"{fmt_num(st.weight)}×{st.reps}{tag}")
    return " · ".join(parts)


def open_session_dialog(
    page: ft.Page,
    ex: Exercise,
    initial: list[SetEntry],
    on_save: Callable[[list[SetEntry]], None],
) -> None:
    """Editor das séries do dia. Toque no selo da série para trocar o tipo."""
    entries: list[dict] = [{"kind": s.kind, "w": fmt_num(s.weight), "r": str(s.reps)} for s in initial]
    rows = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, height=300)
    error = ft.Text("", color="#EF5350", size=12, visible=False)
    state = {"shown": False}  # .page levanta erro antes do diálogo abrir

    def sync_from_fields() -> None:
        for e in entries:
            e["w"] = e["wf"].value
            e["r"] = e["rf"].value

    def cycle(i: int) -> None:
        sync_from_fields()
        k = entries[i]["kind"]
        entries[i]["kind"] = KIND_ORDER[(KIND_ORDER.index(k) + 1) % len(KIND_ORDER)] if k in KIND_ORDER else "normal"
        rebuild()

    def remove(i: int) -> None:
        sync_from_fields()
        entries.pop(i)
        rebuild()

    def add(kind: str) -> None:
        sync_from_fields()
        same = [e for e in entries if (e["kind"] == WARMUP) == (kind == WARMUP)]
        base = same[-1] if same else (entries[-1] if entries else {"w": fmt_num(ex.weight), "r": str(ex.reps)})
        new = {"kind": kind, "w": base["w"], "r": base["r"]}
        if kind == WARMUP:
            # Aquecimento entra antes da primeira série válida.
            idx = next((i for i, e in enumerate(entries) if e["kind"] != WARMUP), len(entries))
            entries.insert(idx, new)
        else:
            entries.append(new)
        rebuild()

    def rebuild() -> None:
        sets = [SetEntry(reps=0, weight=0, kind=e["kind"]) for e in entries]
        labels = set_labels(sets)
        controls = []
        for i, e in enumerate(entries):
            bg, fg = KIND_STYLE.get(e["kind"], KIND_STYLE["normal"])
            e["wf"] = ft.TextField(
                value=e["w"],
                suffix="kg",
                dense=True,
                width=96,
                keyboard_type=ft.KeyboardType.NUMBER,
                input_filter=DECIMAL_FILTER,
                text_align=ft.TextAlign.RIGHT,
            )
            e["rf"] = ft.TextField(
                value=e["r"],
                suffix="rep",
                dense=True,
                width=80,
                keyboard_type=ft.KeyboardType.NUMBER,
                input_filter=ft.NumbersOnlyInputFilter(),
                text_align=ft.TextAlign.RIGHT,
            )
            controls.append(
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Text(labels[i], color=fg, weight=ft.FontWeight.W_700),
                            bgcolor=bg,
                            width=40,
                            height=40,
                            border_radius=20,
                            alignment=ft.Alignment.CENTER,
                            tooltip=SET_KINDS.get(e["kind"], e["kind"]) + " (toque para trocar)",
                            on_click=lambda _, i=i: cycle(i),
                            ink=True,
                        ),
                        e["wf"],
                        e["rf"],
                        ft.IconButton(
                            ft.Icons.CLOSE, icon_color=theme.TEXT_MUTED, icon_size=18, on_click=lambda _, i=i: remove(i)
                        ),
                    ],
                    spacing=6,
                )
            )
        rows.controls = controls
        rows.height = min(300, len(controls) * 46 + 4)
        if state["shown"]:
            rows.update()

    def save(_) -> None:
        sync_from_fields()
        sets = [
            SetEntry(reps=parse_int(e["r"], 0, 0, 999), weight=max(0.0, parse_float(e["w"])), kind=e["kind"])
            for e in entries
        ]
        sets = [s for s in sets if s.reps > 0]
        if not any(not s.is_warmup for s in sets):
            error.value = "Registre pelo menos uma série válida (fora o aquecimento)."
            error.visible = True
            error.update()
            return
        page.pop_dialog()
        on_save(sets)

    rebuild()
    state["shown"] = True
    legend = ft.Text(
        "Toque no círculo para trocar: 1 normal · A aquecimento · F falha · D drop. Aquecimento não entra no dashboard.",
        color=theme.TEXT_MUTED,
        size=12,
    )
    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text(ex.name),
            content=ft.Column(
                [
                    legend,
                    rows,
                    ft.Row(
                        [
                            ft.TextButton("Aquecimento", icon=ft.Icons.WHATSHOT, on_click=lambda _: add(WARMUP)),
                            ft.TextButton("Série", icon=ft.Icons.ADD, on_click=lambda _: add("normal")),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    error,
                ],
                tight=True,
                spacing=8,
                width=320,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton("Salvar", on_click=save,
                                style=ft.ButtonStyle(bgcolor=theme.ACCENT, color=ft.Colors.WHITE)),
            ],
        )
    )


def open_wod_dialog(page: ft.Page, on_save: Callable[[dict], None], last: WodResult | None = None) -> None:
    """Placar do WOD no formato do tipo escolhido (tempo, rounds + reps, carga)."""
    wod_type = ft.Dropdown(
        label="Formato",
        value=last.wod_type if last else "for_time",
        options=[ft.DropdownOption(key=k, text=v) for k, v in WOD_TYPES.items()],
        width=320,
    )
    t_min = ft.TextField(label="Tempo (min)", keyboard_type=ft.KeyboardType.NUMBER,
                         input_filter=ft.NumbersOnlyInputFilter(), expand=True)
    t_sec = ft.TextField(label="Tempo (seg)", keyboard_type=ft.KeyboardType.NUMBER,
                         input_filter=ft.NumbersOnlyInputFilter(), expand=True)
    rounds = ft.TextField(label="Rounds", keyboard_type=ft.KeyboardType.NUMBER,
                          input_filter=ft.NumbersOnlyInputFilter(), expand=True)
    reps = ft.TextField(label="Reps extras", keyboard_type=ft.KeyboardType.NUMBER,
                        input_filter=ft.NumbersOnlyInputFilter(), expand=True)
    weight = ft.TextField(label="Carga", suffix="kg", keyboard_type=ft.KeyboardType.NUMBER,
                          input_filter=DECIMAL_FILTER, expand=True)
    rx = ft.Switch(label="Rx (como prescrito)", value=last.rx if last else True)
    notes = ft.TextField(
        label="WOD / movimentos / adaptações",
        value=last.notes if last else "",
        multiline=True,
        min_lines=2,
        max_lines=5,
    )
    time_row = ft.Row([t_min, t_sec], spacing=12)
    count_row = ft.Row([rounds, reps], spacing=12)
    weight_row = ft.Row([weight])

    def apply_type(_=None) -> None:
        t = wod_type.value
        time_row.visible = t == "for_time"
        count_row.visible = t in ("amrap", "emom", "intervalado")
        reps.label = "Reps extras" if t == "amrap" else "Reps totais"
        weight_row.visible = t == "carga"
        if shown["v"]:
            for c in (time_row, count_row, weight_row):
                c.update()

    shown = {"v": False}
    wod_type.on_select = apply_type
    apply_type()
    shown["v"] = True

    def save(_) -> None:
        page.pop_dialog()
        t = wod_type.value or "for_time"
        on_save(
            dict(
                wod_type=t,
                time_sec=(parse_int(t_min.value, 0, 0, 999) * 60 + parse_int(t_sec.value, 0, 0, 59))
                if t == "for_time" else 0,
                rounds=parse_int(rounds.value, 0, 0, 999) if count_row.visible else 0,
                reps=parse_int(reps.value, 0, 0, 9999) if count_row.visible else 0,
                weight=max(0.0, parse_float(weight.value)) if t == "carga" else 0.0,
                rx=bool(rx.value),
                notes=notes.value or "",
            )
        )

    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text("Resultado do WOD"),
            content=ft.Column(
                [wod_type, time_row, count_row, weight_row, rx, notes],
                tight=True,
                spacing=12,
                width=320,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton("Salvar", on_click=save,
                                style=ft.ButtonStyle(bgcolor=theme.ACCENT, color=ft.Colors.WHITE)),
            ],
        )
    )
