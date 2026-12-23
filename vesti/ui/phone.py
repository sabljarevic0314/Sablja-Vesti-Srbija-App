"""The phone shell (Android): tabs at the bottom; an article, Mediji and Podešavanja open as pages the back button closes.

Same data, lists and reader as on Windows (`App`). The list under a page is never touched, so it stays where it was.
Every tab stays built once made (`self.fresh`): a tap only changes which one is visible, and sends next to nothing.
"""

import asyncio

import flet as ft

from .app import LABEL, NAV, NEWS, VIEWS, WITH_SIDE, App
from .core import BOLD, ELLIPSIS, PRIMARY, apply_theme, muted
from .reader import Reader

TABS = [n for n in NAV if n[0] != "Sources"]
PAGES = ("Sources", "Settings")


class PhoneApp(App):
    phone = True

    def build(self):
        page = self.page
        page.title, page.padding, page.spacing = "Sablja Vesti", 0, 0
        self.over, self.pushed, self._n = None, None, 0       # the page on top: its name (Sources, Settings) and its View
        apply_theme(page)
        self.views = {k: V(self) for k, V in VIEWS.items()}
        self.reader = Reader(self)
        self.title = ft.Text("", size=21, weight=BOLD, no_wrap=True, overflow=ELLIPSIS)
        self.note = muted("", 11, no_wrap=True, overflow=ELLIPSIS)
        self.new_b = ft.FilledButton("", icon=ft.Icons.ARROW_UPWARD, on_click=self.take_waiting)
        self.new_row = ft.Container(self.new_b, alignment=ft.Alignment.CENTER, padding=ft.Padding.only(bottom=8), visible=False)
        self.ring = ft.Container(ft.ProgressRing(width=18, height=18, stroke_width=2), width=44, height=44,
                                 alignment=ft.Alignment.CENTER, visible=False)
        self.refresh_b = self.button(ft.Icons.REFRESH, "Osveži", self.refresh_click)
        self.filter_b = self.button(ft.Icons.FILTER_LIST, "Izaberi medij", self.choose_outlet)
        header = ft.Container(ft.Row([
            ft.Column([self.title, self.note], spacing=0, expand=True), self.ring, self.refresh_b, self.filter_b,
            self.button(ft.Icons.RSS_FEED, LABEL["Sources"], lambda e: self.show("Sources")),
            self.button(ft.Icons.SETTINGS_OUTLINED, "Podešavanja", lambda e: self.show("Settings"))], spacing=0),
            padding=ft.Padding.only(left=16, right=6, top=6, bottom=6))
        for n, _, _ in TABS:
            self.views[n].control.visible = False
        self.body = ft.Stack([self.views[n].control for n, _, _ in TABS], fit=ft.StackFit.EXPAND, expand=True)
        self._listed, self._warm = None, 0
        self.outlets = ft.ListView(expand=True, spacing=2, padding=ft.Padding.only(left=12, right=12, bottom=16))
        self.side = ft.Container(width=0)                     # the outlets are in a sheet here
        self.sheet = None
        self.main = ft.Column([header, self.new_row, ft.RefreshIndicator(self.body, on_refresh=self.refresh_click, expand=True)],
                              spacing=0, expand=True)
        # no height: Flet would fix the whole bar to it, leaving no room for Android's own buttons below
        self.rail = page.navigation_bar = ft.NavigationBar(
            selected_index=0, label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
            destinations=[ft.NavigationBarDestination(icon=i, selected_icon=s, label=LABEL[n]) for n, i, s in TABS],
            on_change=lambda e: self.show(TABS[e.control.selected_index][0]))
        page.add(ft.SafeArea(self.main, expand=True))
        page.on_view_pop = self.back
        page.on_resize = self.on_resize
        self.show("Top")

    @staticmethod
    def button(icon, tip, click):
        return ft.IconButton(icon, tooltip=tip, on_click=click, width=44, height=44)

    # ----- pages on top -----
    def push(self, control):
        self.pop()
        self._n += 1
        self.pushed = ft.View(route=f"/p{self._n}", controls=[ft.SafeArea(control, expand=True)], padding=0, spacing=0,
                              bgcolor=self.page.bgcolor)
        self.page.views.append(self.pushed)

    def pop(self):
        if self.pushed in self.page.views:
            self.page.views.remove(self.pushed)
        self.pushed = self.over = None

    def back(self, e=None):
        """The phone's back button or gesture, or the arrow at the top."""
        if self.reader.a is not None:
            self.close_reader()
        else:
            self.pop()
            self.draw()                                       # what changed under Mediji or Podešavanja
        self.page.update()

    def show(self, name):
        if name not in PAGES:
            self.pop()
            super().show(name)
            return
        v = self.views[name]
        v.show()
        self.push(ft.Column([ft.Container(ft.Row([self.button(ft.Icons.ARROW_BACK, "Nazad", self.back),
                                                  ft.Text(v.TITLE, size=21, weight=BOLD)], spacing=6),
                                          padding=ft.Padding.only(left=6, right=16, top=6, bottom=6)), v.control],
                            spacing=0, expand=True))
        self.over = name
        self.page.update()

    def draw(self):
        v = self.views[self.cur]
        one = self.outlet if self.cur == "Latest" else None
        self.title.value = self.source({"source": one}).name if one else v.TITLE
        listed = one, [s.id for s in self._srcs.values() if s.enabled]
        if listed != self._listed:
            self._listed = listed
            self.draw_outlets(one)
        self.fit_side()
        self.make(self.cur)
        for n, _, _ in TABS:
            self.views[n].control.visible = n == self.cur
        self.status()
        if self.over:
            self.views[self.over].show()                      # e.g. article counts under Mediji

    def make(self, name):
        if name not in self.fresh:
            self.views[name].show()
            self.fresh.add(name)

    def _apply(self, data):
        super()._apply(data)
        self.page.run_task(self.warm)

    async def warm(self):
        """Build the other news tabs while nothing else happens, so the first tap on them is quick too."""
        self._warm += 1
        mine = self._warm
        for n in NEWS:
            await asyncio.sleep(0.5)
            if mine != self._warm or self.busy or self.pushed:
                return
            if n not in self.fresh:
                self.make(n)
                self.page.update()

    def on_resize(self, e):
        self.resized = e.width
        top = self.views["Top"]
        if top.drawn and top.cols() != top.drawn:
            top.restart(top.section)
            self.fresh.discard("Top")
            self.draw()
        self.page.update()

    def restyle(self):
        super().restyle()
        if self.pushed:
            self.pushed.bgcolor = self.page.bgcolor

    # ----- the outlet list -----
    def fit_side(self):
        on = self.outlet is not None and self.cur == "Latest"
        self.filter_b.visible = self.cur in WITH_SIDE
        self.filter_b.icon = ft.Icons.FILTER_ALT if on else ft.Icons.FILTER_LIST
        self.filter_b.icon_color = PRIMARY if on else None

    def choose_outlet(self, e=None):
        tall = min(38 * len(self.outlets.controls) + 20, (self.page.height or 700) * 0.7)
        self.sheet = ft.BottomSheet(ft.SafeArea(ft.Container(self.outlets, height=tall)),
                                    show_drag_handle=True, draggable=True, scrollable=True)
        self.page.show_dialog(self.sheet)

    async def pick_outlet(self, sid):
        if self.sheet is not None and self.sheet.open:
            self.sheet.open = False
            self.sheet.update()
        await super().pick_outlet(sid)

    # ----- reading -----
    def fit_reader(self):
        if self.reader.control.visible and self.pushed is None:
            self.push(self.reader.control)
        self.status()

    def close_reader(self, update=True):
        self.reader.a = None
        self.reader.control.visible = False
        self.pop()
        if self.cur == "Saved" and update:
            self.draw()

    def status(self):
        super().status()
        self.new_row.visible = self.new_b.visible and self.cur in NEWS

    def toast(self, msg, error=False):
        self.page.show_dialog(ft.SnackBar(ft.Text(msg), bgcolor=ft.Colors.RED_700 if error else None, duration=2200,
                                          behavior=ft.SnackBarBehavior.FLOATING, persist=False))
