"""Theme, small widgets and pictures. Same look as Sablja Manga Reader: nav rail, near-black cards, one accent."""

import asyncio
import hashlib
import io
import threading
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import flet as ft
import requests
from PIL import Image, ImageOps

from ..article import saved_pictures
from ..config import CACHE, HEADERS, PHONE
from ..store import S, keep_days

ACCENT = "#ff7468"
PALETTES = {
    "Black": dict(bg="#0f1012", surface="#16171b", card="#1d1f24", card_hi="#26292f", line="#2a2d33", text="#e7e9ed",
                  muted="#9298a3"),
    "White": dict(bg="#eef0f3", surface="#f7f8fa", card="#ffffff", card_hi="#e3e6eb", line="#d4d8de", text="#1f2126",
                  muted="#5f6570"),
}
MUTED, TEXT, PRIMARY = ft.Colors.ON_SURFACE_VARIANT, ft.Colors.ON_SURFACE, ft.Colors.PRIMARY
CARD, CARD_HI, LINE = ft.Colors.SURFACE_CONTAINER_LOW, ft.Colors.SURFACE_CONTAINER_HIGH, ft.Colors.OUTLINE_VARIANT
BOLD, ELLIPSIS = ft.FontWeight.BOLD, ft.TextOverflow.ELLIPSIS


def apply_theme(page):
    dark = S("theme") != "White"
    p = PALETTES["Black" if dark else "White"]
    scheme = ft.ColorScheme(
        primary=ACCENT if dark else "#b3261e", on_primary="#2b0705" if dark else "#ffffff",
        secondary_container="#4a2622" if dark else "#f6d5d1", on_secondary_container=p["text"],
        surface=p["surface"], on_surface=p["text"], on_surface_variant=p["muted"], surface_container_lowest=p["bg"],
        surface_container_low=p["card"], surface_container=p["card"], surface_container_high=p["card_hi"],
        surface_container_highest=p["card_hi"], outline_variant=p["line"])
    page.theme = page.dark_theme = ft.Theme(color_scheme_seed=ACCENT, color_scheme=scheme)
    page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
    page.bgcolor = p["bg"]


def muted(text, size=12, **kw):
    return ft.Text(text, size=size, color=MUTED, **kw)


def card(*controls, padding=16, **kw):
    return ft.Container(ft.Column(list(controls), spacing=8, tight=True), padding=padding, border_radius=16, bgcolor=CARD, **kw)


def dot(src, size=8):
    return ft.Container(width=size, height=size, border_radius=size, bgcolor=src.color)


def pill(text, icon=None):
    return ft.Container(ft.Row([*([ft.Icon(icon, size=13, color=PRIMARY)] if icon else []),
                                ft.Text(text, size=11, weight=ft.FontWeight.W_600, color=PRIMARY)], spacing=4, tight=True),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3), border_radius=10, bgcolor=CARD_HI)


def empty(icon, title, text, *extra):
    return ft.Container(ft.Column([ft.Icon(icon, size=44, color=MUTED), ft.Text(title, size=18, weight=BOLD),
                                   muted(text, 13, text_align=ft.TextAlign.CENTER), *extra],
                                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER,
                                  spacing=8), alignment=ft.Alignment.CENTER, expand=True, padding=40)


def plural(n, one, few, many):
    """1 članak, 2 članka, 5 članaka."""
    w = one if n % 10 == 1 and n % 100 != 11 else few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many
    return f"{n} {w}"


DAYS = "ponedeljak utorak sreda četvrtak petak subota nedelja".split()
MONTHS = "januar februar mart april maj jun jul avgust septembar oktobar novembar decembar".split()


def age(ts):
    d = max(0, int(time.time() - ts))
    if d < 60:
        return "upravo sada"
    if d < 3600:
        return f"pre {d // 60} min"
    if d < 86400:
        return f"pre {d // 3600} h"
    return "pre " + plural(d // 86400, "dan", "dana", "dana") if d < 7 * 86400 else day(ts)


def day(ts):
    d = datetime.fromtimestamp(ts)
    today = datetime.now().date()
    if d.date() == today:
        return "Danas"
    if d.date() == today - timedelta(days=1):
        return "Juče"
    return f"{DAYS[d.weekday()].capitalize()}, {d.day}. {MONTHS[d.month - 1]}"


def full_date(ts):
    d = datetime.fromtimestamp(ts)
    return f"{DAYS[d.weekday()].capitalize()}, {d.day}. {MONTHS[d.month - 1]} {d.year}, {d:%H:%M}"


class Pics:
    """Pictures: downloaded by worker threads, shrunk to JPEG, cached on disk. A pump puts them on screen in batches.

    The screen gets the file's path and reads it itself; only a browser (tools/preview.py) is sent the bytes.
    """

    def __init__(self, page):
        self.page = page
        self.web = getattr(page, "web", False)
        self.pool = ThreadPoolExecutor(4 if PHONE else 8)
        self.done = deque()
        self.mem = OrderedDict()
        threading.Thread(target=self.trim, daemon=True).start()

    @staticmethod
    def trim(everything=False):
        """Delete pictures past their days (or all), except those in saved articles."""
        oldest = time.time() - keep_days() * 86400
        saved = {hashlib.sha1(u.encode()).hexdigest() for u in saved_pictures()}
        for f in CACHE.glob("*.*"):
            try:
                if f.name.split(".")[0] not in saved and (everything or f.stat().st_mtime < oldest):
                    f.unlink()
            except OSError:
                pass

    @staticmethod
    def _file(url, size, whole=False):
        return CACHE / f"{hashlib.sha1(url.encode()).hexdigest()}.{size[0]}{'w' if whole else ''}.jpg"

    def _src(self, url, size, whole=False):
        """What to give the screen: the file's path, or the bytes when there is no file or a browser shows it."""
        data, f = self._get(url, size, whole), self._file(url, size, whole)
        return data if self.web or not f.exists() else str(f)

    def _ready(self, key, url, size, whole=False):
        """The same, if it takes no waiting."""
        if key in self.mem:
            self.mem.move_to_end(key)
            return self.mem[key]
        f = self._file(url, size, whole)
        return str(f) if not self.web and f.exists() else None

    def _get(self, url, size, whole=False):
        """The picture as JPEG: cropped to size, or (whole) shrunk to fit inside it."""
        f = Pics._file(url, size, whole)
        if f.exists():
            return f.read_bytes()
        r = requests.get(url, headers=HEADERS, timeout=(8, 20))
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content))
        im.draft("RGB", (size[0] * 2, size[1] * 2))
        out = io.BytesIO()
        if whole:
            if im.has_transparency_data:                  # charts and scans: dark text needs a light ground
                im = im.convert("RGBA")
                im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
            im = im.convert("RGB")
            im.thumbnail(size, Image.Resampling.LANCZOS)
        else:
            im = ImageOps.fit(im.convert("RGB"), size, Image.Resampling.LANCZOS, centering=(0.5, 0.35))
        im.save(out, "JPEG", quality=84)
        try:
            CACHE.mkdir(parents=True, exist_ok=True)      # it may have been cleared while the app runs
            tmp = f.with_suffix(f".{threading.get_ident()}.tmp")
            tmp.write_bytes(out.getvalue())
            tmp.replace(f)
        except OSError:
            pass                                          # not cached, still shown
        return out.getvalue()

    def keep(self, a, blocks):
        """Download the pictures of an article being saved, at the sizes the list and the reader use, to have them offline."""
        want = [(a["image"], s, False) for s in ((340, 220), (1120, 630))]
        want += [(t.url, (1120, 900), True) for k, t in blocks if k == "img"][:25]
        want += [(t.poster, (1121, 630), False) for k, t in blocks if k == "video"]
        for url, size, whole in want:
            if url and url != "none":
                try:
                    self._get(url, size, whole)
                except Exception:
                    pass                                  # the text is saved all the same

    def box(self, url, src, size=(560, 315), radius=0, **kw):
        """A picture area. Until (or unless) there is a picture it shows the outlet's name on its colour."""
        c = ft.Container(ft.Text(src.name, size=15, weight=BOLD, color="#ffffff", text_align=ft.TextAlign.CENTER),
                         alignment=ft.Alignment.CENTER, bgcolor=ft.Colors.with_opacity(0.55, src.color), border_radius=radius,
                         clip_behavior=ft.ClipBehavior.ANTI_ALIAS, **kw)
        if not url or url == "none":
            return c
        key = (url, size[0])
        if ready := self._ready(key, url, size):
            self._put(c, ready)
            return c

        def work():
            try:
                self.done.append((key, c, self._src(url, size)))
            except Exception:
                pass                                  # keep the outlet's name
        self.pool.submit(work)
        return c

    def photo(self, url, caption=""):
        """A picture inside an article: whole, never enlarged, with its caption. Takes no room when it cannot be loaded."""
        pic = ft.Container(ft.ProgressRing(width=18, height=18, stroke_width=2), alignment=ft.Alignment.CENTER, height=240,
                           border_radius=12, bgcolor=CARD)
        c = ft.Column([pic, *([muted(caption, 13, selectable=True)] if caption else [])], spacing=8,
                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        c.data = pic
        key = (url, "whole")
        if ready := self._ready(key, url, (1120, 900), whole=True):
            self._put(c, ready)
            return c

        def work():
            try:
                self.done.append((key, c, self._src(url, (1120, 900), whole=True)))
            except Exception:
                self.done.append((key, c, b""))
        self.pool.submit(work)
        return c

    @staticmethod
    def _put(c, data):
        if isinstance(c, ft.Column):                      # from photo()
            pic = c.data
            c.visible = bool(data)
            if data:
                pic.height, pic.bgcolor = None, None
                pic.content = ft.Image(src=data, fit=ft.BoxFit.CONTAIN, border_radius=12, gapless_playback=True)
            return
        c.content = ft.Image(src=data, fit=ft.BoxFit.COVER, width=4000, height=4000, gapless_playback=True)

    async def pump(self):
        while True:
            put = []
            while self.done and len(put) < 12:
                key, c, data = self.done.popleft()
                if not isinstance(data, str):         # a file is found again by its name
                    self.mem[key] = data
                self._put(c, data)
                put.append(c)
            while len(self.mem) > 300:
                self.mem.popitem(last=False)
            if put:
                try:
                    self.page.update(*put)            # only these: going through the whole page makes scrolling stutter
                except RuntimeError as ex:
                    if "destroyed session" in str(ex):
                        return                        # window closed
            await asyncio.sleep(0.08)
