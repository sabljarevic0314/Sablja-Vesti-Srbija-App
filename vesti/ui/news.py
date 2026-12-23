"""The article lists: Top stories, Latest, In depth, Saved and Search."""

import asyncio
import time

import flet as ft

from .. import sources, store
from ..config import PHONE, SECTIONS, TOPICS
from ..text import fold
from .core import BOLD, CARD, CARD_HI, ELLIPSIS, MUTED, PRIMARY, TEXT, age, day, dot, empty, muted, pill, plural

PAGE = 16 if PHONE else 50               # rows at first; a phone adds the next ones as you scroll down
CARD_H, LEAD_H, PIC_H = 352, 330, 190
ROW_H, DAY_H, GAP = 96, 30, 6           # the compact list beside an open article: fixed heights, so a row can be scrolled to


class ListView:
    """Base: topic chips on top, a lazily built list below. Subclasses say what to list."""
    CHIPS = True

    def __init__(self, app):
        self.app = app
        self.section = "All"
        self.shown = PAGE
        self.titles = {}                 # article id -> title control, to dim it once read
        self.marks = {}                  # article id -> bookmark button
        self.rows = {}                   # article id -> compact row, to highlight the open one
        self.all = []                    # everything listed, shown or not yet
        self.order = []                  # what ← and → step through in the reader
        self.chips = ft.Row([], spacing=6, scroll=ft.ScrollMode.AUTO)
        self.list = self._new_list()
        self.body = ft.Container(self.list, expand=True)
        top = [ft.Container(self.chips, padding=ft.Padding.only(left=16, right=16, bottom=8))] if self.CHIPS else []
        self.control = ft.Column([*self.extra_top(), *top, self.body], spacing=0, expand=True)

    def _new_list(self):
        self.pos = self.back = 0         # scrolled to; where to return when the article closes
        return ft.ListView(expand=True, spacing=10, padding=ft.Padding.only(left=16, right=16, bottom=20, top=2),
                           on_scroll=self.scrolled, scroll_interval=300 if PHONE else 100, cache_extent=900 if PHONE else None)

    def scrolled(self, e):
        self.pos = e.pixels
        ft.context.mark_update_called()  # nothing changed: without this Flet goes through the whole page on every event
        if self.app.phone and self.shown < len(self.all) and e.max_scroll_extent - e.pixels < 2000:
            self.more()

    async def scroll(self, to, duration=0):
        self.app.page.update()
        await asyncio.sleep(0.05)        # once the new rows are laid out
        await self.list.scroll_to(offset=to, duration=duration)

    def extra_top(self):
        return []

    def pick(self, name):
        self.restart(name)
        self.show()
        self.app.page.update()

    def restart(self, section="All"):
        self.section, self.shown = section, PAGE
        self.list = self._new_list()     # a fresh list starts at the top

    def more(self, e=None):
        start = self.shown
        self.shown += PAGE
        if self.app.phone:
            self.list.controls.pop()     # the button
            self.list.controls.extend(self.phone_rows(start))
            self.list.update()
            return
        self.show()
        self.app.page.update()

    def show(self):
        self.titles, self.marks, self.rows = {}, {}, {}
        if self.CHIPS:
            self.chips.controls = self.topics()
        items = self.all = self.items()
        if not items:
            self.order = []
            self.body.content = self.nothing()
            return
        self.list.spacing = GAP if self.app.compact else 10
        self.list.controls = (self.phone_rows() if self.app.phone else self.rows_by_day(items) if self.app.compact
                              else self.build(items))
        self.body.content = self.list
        if self.app.compact and self.app.reader.a is not None:
            self.select(self.app.listed(self.app.reader.a))

    def topics(self):
        names, rest = ["All", *SECTIONS], []
        if self.app.compact:                      # what fits, the others under Još
            n = 3 if self.app.list_width() < 460 else 4
            names, rest = names[:n], names[n:]
            if self.section in rest:
                rest = [names[-1], *[s for s in rest if s != self.section]]
                names[-1] = self.section
        out = [ft.Chip(label=ft.Text(TOPICS[s], size=13), selected=s == self.section, show_checkmark=False,
                       on_select=lambda e, s=s: self.pick(s)) for s in names]
        if rest:
            out.append(ft.PopupMenuButton(ft.Container(ft.Row([ft.Text("Još", size=13), ft.Icon(ft.Icons.EXPAND_MORE, size=16)],
                                                              spacing=2, tight=True), padding=ft.Padding.symmetric(horizontal=8, vertical=6)),
                                          tooltip="Ostale teme", padding=0,
                                          items=[ft.PopupMenuItem(TOPICS[s], height=40, on_click=lambda e, s=s: self.pick(s)) for s in rest]))
        return out

    def select(self, aid):
        """Highlight the open article's compact row. Returns how far down the list it is (None: not listed)."""
        for i, r in self.rows.items():
            if i == aid:
                r.bgcolor, self.titles[i].color = CARD_HI, TEXT
            elif r.bgcolor:                       # the one open until now
                r.bgcolor, self.titles[i].color = None, MUTED
        if aid not in self.rows:
            return None
        y = 0
        for c in self.list.controls:
            if c is self.rows[aid]:
                return y
            y += c.height + GAP

    def nothing(self):
        if not sources.enabled():
            return empty(ft.Icons.RSS_FEED, "Nijedan medij nije uključen", "Izaberite medije koje želite da pratite.",
                         ft.FilledButton("Izaberi medije", on_click=lambda e: self.app.show("Sources")))
        if self.app.busy and not self.app.arts:
            return empty(ft.Icons.NEWSPAPER, "Preuzimam vesti", "Prvi put to traje nekoliko sekundi.",
                         ft.ProgressRing(width=26, height=26, stroke_width=3))
        if self.section != "All":
            return empty(ft.Icons.INBOX_OUTLINED, f"{TOPICS[self.section]}: trenutno nema vesti", "Izaberite drugu temu iznad.")
        return empty(ft.Icons.INBOX_OUTLINED, "Još nema vesti", "Proverite internet vezu i izabrane medije u odeljku Mediji, "
                     "pa pritisnite Osveži.", ft.FilledButton("Osveži", icon=ft.Icons.REFRESH, on_click=self.app.refresh_click))

    # ----- pieces -----
    def headline(self, a, size, lines, **kw):
        t = ft.Text(a["title"], size=size, weight=ft.FontWeight.W_600, max_lines=lines, overflow=ELLIPSIS,
                    color=MUTED if a["read"] else TEXT, **kw)
        self.titles[a["id"]] = t
        return t

    def mark(self, a):
        b = ft.IconButton(ft.Icons.BOOKMARK if a["saved"] else ft.Icons.BOOKMARK_BORDER, icon_size=18, tooltip="Sačuvaj za kasnije",
                          icon_color=PRIMARY if a["saved"] else MUTED, on_click=lambda e: self.app.toggle_saved(a),
                          width=32, height=32, padding=0)
        self.marks[a["id"]] = b
        return b

    def meta(self, a, *extra):
        src = self.app.source(a)
        bits = [dot(src), ft.Text(src.name, size=12, weight=ft.FontWeight.W_600, no_wrap=True), muted(age(a["ts"]), no_wrap=True)]
        return ft.Row([*bits, *extra], spacing=7, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def count(self, a):
        n = len({x["source"] for x in self.app.group_of(a)})
        return [pill(plural(n, "medij", "medija", "medija"), ft.Icons.LAYERS_OUTLINED)] if n > 1 else []

    def phone_row(self, a):
        src = self.app.source(a)
        return ft.Container(ft.Row([
            ft.Column([ft.Row([dot(src), ft.Text(src.name, size=12, weight=ft.FontWeight.W_600, no_wrap=True, overflow=ELLIPSIS,
                                                 expand=True, expand_loose=True), muted(age(a["ts"]), no_wrap=True)], spacing=7),
                       self.headline(a, 16, 3),
                       ft.Row([*self.count(a), muted(TOPICS[a["section"]] if a["section"] else "", no_wrap=True, overflow=ELLIPSIS,
                                                     expand=True), self.mark(a)], spacing=8)], spacing=4, expand=True),
            self.app.pics.box(a["image"], src, size=self.PIC, width=108, height=88, radius=10)],
            spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            padding=ft.Padding.only(left=12, right=12, top=12, bottom=6), border_radius=16, bgcolor=CARD, ink=True,
            on_click=lambda e: self.app.open(a))

    def row(self, a):
        """Compact row: picture, headline, start of the text."""
        if self.app.phone:
            return self.phone_row(a)
        sec = [muted(f"· {TOPICS[a['section']]}", no_wrap=True, overflow=ELLIPSIS, expand=True)] if a["section"] else []
        return ft.Container(ft.Row([
            self.app.pics.box(a["image"], self.app.source(a), size=(340, 220), width=170, height=110, radius=10),
            ft.Column([self.meta(a, *self.count(a), *sec), self.headline(a, 16, 2),
                       muted(a["summary"], 13, max_lines=2, overflow=ELLIPSIS)], spacing=5, expand=True),
            self.mark(a)], spacing=14, vertical_alignment=ft.CrossAxisAlignment.START),
            padding=10, border_radius=16, bgcolor=CARD, ink=True, on_click=lambda e: self.app.open(a))

    PIC = (340, 220)                     # picture size this view already has, so shrinking the list downloads nothing

    def small(self, a, pic):
        """Row of the compact list."""
        src, wide = self.app.source(a), self.app.list_width() >= 460
        sec = [muted(f"· {TOPICS[a['section']]}", no_wrap=True)] if a["section"] and wide else []
        meta = ft.Row([dot(src), ft.Text(src.name, size=12, weight=ft.FontWeight.W_600, no_wrap=True, overflow=ELLIPSIS, expand=True,
                                         expand_loose=True), muted(age(a["ts"]), no_wrap=True), *self.count(a), *sec], spacing=7)
        r = ft.Container(ft.Row([
            self.app.pics.box(a["image"], src, size=pic, width=96, height=72, radius=9),
            ft.Column([meta, self.headline(a, 15, 2)], spacing=5, expand=True, alignment=ft.MainAxisAlignment.CENTER)], spacing=14),
            height=ROW_H, padding=12, border_radius=14, ink=True, on_click=lambda e: self.app.open(a))
        self.rows[a["id"]] = r
        return r

    def tile(self, a):
        return ft.Container(ft.Column([
            self.app.pics.box(a["image"], self.app.source(a), size=(570, 270), height=PIC_H),
            ft.Container(ft.Column([ft.Container(ft.Column([self.headline(a, 15, 3), muted(a["summary"], 12.5, max_lines=2, overflow=ELLIPSIS)],
                                                           spacing=4), expand=True, clip_behavior=ft.ClipBehavior.HARD_EDGE),
                                    ft.Row([ft.Container(self.meta(a), expand=True, clip_behavior=ft.ClipBehavior.HARD_EDGE),
                                            *self.count(a), self.mark(a)], spacing=4)], spacing=4),
                         padding=ft.Padding.only(left=14, right=8, top=10, bottom=6), expand=True)], spacing=0),
            height=CARD_H, border_radius=16, bgcolor=CARD, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, ink=True, expand=True,
            on_click=lambda e: self.app.open(a))

    def rows_by_day(self, items):
        out, last, compact = [], None, self.app.compact
        for a in items[:self.shown]:
            d = day(a["ts"])
            if d != last and compact:
                out.append(ft.Container(ft.Text(d, size=14, weight=BOLD), height=DAY_H, padding=ft.Padding.only(left=12),
                                        alignment=ft.Alignment.CENTER_LEFT))
                last = d
            elif d != last:
                out.append(ft.Container(ft.Text(d, size=14, weight=BOLD), padding=ft.Padding.only(left=4, top=6 if out else 0)))
                last = d
            out.append(self.small(a, self.PIC) if compact else self.row(a))
        if len(items) > self.shown:
            out.append(ft.Row([ft.OutlinedButton("Prikaži još", icon=ft.Icons.EXPAND_MORE, on_click=self.more)],
                              alignment=ft.MainAxisAlignment.CENTER))
        self.order = items[:self.shown]
        return out

    def build(self, items):
        return self.rows_by_day(items)

    BY_DAY = True

    def phone_rows(self, start=0):
        """Rows from number start to self.shown, and a button while there are more."""
        out, last = [], day(self.all[start - 1]["ts"]) if start else None
        for a in self.all[start:self.shown]:
            if self.BY_DAY and day(a["ts"]) != last:
                last = day(a["ts"])
                out.append(ft.Container(ft.Text(last, size=14, weight=BOLD), padding=ft.Padding.only(left=4, top=6 if start or out else 0)))
            out.append(self.row(a) if self.BY_DAY else ft.Row([self.tile(a)]))
        if len(self.all) > self.shown:
            out.append(ft.Row([ft.OutlinedButton("Prikaži još", icon=ft.Icons.EXPAND_MORE, on_click=self.more)],
                              alignment=ft.MainAxisAlignment.CENTER))
        self.order = self.all[:self.shown]
        return out

    def by_section(self, items):
        return [a for a in items if self.section in ("All", a["section"])]


class TopView(ListView):
    """What most outlets are writing about, newest and widest coverage first."""
    TITLE = "Glavne vesti"

    def items(self):
        ranked = []
        for g in self.app.groups:
            secs = [a["section"] for a in g if a["section"]]
            sec = max(set(secs), key=secs.count) if secs else ""
            if self.section not in ("All", sec):
                continue
            outlets = {a["source"] for a in g}
            hours = (time.time() - sum(a["ts"] for a in g) / len(g)) / 3600
            if len(outlets) < 2 or hours > 48:
                continue
            ranked.append((len(outlets) * 0.5 ** (hours / 10), g))
        ranked.sort(key=lambda t: -t[0])
        if len(ranked) < 12 and self.section != "All":      # a quiet topic: add single-outlet stories
            have = {id(g) for _, g in ranked}
            ranked += [(0, g) for g in sorted(self.app.groups, key=lambda g: -g[0]["ts"])
                       if id(g) not in have and g[0]["section"] == self.section][:24]
        return [self.app.best(g) for _, g in ranked[:49]]

    drawn = 0                            # columns on screen now
    BY_DAY = False

    def phone_rows(self, start=0):
        self.drawn = self.cols()
        if self.drawn > 1:               # a tablet, or a phone on its side: the grid, all at once
            self.shown = len(self.all)
            return self.build(self.all)
        return super().phone_rows(start)

    PIC = (570, 270)

    def rows_by_day(self, items):
        """Compact list: by importance, as in the grid, so without days."""
        lead = self.first(items) if self.cols() > 1 else None
        self.order = [lead, *[a for a in items if a is not lead]] if lead else items
        return [self.small(a, (1120, 630) if a is lead else self.PIC) for a in self.order]

    @staticmethod
    def first(items):
        return next((a for a in items[:3] if a["image"]), items[0])

    def cols(self):
        if self.app.phone:
            return 1 if self.app.width < 620 else 2
        w = self.app.width - 88 - 184
        return 1 if w < 620 else 2 if w < 950 else 3 if w < 1600 else 4

    def build(self, items):
        lead = self.first(items)
        rest = [a for a in items if a is not lead]
        self.order, n = [lead, *rest], self.cols()
        self.drawn = n
        out = [self.lead(lead)] if n > 1 else []
        rest = rest if n > 1 else self.order
        for i in range(0, len(rest), n):
            r = [self.tile(a) for a in rest[i:i + n]]
            out.append(ft.Row(r + [ft.Container(expand=True) for _ in range(n - len(r))], spacing=12))
        return out

    def lead(self, a):
        others = [x for x in self.app.one_each(a) if x["source"] != a["source"]][:3]
        lines = [ft.Row([dot(self.app.source(x)), muted(f"{self.app.source(x).name}: {x['title']}", 12.5, max_lines=1,
                                                        overflow=ELLIPSIS, expand=True)], spacing=7) for x in others]
        return ft.Container(ft.Row([
            self.app.pics.box(a["image"], self.app.source(a), size=(1120, 630), expand=11, height=LEAD_H),
            ft.Container(ft.Column([
                self.meta(a, *self.count(a)), self.headline(a, 22, 3),
                muted(a["summary"], 13.5, max_lines=3, overflow=ELLIPSIS), ft.Container(expand=True), *lines], spacing=8),
                expand=10, height=LEAD_H, padding=18)], spacing=0),
            border_radius=16, bgcolor=CARD, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, ink=True, height=LEAD_H,
            on_click=lambda e: self.app.open(a))


class LatestView(ListView):
    """Everything as it comes in. A story several outlets carry is one row (Settings can switch that off)."""
    TITLE = "Najnovije"

    def items(self):
        if self.app.outlet:
            arts = self.app.mine
        else:
            arts = [g[0] for g in self.app.groups] if store.S("group") else self.app.arts
        return sorted(self.by_section(arts), key=lambda a: -a["ts"])

    def nothing(self):
        if self.app.outlet and self.section == "All" and not self.app.busy:
            return empty(ft.Icons.INBOX_OUTLINED, "Nema ničega iz ovog medija", f"U poslednja {store.keep_days()} dana nije ništa objavio.")
        return super().nothing()


class DeepView(ListView):
    """Investigative outlets only, so CINS, BIRN and KRIK don't drown in the daily news."""
    TITLE = "Istraživanja"
    CHIPS = False

    def extra_top(self):
        self.about = muted("", 13)
        return [ft.Container(self.about, padding=ft.Padding.only(left=20, right=16, bottom=10))]

    def show(self):
        names = [s.name for s in self.app._srcs.values() if s.deep and s.enabled]
        names = " i ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
        self.about.value = (f"Istraživačke priče i provere činjenica iz poslednja {store.keep_days()} dana: {names}. Ovi mediji objavljuju ređe, "
                            "pa im se tekstovi lako izgube među dnevnim vestima." if names else "")
        super().show()

    def items(self):
        return self.app.deep

    def nothing(self):
        if self.app.busy and not self.app.arts:
            return super().nothing()
        return empty(ft.Icons.TRAVEL_EXPLORE, "Nema istraživanja", f"U poslednja {store.keep_days()} dana nije ništa objavljeno. Proverite i da li su "
                     "CINS, BIRN, KRIK, Istinomer i Raskrikavanje uključeni u odeljku Mediji.")


class SavedView(ListView):
    TITLE = "Sačuvano"
    CHIPS = False

    def items(self):
        return self.app.prepare(store.saved())

    def nothing(self):
        return empty(ft.Icons.BOOKMARK_BORDER, "Još ništa nije sačuvano",
                     "Pritisnite obeleživač na članku da ga sačuvate ovde. Sačuvani članci se ne brišu i otvaraju se bez interneta.")


class SearchView(ListView):
    TITLE = "Pretraga"
    CHIPS = False

    def __init__(self, app):
        self.found, self.query, self._n, self._index = [], "", 0, None
        super().__init__(app)

    def extra_top(self):
        self.field = ft.TextField(prefix_icon=ft.Icons.SEARCH, dense=True,
                                  border_radius=20, on_change=self.typed, on_submit=self.typed, autofocus=True,
                                  content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                                  on_focus=lambda e: self.app.typing(True), on_blur=lambda e: self.app.typing(False))
        self.info = muted("", 12)
        return [ft.Container(ft.Column([self.field, self.info], spacing=6,
                                       horizontal_alignment=ft.CrossAxisAlignment.STRETCH), padding=ft.Padding.only(left=16, right=16, bottom=8))]

    def items(self):
        return self.found

    def forget(self):
        """New articles arrived: search them too next time."""
        self._index = None

    def show(self):
        self.field.hint_text = f"Pretražite sve članke iz poslednja {store.keep_days()} dana"
        super().show()
        n = len(self.found)
        self.info.value = plural(n, "članak", "članka", "članaka") if self.query else ""

    def nothing(self):
        if self.query:
            return empty(ft.Icons.SEARCH_OFF, "Nema rezultata", "Probajte kraću reč. Može ćirilica ili latinica, sa kvačicama ili bez njih.")
        return empty(ft.Icons.SEARCH, "Pretražite vesti", "Upišite ime, mesto ili temu. Može ćirilica ili latinica, sa kvačicama ili bez njih.")

    async def typed(self, e):
        self.query = (self.field.value or "").strip()
        self._n += 1
        n = self._n
        await asyncio.sleep(0.25)
        if n != self._n:
            return                                   # still typing
        words = fold(self.query).split()

        def look():
            if self._index is None:
                self._index = [(fold(a["title"] + " " + a["summary"]), a) for a in store.everything()]
            return self.app.prepare([dict(a) for t, a in self._index if all(w in t for w in words)][:400]) if words else []
        found = await asyncio.to_thread(look)
        if n == self._n:
            self.found, self.shown = found, PAGE
            self.list = self._new_list()
            self.show()
            self.app.page.update()
