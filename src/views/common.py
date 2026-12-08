import flet as ft

import theme


def header(title: str) -> ft.Container:
    return ft.Container(
        content=ft.Text(title, size=24, weight=ft.FontWeight.W_600, color=theme.TEXT),
        padding=ft.Padding.only(left=20, right=20, top=16, bottom=8),
    )


def empty_state(icon: ft.IconData, message: str) -> ft.Container:
    return ft.Container(
        content=ft.Column(
            [
                ft.Icon(icon, size=56, color=theme.TEXT_MUTED),
                ft.Text(message, color=theme.TEXT_MUTED, text_align=ft.TextAlign.CENTER),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
        ),
        alignment=ft.Alignment.CENTER,
        expand=True,
        padding=32,
    )


DECIMAL_FILTER = ft.InputFilter(regex_string=r"^\d*[.,]?\d{0,2}$", allow=True, replacement_string="")


def fmt_num(value: float) -> str:
    """62.5 -> '62,5'; 60.0 -> '60'."""
    return f"{value:g}".replace(".", ",")


def parse_float(text: str | None, default: float = 0.0) -> float:
    try:
        return float((text or "").replace(",", "."))
    except ValueError:
        return default


def parse_int(text: str | None, default: int = 0, minimum: int = 0, maximum: int = 9999) -> int:
    try:
        value = int(text or default)
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def number_field(label: str, value, suffix: str = "", decimal: bool = False, width: float | None = None) -> ft.TextField:
    return ft.TextField(
        label=label,
        value=fmt_num(value) if decimal else str(value),
        suffix=suffix,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=DECIMAL_FILTER if decimal else ft.NumbersOnlyInputFilter(),
        width=width,
        expand=width is None,
    )


def toast(page: ft.Page, message: str) -> None:
    page.show_dialog(ft.SnackBar(ft.Text(message), duration=ft.Duration(seconds=2)))


def confirm(page: ft.Page, title: str, message: str, on_yes, yes_label: str = "Excluir") -> None:
    def yes(_):
        page.pop_dialog()
        on_yes()

    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Text(message),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(yes_label, on_click=yes, style=ft.ButtonStyle(bgcolor=ft.Colors.RED_700)),
            ],
        )
    )
