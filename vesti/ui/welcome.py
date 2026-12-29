"""First start: choose the outlets to follow. Nothing is downloaded before that."""

import asyncio

import flet as ft

from .. import sources, store
from ..config import APP_NAME, PHONE
from .core import BOLD, CARD_HI, ELLIPSIS, apply_theme, card, muted, plural
from .winbar import window_buttons


class Welcome:
    def __init__(self, page):
        self.page, self.done = page, asyncio.Event()
        self.every = sources.all_sources()
        self.boxes = {k: ft.Checkbox(value=s.enabled, on_change=self.count) for k, s in self.every.items()}
        self.go = ft.FilledButton("", height=48, expand=True, on_click=self.finish)
        groups = [card(ft.Text(g, size=16, weight=BOLD), ft.ResponsiveRow([self.outlet(s) for s in mine], spacing=10, run_spacing=8))
                  for g in sources.GROUPS if (mine := [s for s in self.every.values() if s.group == g])]
        picks = ft.Row([ft.OutlinedButton("Izaberi sve", on_click=lambda e: self.set(True)),
                        ft.OutlinedButton("Poništi sve", on_click=lambda e: self.set(False))], wrap=True)
        top = [] if PHONE else [ft.Container(ft.Row([ft.WindowDragArea(ft.Container(height=36), expand=True), window_buttons(page)]),
                                             padding=ft.Padding.only(top=6, right=10))]
        self.control = ft.SafeArea(ft.Column([*top,
            ft.ListView([ft.Text("Koje medije želite da pratite?", size=22, weight=BOLD),
                         muted(f"{APP_NAME} preuzima vesti samo iz medija koje izaberete. Izbor kasnije menjate u odeljku Mediji.", 13),
                         picks, *groups], expand=True, spacing=12, padding=16),
            ft.Container(ft.Row([self.go]), padding=ft.Padding.only(left=16, right=16, top=8, bottom=12))],
            spacing=0, expand=True), expand=True)
        self.count()

    def outlet(self, s):
        def tap(e):
            self.boxes[s.id].value = not self.boxes[s.id].value
            self.count()
        return ft.Container(ft.Row([
            ft.Container(ft.Text(s.name[0], size=15, weight=BOLD, color="#ffffff"), width=34, height=34, border_radius=10,
                         bgcolor=s.color, alignment=ft.Alignment.CENTER),
            ft.Text(s.name, size=14, weight=ft.FontWeight.W_600, no_wrap=True, overflow=ELLIPSIS, expand=True), self.boxes[s.id]],
            spacing=10), padding=ft.Padding.only(left=10, right=6, top=6, bottom=6), border_radius=12, bgcolor=CARD_HI, ink=True,
            on_click=tap, col={"xs": 12, "md": 6, "lg": 4})

    def set(self, on):
        for b in self.boxes.values():
            b.value = on
        self.count()

    def count(self, e=None):
        n = sum(bool(b.value) for b in self.boxes.values())
        self.go.content = f"Nastavi ({plural(n, 'medij', 'medija', 'medija')})" if n else "Izaberite bar jedan medij"
        self.go.disabled = not n

    def finish(self, e=None):
        store.setv("on", {**store.S("on"), **{k: bool(b.value) for k, b in self.boxes.items()}})
        store.set_meta("welcomed", True)
        self.go.disabled = True
        self.done.set()


async def welcome(page):
    """Show it once, and wait for the choice."""
    if store.meta("welcomed"):
        return
    page.title, page.padding = APP_NAME, 0
    apply_theme(page)
    w = Welcome(page)
    page.add(w.control)
    await w.done.wait()
    page.controls.clear()
