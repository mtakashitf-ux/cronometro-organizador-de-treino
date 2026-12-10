"""Ponto de entrada do app. Navegação por barra inferior entre as três telas."""

import flet as ft

import theme
from alert_service import AlertService
from database import Database
from notification_service import BackgroundNotifier
from views.history_view import HistoryView
from views.timer_view import TimerView
from views.workouts_view import WorkoutsView


def main(page: ft.Page) -> None:
    page.title = "Treino"
    theme.apply(page)

    db = Database()
    alerts = AlertService()
    notifier = BackgroundNotifier(page)
    # Referência forte: mantém vivos os serviços de áudio e notificação.
    page.data = {"db": db, "alerts": alerts, "notifier": notifier}

    # Todas as views ficam montadas e só a visibilidade muda: o cronômetro
    # continua rodando e atualizando enquanto o usuário está em outra aba.
    def show_tab(idx: int) -> None:
        page.navigation_bar.selected_index = idx
        for i, v in enumerate(views):
            v.visible = i == idx
        if hasattr(views[idx], "refresh"):
            views[idx].refresh()
        page.update()

    def start_rest(seconds: int) -> None:
        timer.start_rest(seconds)
        show_tab(0)

    timer = TimerView(db, alerts, notifier)
    views = [timer, WorkoutsView(db, on_rest=start_rest), HistoryView(db)]
    for i, v in enumerate(views):
        v.visible = i == 0
    body = ft.Stack(views, expand=True)

    def on_lifecycle(e: ft.AppLifecycleStateChangeEvent) -> None:
        timer.on_app_lifecycle(e.state)

    page.on_app_lifecycle_state_change = on_lifecycle

    def on_nav_change(e: ft.Event[ft.NavigationBar]) -> None:
        show_tab(e.control.selected_index)

    page.navigation_bar = ft.NavigationBar(
        selected_index=0,
        bgcolor=theme.SURFACE,
        indicator_color=theme.ACCENT,
        on_change=on_nav_change,
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.TIMER_OUTLINED, selected_icon=ft.Icons.TIMER, label="Timer"),
            ft.NavigationBarDestination(
                icon=ft.Icons.FITNESS_CENTER_OUTLINED, selected_icon=ft.Icons.FITNESS_CENTER, label="Treinos"
            ),
            ft.NavigationBarDestination(icon=ft.Icons.HISTORY, label="Histórico"),
        ],
    )

    page.add(ft.SafeArea(content=body, expand=True))


if __name__ == "__main__":
    ft.run(main)
