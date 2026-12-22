"""Sources: switch outlets on and off, add any other RSS feed."""

import asyncio
import hashlib
from types import SimpleNamespace
from urllib.parse import urlsplit

import flet as ft

from .. import feeds, sources, store
from .core import BOLD, CARD_HI, MUTED, card, muted, plural

HINT = {sources.CRITICAL: "Nezavisne redakcije i istraživački mediji.",
        sources.BUSINESS: "Specijalizovani mediji.",
        sources.OTHER: "Državni, provladini, tabloidni i opšti mediji. Isključeni su dok ih ne uključite.",
        sources.MINE: "Mediji koje ste sami dodali."}


class SourcesView:
    TITLE = "Mediji"

    def __init__(self, app):
        self.app = app
        self.control = ft.ListView(expand=True, spacing=12, padding=ft.Padding.only(left=16, right=16, bottom=20))
        focus = dict(on_focus=lambda e: app.typing(True), on_blur=lambda e: app.typing(False))
        self.url = ft.TextField(label="Adresa sajta ili RSS-a", dense=True, expand=True, on_submit=self.add, **focus)
        self.name = ft.TextField(label="Naziv (nije obavezno)", dense=True, width=200, on_submit=self.add, **focus)
        self.msg = muted("")

    def show(self):
        out = []
        for g in sources.GROUPS:
            mine = [s for s in sources.all_sources().values() if s.group == g]
            if not mine:
                continue
            out.append(card(ft.Text(g, size=16, weight=BOLD), muted(HINT[g]),
                            ft.ResponsiveRow([self.outlet(s) for s in mine], spacing=10, run_spacing=8)))
        out.append(card(ft.Text("Dodajte još jedan medij", size=16, weight=BOLD),
                        ft.Row([self.url, self.name, ft.FilledButton("Dodaj", icon=ft.Icons.ADD, on_click=self.add)]), self.msg))
        self.control.controls = out

    def outlet(self, s):
        err = self.app.errors.get(s.id) if s.enabled else None
        site = urlsplit(s.feeds[0][0]).netloc.removeprefix("www.")
        n = self.app.counts.get(s.id, 0)
        note = err or (plural(n, "članak", "članka", "članaka") + " za 3 dana" if s.enabled else site)
        end = []
        if s.group == sources.MINE:
            end.append(ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=20, tooltip="Ukloni", on_click=lambda e: self.remove(s)))
        return ft.Container(ft.Row([
            ft.Container(ft.Text(s.name[0], size=15, weight=BOLD, color="#ffffff"), width=34, height=34, border_radius=10,
                         bgcolor=s.color, alignment=ft.Alignment.CENTER),
            ft.Column([ft.Text(s.name, size=14, weight=ft.FontWeight.W_600, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                       ft.Text(note, size=11, color=ft.Colors.ERROR if err else MUTED, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS, tooltip=err)], spacing=1, expand=True),
            *end, ft.Switch(value=s.enabled, on_change=lambda e: self.app.page.run_task(self.toggle, s, bool(e.control.value)))],
            spacing=10), padding=ft.Padding.only(left=10, right=6, top=6, bottom=6), border_radius=12, bgcolor=CARD_HI,
            col={"xs": 12, "md": 6, "lg": 4})

    async def toggle(self, s, on):
        store.setv("on", {**store.S("on"), s.id: on})
        self.show()
        self.app.page.update()
        if on:
            await self.app.refresh([s])
        else:
            await self.app.reload()

    async def remove_now(self, s):
        store.setv("custom", [c for c in store.S("custom") if c["id"] != s.id])
        await self.app.reload()

    def remove(self, s):
        self.app.page.run_task(self.remove_now, s)

    async def add(self, e):
        url = (self.url.value or "").strip()
        if not url:
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        self.msg.value = "Tražim RSS"
        self.app.page.update()
        base = url.rstrip("/")
        found = why = None
        for u in dict.fromkeys([url, base + "/feed/", base + "/rss", base + "/rss.xml", base + "/feed.xml"]):
            try:
                if await asyncio.to_thread(feeds.fetch, SimpleNamespace(id="test", kind="rss", tags=True), u, None):
                    found = u
                    break
            except Exception as ex:
                why = why or feeds.explain(ex)
        if not found:
            self.msg.value = f"Na toj adresi nema RSS-a sa vestima ({why or 'nema novih članaka'}). Probajte tačnu RSS adresu sajta."
            self.app.page.update()
            return
        store.set_meta("feed:" + found, {})          # so the real fetch isn't answered "unchanged"
        if any(u == found for s in sources.all_sources().values() for u, _ in s.feeds):
            self.msg.value = "Taj medij je već na listi iznad."
            self.app.page.update()
            return
        name = (self.name.value or "").strip() or urlsplit(found).netloc.removeprefix("www.")
        sid = "my-" + hashlib.sha1(found.encode()).hexdigest()[:10]
        store.setv("custom", [*store.S("custom"), {"id": sid, "name": name, "url": found}])
        self.url.value = self.name.value = ""
        self.msg.value = f"Dodato: {name}."
        await self.app.refresh([sources.all_sources()[sid]])
