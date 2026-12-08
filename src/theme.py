"""Paleta baseada na referência visual (fundo escuro + laranja)."""

import flet as ft

BG = "#231F1C"
SURFACE = "#2E2925"
SURFACE_ALT = "#3A3430"
ACCENT = "#FF5722"
TEXT = "#F2F2F2"
TEXT_MUTED = "#9E9E9E"
REST = "#26A69A"  # fase de descanso
WARNING = "#FFB300"  # fase de preparação


def build_theme() -> ft.Theme:
    return ft.Theme(color_scheme_seed=ACCENT)


def apply(page: ft.Page) -> None:
    page.theme_mode = ft.ThemeMode.DARK
    page.dark_theme = build_theme()
    page.bgcolor = BG
    page.padding = 0
