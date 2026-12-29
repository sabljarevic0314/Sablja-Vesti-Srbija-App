"""New versions (the rows are in settings.py): check, read what is new, download and install (the work is in updater.py)."""

import asyncio
import time
import webbrowser

import flet as ft

from .. import __version__, store, updater


class Updates:
    def __init__(self, app):
        self.app, self.page, self.checking, self.stop = app, app.page, False, False
        self.status, self.status_w = (ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT) for _ in range(2))   # Settings, window
        self.open = False                             # the window is showing

    def say(self, text):
        self.status.value = self.status_w.value = text
        self.page.update()

    async def at_start(self):
        await asyncio.to_thread(updater.tidy)
        if store.S("update_auto") and not 0 <= time.time() - store.meta("update_checked", 0) < updater.DAY:
            await asyncio.sleep(3)
            await self.check(quiet=True)

    async def check(self, e=None, quiet=False):
        """Quiet: say nothing unless there is a new version."""
        if self.checking:
            return
        self.checking = True
        self.say("Proveravam GitHub…")
        try:
            info = await asyncio.to_thread(updater.latest)
        except Exception as ex:
            self.say(f"Provera nije uspela: {ex}")
            return
        finally:
            self.checking = False
        store.set_meta("update_checked", time.time())
        if not updater.newer(info["tag"]):
            self.say("Imate najnoviju verziju.")
            return
        self.say(f"Verzija {info['tag'].lstrip('v')} je dostupna.")
        if self.open:
            self.page.pop_dialog()                    # the Updates window makes way
        self.offer(info)

    def window(self, e=None):
        def switch(e):
            store.setv("update_auto", bool(e.control.value))

        def closed(e):
            self.open = False
        self.open, self.status_w.value = True, ""
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Ažuriranje", size=20), on_dismiss=closed,
            content=ft.Column([
                ft.Text(f"Instalirana verzija: {__version__}"), self.status_w,
                ft.Switch(label="Jednom dnevno, pri pokretanju, proveri da li postoji nova verzija", value=bool(store.S("update_auto")),
                          on_change=switch),
                ft.Text("Provera samo pita GitHub koja je najnovija verzija. Ništa se ne instalira bez vaše potvrde.", size=13,
                        color=ft.Colors.ON_SURFACE_VARIANT)], tight=True, width=520, spacing=10),
            actions=[ft.TextButton("Zatvori", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Otvori stranu izdanja", on_click=self.release_page),
                     ft.FilledButton("Proveri sada", icon=ft.Icons.REFRESH, on_click=self.check)]))
        self.page.update()

    def release_page(self, e=None):
        webbrowser.open(updater.REPO + "/releases/latest")

    def offer(self, info):
        can = updater.installed() and bool(info["asset"])

        async def install(e):
            self.page.pop_dialog()
            await self.install(info)
        note = ("Instalacija se preuzima i proverava, pa se aplikacija zatvori i ponovo otvori. Vesti i podešavanja ostaju." if can else
                "Ova kopija nije instalirana, pa ne može sama da se ažurira. Preuzmite novu sa strane izdanja.")
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Verzija {info['tag'].lstrip('v')} je dostupna", size=20),
            content=ft.Column([
                ft.Text(f"Imate verziju {__version__}.", size=13),
                ft.Container(ft.Column([ft.Markdown(info["notes"] or "Šta je novo piše na strani izdanja.", selectable=True)],
                                       scroll=ft.ScrollMode.AUTO), height=240, padding=12, border_radius=10,
                             bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST),
                ft.Text(note, size=13, color=ft.Colors.ON_SURFACE_VARIANT)], tight=True, width=560, spacing=10),
            actions=[ft.TextButton("Kasnije", on_click=lambda e: self.page.pop_dialog()),
                     (ft.TextButton if can else ft.FilledButton)("Otvori stranu izdanja", on_click=self.release_page),
                     *([ft.FilledButton("Ažuriraj", icon=ft.Icons.DOWNLOAD, on_click=install)] if can else [])]))
        self.page.update()

    async def install(self, info):
        bar, text = ft.ProgressBar(value=0, width=420), ft.Text("", size=13)
        loop, self.stop = asyncio.get_running_loop(), False

        def show(done, total):
            bar.value, text.value = done / total, f"{done / 1e6:.0f} / {total / 1e6:.0f} MB"
            self.page.update()

        def step(done, total):
            loop.call_soon_threadsafe(show, done, total)
            return not self.stop

        def stop(e):
            self.stop = True
        self.page.show_dialog(ft.AlertDialog(modal=True, title=ft.Text("Preuzimam novu verziju", size=20),
                                             content=ft.Column([bar, text], tight=True, spacing=10),
                                             actions=[ft.TextButton("Prekini", on_click=stop)]))
        try:
            path = await asyncio.to_thread(updater.download, info, step)
            updater.install(path)
        except Exception as ex:
            self.page.pop_dialog()
            if not isinstance(ex, updater.Stopped):
                self.app.toast(f"Ažuriranje nije uspelo: {ex}", error=True)
            self.page.update()
            return
        await self.page.window.close()
