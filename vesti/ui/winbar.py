"""Minimize, maximize and close in the app's own top row: the Windows title bar is hidden, so the window is one piece."""

import webbrowser

import flet as ft

from ..config import KOFI


def button_style(close: bool = False) -> ft.ButtonStyle:
    """A plain icon that gets a clearly visible box under the mouse, red for close."""
    over, down = (("#E81123", "#B00D1B") if close else
                  (ft.Colors.with_opacity(0.24, ft.Colors.ON_SURFACE), ft.Colors.with_opacity(0.36, ft.Colors.ON_SURFACE)))
    state, ink = ft.ControlState, ft.Colors.ON_SURFACE
    hot = ft.Colors.WHITE if close else ink
    return ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), overlay_color=ft.Colors.TRANSPARENT, padding=0,
                          bgcolor={state.PRESSED: down, state.HOVERED: over, state.DEFAULT: ft.Colors.TRANSPARENT},
                          icon_color={state.PRESSED: hot, state.HOVERED: hot, state.DEFAULT: ink})


def app_buttons(updates, flip):
    """Donate, updates, light or dark: the same three, in this order, in every Sablja app."""
    return ft.Row([ft.IconButton(ft.Icons.FAVORITE, icon_color="#ff5e5b", tooltip="Podržite aplikaciju na Ko-fi (otvara pregledač)",
                                 on_click=lambda e: webbrowser.open(KOFI)),
                   ft.IconButton(ft.Icons.SYSTEM_UPDATE_ALT, tooltip="Ažuriranje", on_click=updates.window),
                   ft.IconButton(ft.Icons.CONTRAST, tooltip="Svetla ili tamna tema", on_click=flip)], spacing=4, tight=True)


def window_buttons(page):
    w = page.window

    def mini(e):
        w.minimized = True
        page.update()

    def zoom(e):
        if w.full_screen:
            w.full_screen = False
        else:
            w.maximized = not w.maximized
        page.update()

    async def close(e):
        await w.close()
    return ft.Row([ft.Container(width=1, height=22, bgcolor=ft.Colors.OUTLINE_VARIANT, margin=ft.Margin.symmetric(horizontal=4)),
                   *[ft.IconButton(icon, icon_size=18, tooltip=tip, on_click=fn, width=36, height=36,
                                   style=button_style(tip == "Zatvori")) for icon, tip, fn in (
                       (ft.Icons.REMOVE, "Umanji", mini), (ft.Icons.CROP_SQUARE, "Uvećaj", zoom), (ft.Icons.CLOSE, "Zatvori", close))]],
                  spacing=2, tight=True)
