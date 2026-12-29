"""The reading panel: takes most of the window beside a compact list (all of it in a narrow window)."""

import asyncio
import webbrowser
from urllib.parse import urlsplit

import flet as ft

from .. import article, store
from ..config import TOPICS
from ..text import latin
from .core import BOLD, CARD, CARD_HI, ELLIPSIS, LINE, MUTED, PRIMARY, dot, full_date, muted, plural
from .winbar import window_buttons

COLUMN = 740                         # the text never gets wider than this
MOST_PICS = 25                       # pictures shown inside one article
HOSTS = {"youtube.com": "YouTube", "facebook.com": "Facebook", "vimeo.com": "Vimeo", "dailymotion.com": "Dailymotion", "tiktok.com": "TikTok", "x.com": "X",
         "instagram.com": "Instagram",
         "rumble.com": "Rumble", "streamable.com": "Streamable"}


class Reader:
    def __init__(self, app):
        self.app = app
        self.a = None
        self.blocks, self.full, self.loading = [], True, False
        self.save_b = ft.IconButton(ft.Icons.BOOKMARK_BORDER, tooltip="Sačuvaj za kasnije",
                                    on_click=lambda e: self.app.toggle_saved(self.a))
        self.bar = self.phone_bar() if app.phone else ft.Container(ft.Row([
            ft.IconButton(ft.Icons.CLOSE, tooltip="Zatvori (Esc)", on_click=lambda e: self.app.close_reader()),
            ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Prethodni članak (←)", on_click=lambda e: self.app.step(-1)),
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Sledeći članak (→)", on_click=lambda e: self.app.step(1)),
            ft.WindowDragArea(ft.Container(height=40), expand=True),
            ft.IconButton(ft.Icons.TEXT_DECREASE, tooltip="Manja slova", on_click=lambda e: self.resize(-1)),
            ft.IconButton(ft.Icons.TEXT_INCREASE, tooltip="Veća slova", on_click=lambda e: self.resize(1)),
            self.save_b,
            ft.FilledTonalButton("Otvori sajt", icon=ft.Icons.OPEN_IN_NEW, on_click=lambda e: self.browser()),
            window_buttons(app.page),
        ], spacing=2), padding=ft.Padding.only(left=8, right=12, top=6, bottom=6))
        self.scroll = ft.Container(expand=True)
        self.control = ft.Container(ft.Column([self.bar, self.scroll], spacing=0), bgcolor=ft.Colors.SURFACE,
                                    border=None if app.phone else ft.Border.only(left=ft.BorderSide(1, LINE)),
                                    expand=app.phone, visible=False)

    def phone_bar(self):
        b = self.app.button
        self.save_b.width = self.save_b.height = 44
        return ft.Container(ft.Row([
            b(ft.Icons.ARROW_BACK, "Nazad", self.app.back), ft.Container(expand=True),
            b(ft.Icons.CHEVRON_LEFT, "Prethodni članak", lambda e: self.app.step(-1)),
            b(ft.Icons.CHEVRON_RIGHT, "Sledeći članak", lambda e: self.app.step(1)),
            b(ft.Icons.TEXT_DECREASE, "Manja slova", lambda e: self.resize(-1)),
            b(ft.Icons.TEXT_INCREASE, "Veća slova", lambda e: self.resize(1)),
            self.save_b, b(ft.Icons.OPEN_IN_NEW, "Otvori sajt", lambda e: self.browser())], spacing=0),
            padding=ft.Padding.symmetric(horizontal=6, vertical=4))

    def browser(self, url=None):
        url = url or self.a["link"]
        if url.startswith(("http://", "https://")):
            if self.app.phone:
                self.app.page.run_task(ft.UrlLauncher().launch_url, url)
            else:
                webbrowser.open(url)

    def video(self, m, src):
        """A card that plays the video in the browser."""
        host = (urlsplit(m.url).hostname or "").removeprefix("www.")
        where = HOSTS.get(host) or (src.name if m.url == self.a["link"] or ".mp4" in m.url or host.startswith("cdn") else host)
        said = host == "x.com" or "instagram.com/p/" in m.url          # a post, which may or may not hold a video
        play = ft.Container(ft.Icon(ft.Icons.PLAY_ARROW_ROUNDED, size=44, color="#ffffff"), width=68, height=68, border_radius=34,
                            bgcolor=ft.Colors.with_opacity(0.65, "#000000"), alignment=ft.Alignment.CENTER)
        top = [ft.Stack([self.app.pics.box(m.poster, src, size=(1121, 630), height=self.pic_h()),
                         ft.Row([play], alignment=ft.MainAxisAlignment.CENTER)], alignment=ft.Alignment.CENTER,
                        fit=ft.StackFit.PASS_THROUGH)] if m.poster else []
        line = ft.Row([ft.Icon(ft.Icons.CHAT_BUBBLE_OUTLINE if said else ft.Icons.PLAY_CIRCLE_OUTLINE, size=20, color=PRIMARY),
                       ft.Text(m.caption or ("Pogledaj objavu" if said else "Pogledaj video"), size=14, weight=ft.FontWeight.W_600,
                               expand=True, max_lines=6, overflow=ELLIPSIS),
                       muted(where), ft.Icon(ft.Icons.OPEN_IN_NEW, size=16, color=MUTED)], spacing=10)
        return ft.Container(ft.Column([*top, ft.Container(line, padding=14)], spacing=0,
                                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                            border_radius=12, bgcolor=CARD, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, ink=True,
                            tooltip="Otvori u pregledaču", on_click=lambda e: self.browser(m.url))

    def pic_h(self):
        """Height of a picture across the column: 340, on a phone in proportion to its width."""
        return max(180, min(340, int((self.app.width - 32) * 0.56))) if self.app.phone else 340

    @staticmethod
    def note(text):
        return ft.Container(ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, size=18, color=MUTED), ft.Text(text, size=13, expand=True)],
                                   spacing=10), padding=12, border_radius=12, bgcolor=CARD)

    def resize(self, by):
        store.setv("text_size", max(13, min(26, store.S("text_size") + by)))
        self.fill(keep=True)
        self.app.page.update()

    def marks(self):
        self.save_b.icon = ft.Icons.BOOKMARK if self.a["saved"] else ft.Icons.BOOKMARK_BORDER
        self.save_b.icon_color = PRIMARY if self.a["saved"] else None

    async def open(self, a):
        self.a, self.blocks, self.full, self.loading = a, [], True, True
        self.fill()
        self.app.page.update()
        blocks, full = await asyncio.to_thread(article.load, a)
        if self.a is not a:
            return                                   # moved on to another article meanwhile
        if store.S("latin"):
            blocks = [(k, t._replace(caption=latin(t.caption)) if k in ("img", "video") else latin(t)) for k, t in blocks]
        self.blocks, self.full, self.loading = blocks, full, False
        self.fill(keep=True)
        self.app.page.update()

    def fill(self, keep=False):
        a, src, n = self.a, self.app.source(self.a), store.S("text_size")
        self.marks()
        body, tall, pics = [], ft.TextStyle(height=1.7), 0

        def intro(t):
            return ft.Text(t, size=n + 2, weight=ft.FontWeight.W_600, selectable=True, style=ft.TextStyle(height=1.55))
        for i, (kind, t) in enumerate(self.blocks):
            if kind == "h":
                body.append(ft.Text(t, size=n + 4, weight=BOLD, selectable=True))
            elif kind == "li":
                body.append(ft.Row([ft.Text("•", size=n, color=PRIMARY, style=tall),
                                    ft.Text(t, size=n, selectable=True, expand=True, style=tall)],
                                   spacing=10, vertical_alignment=ft.CrossAxisAlignment.START))
            elif kind == "quote":
                body.append(ft.Container(ft.Text(t, size=n, italic=True, selectable=True, style=tall), padding=ft.Padding.only(left=18),
                                         border=ft.Border.only(left=ft.BorderSide(3, PRIMARY))))
            elif kind == "img":
                pics += 1
                if pics <= MOST_PICS:
                    body.append(self.app.pics.photo(t.url, t.caption))
            elif kind == "video":
                body.append(self.video(t, src))
            elif i == 0 and len(t) <= 350:
                body.append(intro(t))
            else:
                body.append(ft.Text(t, size=n, selectable=True, style=tall))
        if self.loading:
            body = [intro(a["summary"]),
                    ft.Row([ft.ProgressRing(width=18, height=18, stroke_width=2), muted("Učitavam ceo članak")], spacing=10)]
        elif not self.full:
            body.append(self.note(f"{src.name}: ostatak članka nije dostupan u aplikaciji. Ceo tekst je na sajtu (dugme Otvori sajt)."))
        if pics > MOST_PICS:
            body.append(self.note(f"Na sajtu ima još {plural(pics - MOST_PICS, 'slika', 'slike', 'slika')} (dugme Otvori sajt)."))
        phone = self.app.phone
        if phone and not self.loading:
            body.append(ft.Row([ft.FilledTonalButton("Otvori sajt", icon=ft.Icons.OPEN_IN_NEW, on_click=lambda e: self.browser())]))
        others = [x for x in self.app.group_of(a) if x["id"] != a["id"]]
        cover = []
        if others:
            cover = [ft.Divider(height=20), ft.Text("Kako pišu drugi", size=18, weight=BOLD)]
            for x in others[:14]:
                s = self.app.source(x)
                cover.append(ft.Container(ft.Column([
                    ft.Row([dot(s), ft.Text(s.name, size=12, weight=ft.FontWeight.W_600), muted(f"{full_date(x['ts'])[-5:]}")],
                           spacing=7),
                    ft.Text(x["title"], size=15, max_lines=3, overflow=ELLIPSIS, color=MUTED if x["read"] else None)], spacing=4),
                    padding=12, border_radius=12, bgcolor=CARD, ink=True, on_click=lambda e, x=x: self.app.open(x)))
        pic = [self.app.pics.box(a["image"], src, size=(1120, 630), radius=16, height=self.pic_h())] if a["image"] else []
        inner = ft.Column([
            ft.Row([dot(src, 10), ft.Text(src.name, size=13, weight=BOLD), muted(full_date(a["ts"]), 12),
                    *([muted(f"· {TOPICS[a['section']]}")] if a["section"] else [])], spacing=8, wrap=True,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text(a["title"], size=n * 1.5 if phone else n * 2, weight=BOLD, selectable=True, style=ft.TextStyle(height=1.22)), *pic,
            ft.Container(ft.Column([*body, *cover], spacing=n + 5, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                         padding=ft.Padding.only(top=8))],
            spacing=20, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        wrap = ft.Container(ft.Container(inner, width=COLUMN), alignment=ft.Alignment.TOP_CENTER,
                            padding=ft.Padding.only(left=16 if phone else 32, right=16 if phone else 32, top=8 if phone else 16, bottom=60))
        if keep and self.scroll.content is not None:
            self.scroll.content.controls = [wrap]
        else:
            self.scroll.content = ft.Column([wrap], scroll=ft.ScrollMode.AUTO, expand=True,
                                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
