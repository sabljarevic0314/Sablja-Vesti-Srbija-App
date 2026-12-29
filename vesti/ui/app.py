"""App shell: nav rail, header, refreshing, and the data every view shares."""

import asyncio
import sys
import time
from collections import Counter
from pathlib import Path

import flet as ft

from .. import article, feeds, sources, store
from ..config import APP_NAME, PHONE, REFRESH
from ..text import cluster, fold, guess_sections, latin
from .core import BOLD, MUTED, PRIMARY, Pics, TEXT, age, apply_theme, dot, muted, plural
from .news import DeepView, LatestView, SavedView, SearchView, TopView
from .reader import Reader
from .settings import SettingsView
from .sources_view import SourcesView
from .updates import Updates
from .welcome import welcome
from .winbar import app_buttons, window_buttons

NAV = [("Top", ft.Icons.LOCAL_FIRE_DEPARTMENT_OUTLINED, ft.Icons.LOCAL_FIRE_DEPARTMENT),
       ("Latest", ft.Icons.NEWSPAPER_OUTLINED, ft.Icons.NEWSPAPER),
       ("In depth", ft.Icons.TRAVEL_EXPLORE_OUTLINED, ft.Icons.TRAVEL_EXPLORE),
       ("Saved", ft.Icons.BOOKMARK_BORDER, ft.Icons.BOOKMARK),
       ("Search", ft.Icons.SEARCH, ft.Icons.SEARCH),
       ("Sources", ft.Icons.RSS_FEED_OUTLINED, ft.Icons.RSS_FEED)]
VIEWS = {"Top": TopView, "Latest": LatestView, "In depth": DeepView, "Saved": SavedView, "Search": SearchView,
         "Sources": SourcesView, "Settings": SettingsView}
LABEL = {"Top": "Glavno", "Latest": "Najnovije", "In depth": "Istraživanja", "Saved": "Sačuvano", "Search": "Pretraga",
         "Sources": "Mediji"}
NEWS = ("Top", "Latest", "In depth")
RAIL_W, SIDE_W = 88, 184
WITH_SIDE = ("Top", "Latest")      # views that show the outlet list
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets"
UNKNOWN = sources.S("?", "Uklonjen medij", sources.MINE, "#7f8894")


class App:
    phone = False                     # PhoneApp (phone.py) is the Android shell

    def __init__(self, page):
        self.page = page
        self.pics = Pics(page)
        self.updates = Updates(self)
        self.arts, self.groups, self.deep, self.counts = [], [], [], Counter()
        self._gid, self._srcs = {}, sources.all_sources()
        self.errors, self.busy, self.updated = {}, False, store.meta("updated", 0)
        self.waiting = None               # freshly loaded data held back so the list doesn't jump while you read
        self._typing = False
        self.resized = None               # window width from the last resize: page.width still holds the old one during the event
        self.layout = "full"              # the list: full, compact (beside an open article) or hidden (behind it)
        self.cur = None
        self.fresh = set()                # views built from the data as it is now (PhoneApp keeps them)
        self.outlet, self.mine = None, []  # the outlet picked in the sidebar, and its articles

    @property
    def width(self):
        return self.resized or self.page.width or 1320

    @property
    def compact(self):
        return self.layout == "compact"

    # ----- data -----
    def source(self, a):
        return self._srcs.get(a["source"], UNKNOWN)

    def group_of(self, a):
        return self._gid.get(a["id"], [a])

    def one_each(self, a):
        """The story's newest article from each outlet."""
        seen = {}
        for x in self.group_of(a):
            seen.setdefault(x["source"], x)
        return list(seen.values())

    def best(self, g):
        """Which outlet's version stands for a story: one with a picture, then the newest."""
        return min(g, key=lambda a: (not a["image"], -a["ts"]))

    @staticmethod
    def prepare(arts):
        """Settings applied to rows from the database: script, muted words, sponsored articles."""
        words = [fold(w) for w in store.S("muted")]
        out = []
        for a in arts:
            if not a["saved"]:
                if a["promo"] and store.S("hide_promo"):
                    continue
                if words and any(w in fold(a["title"] + " " + a["summary"]) for w in words):
                    continue
            if store.S("latin"):
                a["title"], a["summary"] = latin(a["title"]), latin(a["summary"])
            if a["image"] == "none":
                a["image"] = ""
            out.append(a)
        return out

    def _outlet_articles(self, sid, arts):
        """One outlet's articles as far back as they are kept, sharing the rows (read marks, groups) already loaded."""
        if not sid:
            return []
        have = {a["id"]: a for a in arts}
        mine = [have.get(a["id"], a) for a in self.prepare(store.recent([sid], store.keep_days() * 24, 2000))]
        guess_sections(arts + [a for a in mine if a["id"] not in have])
        return mine

    def _compute(self):
        on, picked = sources.enabled(), self.outlet
        arts = self.prepare(store.recent(on, store.keep_days() * 24))
        groups = cluster(arts)
        guess_sections(arts, groups)
        have = {a["id"]: a for a in arts}
        deep = [have.get(a["id"], a) for a in
                self.prepare(store.recent([k for k, s in on.items() if s.deep], store.keep_days() * 24, 400))]
        return dict(arts=arts, groups=groups, deep=deep, picked=picked,
                    mine=self._outlet_articles(picked, arts), counts=Counter(a["source"] for a in arts),
                    _gid={a["id"]: g for g in groups for a in g}, _srcs=sources.all_sources())

    def _use(self, data):
        if data["picked"] != self.outlet:             # another outlet was picked while this was loading
            data = {**data, "mine": self.mine}
        self.__dict__.update(data)
        self.waiting = None
        self.fresh.clear()
        self.errors = {k: e for k, e in self.errors.items() if k in self._srcs and self._srcs[k].enabled}
        if self.outlet and not self.source({"source": self.outlet}).enabled:
            self.outlet, self.mine = None, []         # it was switched off under Sources
        self.views["Search"].forget()

    def _apply(self, data):
        self._use(data)
        self.draw()

    async def pick_outlet(self, sid):
        """Sidebar: show only this outlet (None: all of them), as a Latest list."""
        self.outlet = sid
        mine = await asyncio.to_thread(self._outlet_articles, sid, self.arts)
        if self.outlet != sid:
            return                                    # clicked another one meanwhile
        self.mine = mine
        v = self.views["Latest" if sid else self.cur]
        v.restart()
        self.fresh -= {"Latest", self.cur}
        self.show("Latest" if sid else self.cur)
        self.page.update()

    async def reload(self):
        self._apply(await asyncio.to_thread(self._compute))
        self.page.update()

    async def refresh(self, only=None, quiet=False):
        """Fetch news. quiet (the timer): when you're reading a list, offer the new stories instead of moving it."""
        if self.busy:
            if only is None:
                return
            while self.busy:
                await asyncio.sleep(0.2)
        self.busy = True
        self.status()
        if not self.arts:
            self.fresh.clear()
            self.draw()
        self.page.update()
        try:
            srcs = only or list(sources.enabled().values())
            new, errors = await asyncio.to_thread(feeds.refresh, srcs)
            self.errors = {**{k: v for k, v in self.errors.items() if k not in {s.id for s in srcs}}, **errors}
            if len(errors) < len(srcs) and not only:
                self.updated = time.time()
                store.set_meta("updated", self.updated)
            await asyncio.to_thread(self.pics.trim)
            data = self.waiting                       # nothing new: no need to group everything again
            if new or only or not self.arts:
                data = await asyncio.to_thread(self._compute)
        finally:
            self.busy = False
        if quiet and self.arts and self.cur in NEWS:
            if new:
                self.waiting = data
        else:
            if data:
                self._apply(data)
            else:
                self.fresh.clear()                    # "pre 5 min" moves on
                self.draw()
            if errors and len(errors) == len(srcs):
                self.toast("Sajtovi sa vestima nisu dostupni. Proverite internet vezu.", error=True)
        self.status()
        self.page.update()
        found = await asyncio.to_thread(article.fill_images, [s.id for s in srcs])
        if any(found.values()):
            for lst in (self.arts, self.deep, self.mine, *((self.waiting[k] for k in ("arts", "deep", "mine")) if self.waiting else ())):
                for a in lst:
                    a["image"] = found.get(a["id"]) or a["image"]
            self.fresh.clear()
            if self.reader.a is None and not quiet:   # else shown the next time a list is opened
                self.draw()
                self.page.update()

    async def refresh_click(self, e=None):
        await self.refresh()

    async def timer(self):
        while True:
            every = REFRESH.get(store.S("refresh"), 10)
            if every and time.time() - self.updated > every * 60 and not self.busy:
                try:
                    tried = time.time()
                    await self.refresh(quiet=True)
                    if self.updated < tried:
                        await asyncio.sleep(120)      # offline: don't hammer
                except Exception as ex:
                    print("refresh:", ex, file=sys.stderr)
                    await asyncio.sleep(60)
            self.status()
            try:
                self.page.update()
            except RuntimeError as ex:
                if "destroyed session" in str(ex):
                    return                            # window closed
            await asyncio.sleep(20)

    # ----- shell -----
    def build(self):
        page = self.page
        page.title, page.padding, page.spacing = APP_NAME, 0, 0
        apply_theme(page)
        self.views = {k: V(self) for k, V in VIEWS.items()}
        self.reader = Reader(self)
        logo = ASSETS / "logo.png"
        self.rail = ft.NavigationRail(
            selected_index=0, label_type=ft.NavigationRailLabelType.ALL, min_width=RAIL_W, bgcolor=ft.Colors.TRANSPARENT,
            destinations=[ft.NavigationRailDestination(icon=i, selected_icon=s, label=LABEL[n]) for n, i, s in NAV], expand=True,
            on_change=lambda e: self.show(NAV[e.control.selected_index][0]),
            leading=ft.Container(ft.Image(src=logo.read_bytes(), width=44, height=44) if logo.exists() else None,
                                 padding=ft.Padding.only(top=10, bottom=6)))
        self.title = ft.Text("", size=22, weight=BOLD, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.new_b = ft.FilledButton("", icon=ft.Icons.ARROW_UPWARD, visible=False, on_click=self.take_waiting)
        self.note = muted("")
        self.ring = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=False)
        self.refresh_b = ft.IconButton(ft.Icons.REFRESH, tooltip="Osveži (F5)", on_click=self.refresh_click)
        self.win = window_buttons(page)               # the article's bar has them while it is open
        self.tools = app_buttons(self.updates, self.flip)
        header = ft.Container(ft.Row([
            ft.WindowDragArea(ft.Container(self.title, padding=ft.Padding.only(left=4)), expand=True), self.new_b, self.note,
            self.ring, self.refresh_b,
            ft.IconButton(ft.Icons.FULLSCREEN, tooltip="Ceo ekran (F11)", on_click=lambda e: self.toggle_full()),
            ft.IconButton(ft.Icons.SETTINGS_OUTLINED, tooltip="Podešavanja", on_click=lambda e: self.show("Settings")), self.tools, self.win],
            spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.Padding.only(left=16, right=10, top=6, bottom=4))
        self.body = ft.Container(expand=True)
        self.outlets = ft.ListView(expand=True, spacing=2, padding=ft.Padding.only(left=10, right=6, bottom=16))
        self.side = ft.Container(self.outlets, width=SIDE_W)
        self.main = ft.Column([header, ft.Row([self.side, self.body], spacing=0, expand=True,
                                              vertical_alignment=ft.CrossAxisAlignment.STRETCH)], spacing=0, expand=True)
        page.add(ft.Row([ft.Container(ft.Column([self.rail]), width=RAIL_W), ft.VerticalDivider(width=1), self.main,
                         self.reader.control], spacing=0, expand=True))
        page.on_keyboard_event = self.on_key
        page.on_resize = self.on_resize
        self.show("Top")

    def show(self, name):
        if self.waiting and name in NEWS:
            self._use(self.waiting)
        self.cur, self._typing = name, False
        names = [n for n, _, _ in NAV]
        self.rail.selected_index = names.index(name) if name in names else None
        if self.reader.a is not None:
            self.close_reader(update=False)
        if hasattr(self.views[name], "pos"):
            self.views[name].pos = 0                  # a list put back on screen starts at the top
        self.draw()
        if name == "Search":
            self.page.run_task(self.focus_search)

    async def focus_search(self):
        await asyncio.sleep(0.1)                      # once the field is on screen
        await self.views["Search"].field.focus()

    def draw(self):
        v = self.views[self.cur]
        one = self.outlet if self.cur == "Latest" else None
        self.title.value = self.source({"source": one}).name if one else v.TITLE
        self.draw_outlets(one)
        v.show()
        self.body.content = v.control
        self.status()

    def draw_outlets(self, one):
        def item(sid, mark, name):
            on = sid == one
            return ft.Container(ft.Row([mark, ft.Text(name, size=13, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS, expand=True,
                                                      weight=ft.FontWeight.W_600 if on else None, color=TEXT if on else MUTED)],
                                       spacing=10), padding=ft.Padding.symmetric(horizontal=10, vertical=8), border_radius=10,
                                bgcolor=ft.Colors.SECONDARY_CONTAINER if on else None, ink=True,
                                on_click=lambda e: self.page.run_task(self.pick_outlet, sid))
        srcs = [s for s in self._srcs.values() if s.enabled]
        self.outlets.controls = [item(None, ft.Icon(ft.Icons.LAYERS_OUTLINED, size=14, color=PRIMARY), "Svi mediji"),
                                 *[item(s.id, ft.Container(dot(s, 10), width=14, alignment=ft.Alignment.CENTER), s.name) for s in srcs]]
        self.fit_side()

    def fit_side(self):
        """The outlet list steps aside while an article is open, unless the window is wide."""
        roomy = not self.reader.control.visible or self.width >= 1500
        on = self.cur in WITH_SIDE and roomy
        # not side.visible: taking it out of the row would rebuild the list beside it, back at the top
        self.outlets.visible, self.side.width = on, SIDE_W if on else 0

    def status(self):
        n = 0
        if self.waiting:
            known = {a["id"] for a in self.arts}
            n = sum(a["id"] not in known for a in self.waiting["arts"])
        self.new_b.visible, self.new_b.content = n > 0, plural(n, "nov članak", "nova članka", "novih članaka")
        self.ring.visible, self.refresh_b.visible = self.busy, not self.busy
        self.note.value = "Preuzimam vesti" if self.busy else f"Osveženo {age(self.updated)}" if self.updated else ""
        if self.errors and not self.busy:
            k = len(self.errors)
            self.note.value += " · " + plural(k, "medij ne odgovara", "medija ne odgovaraju", "medija ne odgovara")
            self.note.tooltip = "\n".join(f"{self._srcs[i].name}: {e}" for i, e in self.errors.items() if i in self._srcs)
        else:
            self.note.tooltip = None
        self.note.visible = self.width >= 900 if not self.compact else (self.main_width() >= 600 and not self.new_b.visible and not self.errors)

    def take_waiting(self, e=None):
        if self.waiting:
            v = self.views[self.cur]
            if hasattr(v, "_new_list"):
                v.list = v._new_list()                # new stories are at the top
            self._apply(self.waiting)

    # ----- reading -----
    def open(self, a, jump=False):
        """jump: also bring its row into view (stepping with the arrows)."""
        if not a["read"]:
            a["read"] = 1
            store.mark(a["id"], "read", True)
        for v in self.views.values():
            t = getattr(v, "titles", {}).get(a["id"])
            if t is not None:
                t.color = MUTED
        v, was = self.views[self.cur], self.compact
        self.reader.control.visible = True
        self.fit_reader()
        self.page.run_task(self.reader.open, a)
        if self.compact:
            y = v.select(self.listed(a))
            if y is not None and (jump or not was):
                self.page.run_task(v.scroll, max(0, y - 110), 200 if was else 0)

    def fit_reader(self):
        """Lay out list and article for this window: the list full, compact beside the article, or hidden behind it."""
        r, v, was = self.reader.control, self.views[self.cur], self.layout
        self.layout = "full" if not r.visible else "compact" if self.width >= 1080 else "hidden"
        self.main.visible = self.layout != "hidden"
        self.win.visible = self.tools.visible = self.layout == "full"
        self.fit_side()
        self.main.expand = r.expand = 1
        if self.compact:                              # shares, not a fixed width: that would rebuild the list, back at the top
            self.main.expand = self.main_width()
            r.expand = max(1, int(self.width) - RAIL_W - self.main.expand)
        self.status()
        if was == self.layout or not hasattr(v, "pos"):
            return
        if was == "full":
            v.back = v.pos
        if self.main.visible:
            v.show()
            y = v.back if self.layout == "full" else v.select(self.listed(self.reader.a)) if self.reader.a else None
            if y is not None:
                self.page.run_task(v.scroll, y if self.layout == "full" else max(0, y - 110))

    def main_width(self):
        return self.list_width() + self.side.width

    def list_width(self):
        return int(max(360, min(520, (self.width - RAIL_W) * 0.33)))

    def listed(self, a):
        """The id under which the list on screen shows this article (perhaps another outlet's version), or None."""
        ids = [x["id"] for x in getattr(self.views[self.cur], "order", [])]
        same = {x["id"] for x in self.group_of(a)}
        return a["id"] if a["id"] in ids else next((i for i in ids if i in same), None)

    def close_reader(self, update=True):
        self.reader.a = None
        self.reader.control.visible = False
        if update:
            self.fit_reader()
        else:                                         # another view is about to be drawn
            self.layout, self.main.visible, self.main.expand = "full", True, 1
            self.win.visible = self.tools.visible = True
        if self.cur == "Saved" and update:
            self.draw()                               # drop articles un-saved while reading

    def step(self, by):
        order, a = getattr(self.views[self.cur], "order", []), self.reader.a
        here = self.listed(a)
        at = next((i for i, x in enumerate(order) if x["id"] == here), None)
        if at is not None and 0 <= at + by < len(order):
            self.open(order[at + by], jump=True)

    def toggle_saved(self, a):
        a["saved"] = int(not a["saved"])
        store.mark(a["id"], "saved", a["saved"])
        self.fresh.discard("Saved")
        for v in self.views.values():
            b = getattr(v, "marks", {}).get(a["id"])
            if b is not None:
                b.icon = ft.Icons.BOOKMARK if a["saved"] else ft.Icons.BOOKMARK_BORDER
                b.icon_color = PRIMARY if a["saved"] else MUTED
        for lst in (self.arts, self.deep, self.mine):            # Saved and Search hold their own copies
            for x in lst:
                if x["id"] == a["id"]:
                    x["saved"] = a["saved"]
        if self.reader.a is not None and self.reader.a["id"] == a["id"]:
            self.reader.a["saved"] = a["saved"]
            self.reader.marks()
        elif self.cur == "Saved":
            self.draw()
        self.toast("Sačuvano" if a["saved"] else "Uklonjeno iz sačuvanih")
        if a["saved"]:
            self.page.run_task(asyncio.to_thread, lambda: self.pics.keep(a, article.keep(a)))

    # ----- small things -----
    def restyle(self):
        apply_theme(self.page)

    def flip(self, e=None):
        store.setv("theme", "Black" if store.S("theme") == "White" else "White")
        self.restyle()
        if self.cur == "Settings":
            self.draw()                               # its theme list shows the new choice
        self.page.update()

    def typing(self, on):
        self._typing = on

    def toast(self, msg, error=False):
        self.page.show_dialog(ft.SnackBar(ft.Text(msg), bgcolor=ft.Colors.RED_700 if error else None, duration=2200,
                                          behavior=ft.SnackBarBehavior.FLOATING, width=420, persist=False))

    def toggle_full(self):
        w = self.page.window
        w.full_screen = not w.full_screen

    def on_resize(self, e):
        self.resized = e.width
        v = self.views[self.cur]
        if self.cur == "Top" and not self.compact and v.cols() != v.drawn:
            v.show()
        self.fit_reader()
        self.page.update()

    def on_key(self, e):
        if e.key == "F5":
            self.page.run_task(self.refresh)
        elif e.key == "F11":
            self.toggle_full()
        elif e.key == "F" and e.ctrl:
            self.show("Search")
        elif self.reader.a is not None:
            if e.key == "Escape":
                self.close_reader()
            elif e.key in ("Arrow Left", "Arrow Right") and not self._typing:
                self.step(-1 if e.key == "Arrow Left" else 1)


def shell(page):
    if PHONE:
        from .phone import PhoneApp
        return PhoneApp(page)
    w = page.window
    w.min_width, w.min_height, w.width, w.height = 760, 560, 1320, 860
    w.title_bar_hidden = w.title_bar_buttons_hidden = True        # winbar.py has our own buttons
    if (ASSETS / "icon.ico").exists():
        w.icon = str(ASSETS / "icon.ico")
    if store.S("start_fullscreen"):
        w.full_screen = True
    return App(page)


async def main(page: ft.Page):
    app = shell(page)
    await welcome(page)
    app.busy = not store.meta("updated")              # first run: show that it is loading, not "no news"
    app.build()
    page.update()
    page.run_task(app.pics.pump)
    app.busy = False
    await app.reload()
    page.run_task(app.timer)
    if not PHONE:
        page.run_task(app.updates.at_start)
