"""Settings, laid out like the other Sablja apps."""

import asyncio
import os

import flet as ft

from .. import __version__, sources, store
from ..config import APP_NAME, DATA, KEEP_SR, REFRESH_SR
from .core import BOLD, PRIMARY, card, muted


class SettingsView:
    TITLE = "Podešavanja"

    def __init__(self, app):
        self.app = app
        self.control = ft.ListView(expand=True, spacing=12, padding=ft.Padding.only(left=16, right=16, bottom=20))

    def show(self):
        self.control.controls = [self.look(), self.news(), *([] if self.app.phone else [self.updates()]), self.data()]

    def section(self, name, icon, *rows):
        return card(ft.Row([ft.Icon(icon, color=PRIMARY), ft.Text(name, size=16, weight=BOLD)]), *rows)

    def row(self, label, control, hint=None):
        return ft.Row([ft.Text(label, width=220), control, *([muted(hint)] if hint else [])],
                      vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)

    def dropdown(self, key, values, width=200, after=None):
        def ch(e):
            store.setv(key, e.control.value)
            if after:
                after()
        return ft.Dropdown(value=str(store.S(key)), options=[ft.DropdownOption(key=k, text=t) for k, t in values.items()], width=width, dense=True,
                           on_select=ch)

    def switch(self, key, label, reload=False):
        async def ch(e):
            store.setv(key, bool(e.control.value))
            if reload:
                await self.app.reload()
        if self.app.phone:                       # a switch's own label never wraps
            return ft.Row([ft.Text(label, expand=True), ft.Switch(value=bool(store.S(key)), on_change=ch)], spacing=12)
        return ft.Switch(label=label, value=bool(store.S(key)), on_change=ch)

    def look(self):
        return self.section("Izgled", ft.Icons.PALETTE_OUTLINED,
                            self.row("Tema", self.dropdown("theme", {"Black": "Tamna", "White": "Svetla"}, 160, self.app.restyle)),
                            self.switch("latin", "Prikaži ćirilične članke latinicom", reload=True),
                            *([] if self.app.phone else [
                                self.switch("start_fullscreen", "Pokreni preko celog ekrana (F11 uključuje i isključuje)"),
                                muted("Prečice: F5 osveži · Ctrl+F pretraga · ← → prethodni i sledeći članak · Esc zatvori članak")]))

    def news(self):
        field = ft.TextField(label="Sakrij članke koji sadrže", hint_text="npr. rijaliti, horoskop", dense=True, expand=True,
                             value=", ".join(store.S("muted")), on_focus=lambda e: self.app.typing(True),
                             on_blur=lambda e: self.app.typing(False))

        async def save(e):
            words = [w.strip() for w in (field.value or "").split(",") if w.strip()]
            store.setv("muted", words)
            await self.app.reload()
            self.app.toast(f"Sakrivam članke sa rečima: {', '.join(words)}" if words else "Nijedna reč se ne sakriva")
        field.on_submit = save
        return self.section("Vesti", ft.Icons.NEWSPAPER,
                            self.row("Proveravaj vesti na", self.dropdown("refresh", REFRESH_SR), "dok je aplikacija otvorena"),
                            self.switch("group", "Najnovije: vest koju prenosi više medija prikaži jednom", reload=True),
                            self.switch("hide_promo", "Sakrij sponzorisane članke", reload=True),
                            ft.Row([field, ft.FilledButton("Sačuvaj", on_click=save)]),
                            muted("Reči razdvojite zarezom. Važe i nastavci: „horoskop“ sakriva i „horoskopa“."))

    def updates(self):
        up = self.app.updates
        return self.section("Ažuriranje", ft.Icons.SYSTEM_UPDATE_ALT,
                            ft.Row([ft.Text(f"Instalirana verzija: {__version__}"),
                                    ft.FilledButton("Proveri", icon=ft.Icons.REFRESH, on_click=up.check),
                                    ft.OutlinedButton("Strana izdanja", icon=ft.Icons.OPEN_IN_NEW, on_click=up.release_page), up.status],
                                   wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            self.switch("update_auto", "Jednom dnevno, pri pokretanju, proveri da li postoji nova verzija"),
                            muted("Provera samo pita GitHub koja je najnovija verzija. Ništa se ne instalira bez vaše potvrde."))

    async def keep_changed(self):
        """Shorter: clean up now. Longer: read the feeds again for the older articles they still list."""
        longer = store.keep_days() > 2
        self.app.toast(f"Članci i slike čuvaju se {store.keep_days()} dana")
        self.app.page.update()
        await asyncio.to_thread(store.forget_feeds if longer else store.prune)
        await asyncio.to_thread(self.app.pics.trim)
        if longer:
            await self.app.refresh(list(sources.enabled().values()))
        else:
            await self.app.reload()

    def data(self):
        def clear(e):
            self.app.pics.trim(everything=True)
            self.app.toast("Slike su obrisane, osim onih u sačuvanim člancima")
        phone = self.app.phone
        where = "Sve ostaje na ovom telefonu i briše se sa aplikacijom." if phone else f"Sve ostaje na ovom računaru, u folderu {DATA}"
        folder = ft.OutlinedButton("Otvori folder sa podacima", icon=ft.Icons.FOLDER_OPEN, on_click=lambda e: os.startfile(DATA))
        return self.section("Podaci", ft.Icons.STORAGE,
                            self.row("Čuvaj članke i slike", self.dropdown("keep", KEEP_SR, 160,
                                                                           lambda: self.app.page.run_task(self.keep_changed)),
                                     "Starije se samo briše. Sačuvani članci i njihove slike ostaju trajno."),
                            muted(f"{APP_NAME} {__version__}. {where}"),
                            ft.Row([*([] if phone else [folder]),
                                    ft.OutlinedButton("Obriši slike", icon=ft.Icons.DELETE_SWEEP, on_click=clear)], wrap=True))
