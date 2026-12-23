"""Download and parse the feeds. Each feed is fetched at most once per refresh, with ETag / Last-Modified."""

import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests
from lxml import etree

from . import store
from .config import HEADERS, PHONE
from .text import is_promo, latin, section, strip

_MONTHS = {"jan": "Jan", "feb": "Feb", "mar": "Mar", "apr": "Apr", "maj": "May", "jun": "Jun", "jul": "Jul", "avg": "Aug",
           "sep": "Sep", "okt": "Oct", "nov": "Nov", "dec": "Dec"}


def clean_url(u):
    p = urlsplit(u.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.startswith("utm_") and k not in ("fbclid", "ref", "maca", "at_medium", "at_campaign")]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


def when(s):
    """A feed date as a timestamp. Knows RFC 822, ISO, and Serbian month names (Alo)."""
    now = time.time()
    s = (s or "").strip()
    d = None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        m = re.search(r"(\d{1,2}) (\S+?)\.? (\d{4}.*)", latin(s))
        if m:
            try:
                d = parsedate_to_datetime(f"{m[1]} {_MONTHS.get(m[2][:3].lower(), m[2])} {m[3]}")
            except (ValueError, TypeError):
                pass
    return min(int(d.timestamp()), int(now)) if d else int(now)


def _name(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def parse_rss(data, base):
    root = etree.fromstring(data.lstrip(), etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True))
    if root is None:
        raise ValueError("ovo nije RSS")
    items = [e for e in root.iter() if _name(e) in ("item", "entry")]
    if not items:
        raise ValueError("u ovom RSS-u nema članaka")
    for it in items:
        f, cats, img = {}, [], ""
        for el in it.iter():
            n, t = _name(el), (el.text or "").strip()
            if n == "category":
                cats.append(t or el.get("term") or "")
            elif n == "link" and el.getparent() is it:
                if el.get("rel", "alternate") == "alternate":
                    f.setdefault("link", t or el.get("href") or "")
            elif n in ("enclosure", "content", "thumbnail") and el.get("url"):
                if not re.search(r"\.(mp3|mp4|m4a|webm)|youtube|youtu\.be", el.get("url")) and "audio" not in el.get("type", "") \
                        and "video" not in el.get("type", ""):
                    img = img or el.get("url")
            elif n in ("image", "url", "img") and t.startswith("http"):
                img = img or t
            elif el.getparent() is it and t:
                f.setdefault(n, t)
        body = f.get("encoded") or f.get("content") or ""
        desc = f.get("description") or f.get("summary") or ""
        if not img:
            m = re.search(r'<img[^>]+?src=["\']([^"\']+)', html.unescape(desc + body))
            img = m[1] if m and not re.search(r"pixel|1x1|emoji|feedburner", m[1]) else ""
        yield dict(link=urljoin(base, f.get("link") or f.get("guid") or ""), title=f.get("title", ""), summary=desc, content=body,
                   image=urljoin(base, html.unescape(img)) if img else "", cats=cats,
                   date=f.get("pubDate") or f.get("published") or f.get("updated") or f.get("date"))


def parse_wp(data, base):
    for p in json.loads(data):
        emb = p.get("_embedded", {})
        media = (emb.get("wp:featuredmedia") or [{}])[0]
        yield dict(link=p["link"], title=p["title"]["rendered"], summary=p["excerpt"]["rendered"],
                   content=p["content"]["rendered"], image=media.get("source_url", ""), date=p["date_gmt"] + "+00:00",
                   cats=[t["name"] for g in emb.get("wp:term", []) for t in g])


def teaser(s, most=600):
    """The summary, ending on a whole word (many feeds cut theirs mid-word)."""
    cut = len(s) > most
    s = s[:most].rstrip(" .…") + "…" if cut else s
    if s and s[-1] not in ".!?…\"”“'’):" and " " in s:
        s = s.rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"
    return s


def fetch(src, url, sec):
    """One feed -> list of article rows ([] when unchanged)."""
    state = store.meta("feed:" + url, {})
    h = dict(HEADERS)
    if state.get("etag"):
        h["If-None-Match"] = state["etag"]
    if state.get("mod"):
        h["If-Modified-Since"] = state["mod"]
    r = requests.get(url, headers=h, timeout=(8, 20))
    if r.status_code == 304:
        return []
    r.raise_for_status()
    oldest, out = time.time() - store.keep_days() * 86400, []
    for a in (parse_wp if src.kind == "wp" else parse_rss)(r.content, url):
        title, ts = strip(a["title"]), when(a["date"])
        if not title or not a["link"].startswith("http") or ts < oldest:
            continue
        link, summary = clean_url(a["link"]), strip(a["summary"])
        summary = re.sub(r"\s*(The post .+ (?:appeared first|first appeared) on .+|Čitaj dalje.*|Pročitaj još.*|\[…\]|\[&hellip;\])$", "", summary)
        out.append(dict(id=link, link=link, source=src.id, title=title, ts=ts, content=a["content"][:200_000], image=a["image"],
                        summary=teaser(summary or strip(a["content"])), section=sec or (section(link, a["cats"]) if src.tags else ""),
                        promo=int(is_promo(link, a["cats"]))))
    store.set_meta("feed:" + url, {"etag": r.headers.get("ETag"), "mod": r.headers.get("Last-Modified")})
    return out


def refresh(sources):
    """Fetch every feed of these sources. Returns (new article count, {source id: error})."""
    jobs = [(s, u, sec) for s in sources for u, sec in s.feeds]
    new, errors, ok = 0, {}, set()

    def run(job):
        try:
            return job, fetch(*job), None
        except Exception as e:
            return job, [], e

    with ThreadPoolExecutor(6 if PHONE else 12) as pool:
        for (s, _, _), items, err in pool.map(run, jobs):
            if err is None:
                ok.add(s.id)
                new += store.add(items)
            else:
                errors[s.id] = explain(err)
    store.prune()
    return new, {k: v for k, v in errors.items() if k not in ok}


def explain(e):
    if isinstance(e, requests.HTTPError):
        return f"Sajt je odgovorio greškom {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return "Sajt predugo ne odgovara"
    if isinstance(e, requests.ConnectionError):
        return "Sajt nije dostupan"
    return str(e)[:90] or type(e).__name__
