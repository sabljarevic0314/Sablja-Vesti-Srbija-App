"""Reader view: an article as [(kind, value)] in reading order. Kinds p, h, li and quote hold text, img and video a Media.
Only fetched when you open it."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape, unescape
from typing import NamedTuple
from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from lxml import html as LH

from . import store
from .config import HEADERS
from .text import fold

_BLOCK = ("p", "div", "ul", "ol", "table", "section", "article", "h1", "h2", "h3", "h4", "blockquote", "img", "li", "media")
_JUNK = re.compile(r"\bcomm[A-Z]|related|povezan|srodn|comment|koment|share|social|newsletter|banner|advert|promo|tags?\b|breadcrumb|author-box|"
                   r"recommended|najcitan|procitaj|read-?(more|also)|widget|cookie|sidebar|subscribe|donat|caption|instagram|twitter", re.I)
_SKIP = re.compile(r"^(procitajte (i|jos)|procitaj (i|jos)|citajte jos|bonus video|pratite nas|podrzite nas|izvor:|foto:|"
                   r"pogledajte (i|jos)|prijavite se|the post |preuzmite (nasu )?(android|ios)|\*{2,}|pridruzite se|zapratite|vise informacija:|autorka?, |"
                   r"foto |video:|u staroj, novoj)|pratite nas ovde|prati(te)? nas na|na tiktoku")
_JUNK_VIDEO = re.compile(r"related|povezan|srodn|recommended|najcitan|procitaj|sidebar|banner|advert|breadcrumb|author-box|comment", re.I)   # drops a box even with a video in it
_TARGET = "https://player.target-video.com/services/get/video/"      # player used by N1, Nova, Danas, Informer, Sport klub: /player/video.json
_KIND = {"p": "p", "h2": "h", "h3": "h", "h4": "h", "li": "li", "blockquote": "quote"}

_NO_PIC = re.compile(r"^data:|\.svg|pixel|1x1|emoji|gravatar|avatar|logo|icon|banner|placeholder|feedburner|spacer|blank\.", re.I)
_PIC_FILE = re.compile(r"\.(jpe?g|png|webp|avif|gif)$", re.I)


class Media(NamedTuple):
    url: str                         # the picture, or the page or file that plays the video
    caption: str = ""
    poster: str = ""                 # a video's thumbnail


def _text(el):
    return " ".join(el.text_content().replace("\u00ad", "").split())


def size(got):
    """How much text there is."""
    return sum(len(t) for k, t in got if k not in ("img", "video"))


def pic_key(url):
    """The same for every size of one picture: a.width-1200.jpg, a-300x200.jpg, a-scaled.jpg, a=w650-rw."""
    name = re.sub(r"=w\d+.*$", "", urlsplit(url).path.rsplit("/", 1)[-1]).lower()
    return re.sub(r"(\.(width|height|max|fill|format)-\w+|-\d+x\d+|-scaled|-e\d{9,}|\.(jpe?g|png|webp|avif|gif))+$", "", name) or url


def _pic_url(img, base):
    """The best address of an <img>: the widest one up to 1600 px, lazy loading included. "" for icons, ads and link thumbnails."""
    for k in ("width", "height"):
        if re.fullmatch(r"\d+(px)?", img.get(k) or "") and int(img.get(k).removesuffix("px")) < 120:
            return ""
    a = next(img.iterancestors("a"), None)
    if a is not None and a.get("href") and not _PIC_FILE.search(urlsplit(a.get("href")).path):
        return ""                                     # it leads somewhere else: an ad or another article
    if any(re.search(r"recommend|related", (p.get("data-e2e") or "") + (p.get("aria-labelledby") or "")) for p in img.iterancestors()):
        return ""                                     # BBC's "Najčitanije" in the middle of a story
    if "${formatId}" in (img.get("data-url") or ""):  # DW fills in the size with a script
        return img.get("data-url").replace("${formatId}", "6")
    sizes = [(int(w), u) for k in ("srcset", "data-srcset", "data-lazy-srcset")
             for u, w in re.findall(r"(\S+)\s+(\d+)w", img.get(k) or "") if int(w) <= 1600]
    for u in ([max(sizes)[1]] if sizes else []) + [img.get(k) for k in ("data-src", "data-lazy-src", "data-original", "src")]:
        if u and not _NO_PIC.search(u):
            u = urljoin(base, u.strip())
            return u if u.startswith("http") else ""
    return ""


def video(url, base=""):
    """(address to open, thumbnail) of an embedded player, or None when it is not a known video site."""
    try:
        u = urlsplit(urljoin(base or "https://x/", url.strip()))
    except ValueError:
        return None
    host, q = (u.hostname or "").removeprefix("www.").removeprefix("m."), parse_qs(u.query)
    if host in ("youtube.com", "youtube-nocookie.com", "youtu.be"):
        m = re.search(r"^/(?:embed/|shorts/|live/|v/)?([\w-]{11})$", u.path)
        vid = q.get("v", [""])[0] or (m[1] if m and m[1] != "videoseries" else "")
        if re.fullmatch(r"[\w-]{11}", vid):
            start = re.match(r"\d+", (q.get("start") or q.get("t") or [""])[0])
            return (f"https://www.youtube.com/watch?v={vid}" + (f"&t={start[0]}s" if start else ""), f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
        return (f"https://www.youtube.com/playlist?list={q['list'][0]}", "") if q.get("list") else None
    if host == "facebook.com" and "/plugins/video" in u.path and q.get("href", [""])[0].startswith("https://"):
        return q["href"][0], ""
    m = re.search(r"/video/(\w+)", u.path)
    if host == "player.vimeo.com" and m:
        return f"https://vimeo.com/{m[1]}", ""
    if host.endswith("dailymotion.com") and (m or q.get("video")):
        vid = m[1] if m else q["video"][0]
        return f"https://www.dailymotion.com/video/{vid}", f"https://www.dailymotion.com/thumbnail/video/{vid}"
    if host == "tiktok.com" and (m := re.search(r"/(?:embed/(?:v2/)?|player/v1/)(\d+)", u.path)):
        return f"https://www.tiktok.com/@/video/{m[1]}", ""
    if (host in ("rumble.com", "streamable.com") or host.endswith((".rumble.com", ".streamable.com"))) and len(u.path) > 1:
        return u.geturl(), ""
    return None


def post(url):
    """The address of a post on X, Instagram or TikTok without tracking, "" for anything else."""
    m = re.match(r"https?://(?:www\.|mobile\.)?(?:(?:x|twitter)\.com/(\w+/status/\d+)|(instagram\.com/(?:p|reel|tv)/[\w-]+)|(tiktok\.com/@[\w.-]+/video/\d+))", url or "")
    return "" if not m else f"https://x.com/{m[1]}" if m[1] else f"https://www.{m[2] or m[3]}"


def _media(kind, url, poster="", caption=""):
    return LH.Element("media", {"kind": kind, "url": url, "poster": poster, "caption": caption})


def _swap(el, new):
    new.tail, el.tail = el.tail, None
    el.getparent().replace(el, new)


def _mark_players(tree, base):
    """Embedded posts and script players, which leave no iframe or <video> in the page."""
    ids = {}
    for s in tree.iter("script"):
        for m in re.finditer(r"""\$bp\(\s*["']([\w-]+)["']\s*,\s*(\{[^{}]*\})""", s.text or ""):
            v, p = (re.search(rf'"{k}"\s*:\s*"?(\d+)', m[2]) for k in ("video", "id"))
            if v and p:
                ids[m[1]] = f"{_TARGET}{p[1]}/{v[1]}.json"
    for el in list(tree.iter("div", "blockquote", "script", "mov-player", "img")):
        if el.getparent() is None:
            continue
        cls, src, new = el.get("class") or "", el.get("src") or "", None
        if el.tag == "div" and el.get("id") in ids:
            new = _media("video", ids[el.get("id")])
        elif el.tag == "blockquote" and re.search("twitter-tweet|instagram-media|tiktok-embed", cls):
            url = next(filter(None, map(post, [el.get("data-instgrm-permalink"), el.get("cite"), *(a.get("href") for a in reversed(list(el.iter("a"))))])), "")
            said = " ".join(_text(p) for p in el.iter("p")) if "twitter" in cls else ""
            new = _media("video", url, "", re.sub(r"\s*(https://t\.co/|pic\.(x|twitter)\.com/)\w+", "", said)[:300].strip()) if url else None
        elif "pulsembed" in cls:                          # Blic
            for a in el.iter("a"):
                known = video(a.get("href") or "") or ((post(a.get("href")), "") if post(a.get("href")) else None)
                if known:
                    new = _media("video", known[0], known[1])
                    break
        elif el.tag == "script" and (m := re.search(r"cdn\.jwplayer\.com/players/(\w{8})-(\w{8})\.js", src)):
            new = _media("video", f"https://cdn.jwplayer.com/players/{m[1]}-{m[2]}.html", f"https://cdn.jwplayer.com/v2/media/{m[1]}/poster.jpg")
        elif el.tag == "mov-player" or "vms=VMS_" in src or (el.tag == "img" and "boxType=embed" in src):   # Mondo, Euronews, Alo: only their page can show it
            new = _media("video", base, "", "Video ili objava na sajtu" if el.tag == "img" else "") if base else None
        if new is not None:
            _swap(el, new)


def _mark_media(tree, base):
    """Turn pictures and videos into <media> elements, before the cleaning drops figures, captions and iframes."""
    _mark_players(tree, base)
    for fig in [e for e in tree.iter("figure", "div") if e.tag == "figure" or "wp-caption" in (e.get("class") or "")]:
        inside = list(fig.iter("img", "iframe", "video"))
        if not inside:
            continue
        if fig.find(".//figure") is None:
            for c in [e for e in fig.iter("figcaption", "p", "div") if e.tag == "figcaption" or "wp-caption-text" in (e.get("class") or "")]:
                if c.find(".//img") is None and c.find(".//iframe") is None and c.getparent() is not None:
                    inside[-1].set("data-caption", " ".join(" ".join(c.itertext()).split())[:300])
                    c.drop_tree()
        fig.tag = "div"
        if "caption" in (fig.get("class") or ""):
            del fig.attrib["class"]
    for el in list(tree.iter("img", "iframe", "video")):
        if el.getparent() is None:
            continue
        kind, found = "video", None
        if el.tag == "img":
            kind, url = "img", _pic_url(el, base)
            found = (url, "") if url else None
            cap = el.get("data-caption") or ""
            if found and cap.startswith("Potpis ispod videa"):          # BBC: the still of a video only its own page plays
                kind, found = "video", (base, url)
            el.set("data-caption", re.sub(r"^Potpis ispod (fotografije|videa), ?", "", cap))
        elif el.tag == "iframe":
            found = next(filter(None, (video(el.get(k), base) for k in ("src", "data-src", "data-lazy-src", "data-litespeed-src", "data-cookieblock-src") if el.get(k))), None)
        else:
            src = next(filter(None, [el.get("src"), el.get("data-src"), *(s.get("src") for s in el.iter("source"))]), "")
            url = urljoin(base, src) if src and not re.search(r"^blob:|\.(m3u8|mpd)", src) else base     # a scripted player: open the article itself
            shot = el.get("data-posterurl") or el.get("poster") or ""
            poster = urljoin(base, shot) if shot and not shot.startswith("data:") else ""
            if url.startswith("http") and next(el.iterancestors("a"), None) is None:         # a clip inside a link is an ad
                found = (video(url) or (url, ""))[0], poster if poster.startswith("http") else ""
        if el.tag == "img" and not found:
            continue
        if found:
            _swap(el, _media(kind, *found, el.get("data-caption") or ""))


def blocks(root, lead=""):
    """Readable blocks under an element, without link lists and 'read also' boxes, nor the lead picture again."""
    out, seen = [], {pic_key(lead)} if lead else set()
    for el in root.iter(*_KIND, "media"):
        if el.tag == "media":
            m = Media(el.get("url"), el.get("caption"), el.get("poster"))
            key = pic_key(m.url) if el.get("kind") == "img" else m.url
            if key not in seen:
                seen.add(key)
                out.append((el.get("kind"), m))
            continue
        if any(p.tag in ("li", "blockquote") for p in el.iterancestors() if p is not root and root in p.iterancestors()):
            continue
        t = _text(el)
        if re.fullmatch(r"https?://\S+", t) and (v := video(t)):       # a bare link the site turns into a player
            if v[0] not in seen:
                seen.add(v[0])
                out.append(("video", Media(v[0], "", v[1])))
            continue
        links = sum(len(_text(a)) for a in el.iter("a"))
        if not t or _SKIP.search(fold(t)) or (links > 0.7 * len(t) and len(t) > 0) or (el.tag == "li" and len(t) < 15):
            continue
        if t not in seen:
            seen.add(t)
            out.append((_KIND[el.tag], t))
    while out and out[-1][0] == "h":
        out.pop()
    return out


def _clean(tree):
    # Broken markup can nest the whole story inside a menu (Nova), so nothing holding an <article> is dropped.
    def holds_story(el):
        return el.tag in ("html", "body", "article", "main") or el.find(".//article") is not None

    for el in list(tree.iter("script", "style", "nav", "footer", "aside", "form", "figure", "noscript", "iframe", "button", "header")):
        if el.getparent() is not None and not holds_story(el) and not (el.tag == "header" and el.find(".//p") is not None):
            el.drop_tree()
    for el in list(tree.iter("div", "section", "ul", "p", "span")):
        if el.getparent() is not None and not holds_story(el) and _JUNK.search((name := (el.get("class") or "") + " " + (el.get("id") or ""))) \
                and (el.find(".//media[@kind='video']") is None or _JUNK_VIDEO.search(name)) \
                and sum(len(_text(p)) for p in el.iter("p")) < 1200:
            el.drop_tree()
    for el in list(tree.iter("div")):                 # sites that write paragraphs as plain <div>s (021)
        if el.find(".//div") is None and not any(c.tag in _BLOCK for c in el.iter() if c is not el) and len(_text(el)) > 40:
            el.tag = "p"


def from_html(body, base="", lead=""):
    """Blocks of a piece of HTML: a feed's text, or a saved article."""
    tree = LH.fromstring(f"<div>{body}</div>")
    _mark_media(tree, base)
    return blocks(tree, lead)


def _hidden_embeds(page):
    """Embeds kept only in a page's script data (Kurir, Mozzart). Their place in the text is not known."""
    raw = unescape(page.replace("\\u002F", "/").replace("\\/", "/").replace("\\u003C", "<").replace('\\"', '"'))
    urls = [post(u) for u in re.findall(r'data-instgrm-permalink="([^"]+)', raw)]
    urls += [post(u) for u in re.findall(r'<blockquote class="twitter-tweet.{0,3000}?href="([^"]+/status/\d+)', raw, re.S)]
    urls += [v[0] for u in re.findall(r'<iframe[^>]+?src="([^"]+)', raw) if (v := video(u))]
    return [("video", Media(u, "", (video(u) or ("", ""))[1])) for u in dict.fromkeys(filter(None, urls))][:4]


def from_page(data, base="", lead=""):
    got = _from_page(data, base, lead)
    return got if not got or any(k == "video" for k, _ in got) else got + _hidden_embeds(data)


def _from_page(data, base, lead):
    tree = LH.fromstring(data)
    ld = ""
    for s in tree.iter("script"):
        if s.get("type") == "application/ld+json" and "articleBody" in (s.text or ""):
            m = re.search(r'"articleBody"\s*:\s*("(?:[^"\\]|\\.)*")', s.text, re.S)
            try:
                ld = max(ld, json.loads(m[1], strict=False), key=len) if m else ld
            except ValueError:
                pass
    _mark_media(tree, base)
    _clean(tree)
    score = {}
    for p in tree.iter("p"):
        n = len(_text(p)) - 2 * sum(len(_text(a)) for a in p.iter("a"))
        if n > 40:
            for up, k in zip(p.iterancestors(), (1, 0.6, 0.35)):
                score[up] = score.get(up, 0) + n * k
    root = max(score, key=score.get) if score else None
    got = blocks(root, lead) if score else []
    if score:                                             # a video above the text (N1, Nova) lies outside the text's own element
        have = {b.url for k, b in got if k == "video"}
        for el in tree.iter():
            if el is root:
                break
            if el.tag == "media" and el.get("kind") == "video" and not post(el.get("url")) and el.get("url") not in have | {base} \
                    and root not in el.iterancestors():
                got.insert(0, ("video", Media(el.get("url"), el.get("caption"), el.get("poster"))))
                break
    if (m := re.search(r"Clappr\.Player\(.{0,300}?poster: *.?'(https://[^'\\]+)", data, re.S)) and base:      # Mozzart: goals, played only by its page
        got.append(("video", Media(base, "", m[1])))
    if len(ld) > 1.5 * size(got):
        media = [b for b in got if b[0] in ("img", "video")]
        if "<p" in ld:
            text = from_html(ld, base, lead)
            return text + [b for b in media if b not in text]
        return [("p", t.strip()) for t in re.split(r"\n+", re.sub(r"<[^>]+>", " ", ld)) if t.strip()] + media
    return got


def page_html(url):
    r = requests.get(url, headers=HEADERS, timeout=(8, 20))
    r.raise_for_status()
    declared = "charset" in r.headers.get("Content-Type", "").lower()
    return r.content.decode((r.encoding if declared else None) or "utf-8", "replace")


def og_image(page):
    for tag in re.findall(r"<meta[^>]+>", page):
        if re.search(r"""(property|name)=["'](og:image|twitter:image)["']""", tag):
            m = re.search(r"""content=["']([^"']+)""", tag)
            if m and m[1].startswith("http"):
                return m[1].replace("&amp;", "&")
    return ""


def fill_images(sources, limit=120):
    """Outlets whose feeds carry no pictures: look each new article's picture up once, a few at a time.
    Returns {article id: picture}."""
    def one(a):
        try:
            img = og_image(page_html(a["link"]))
        except Exception:
            img = ""
        store.set_image(a["id"], img or "none")
        return a["id"], img or ""
    todo = store.without_image(sources, limit)
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one, todo))


def _find_file(m):
    """A Target Video player's file, title and thumbnail. Without them the card opens the article."""
    try:
        r = requests.get(m.url, headers=HEADERS, timeout=(5, 8))
        r.raise_for_status()
        v = r.json()["Video"]
        v = v[0] if isinstance(v, list) else v
        src = v.get("source") or {}
        url = next((src[k] for k in ("hd", "sd", "ld") if str(src.get(k)).startswith("https://") and ".mp4" in src[k]), "")
        return Media(url, m.caption or v.get("name") or "", v.get("image") or "") if url else None
    except Exception:
        return None


def _resolve(got, link):
    """Look up the players that only give a number."""
    todo = [m for k, m in got if k == "video" and m.url.startswith(_TARGET)]
    if not todo:
        return got
    with ThreadPoolExecutor(4) as pool:
        found = dict(zip(todo, pool.map(_find_file, todo)))
    out = []
    for b in got:
        if b[0] == "video" and b[1] in found:
            b = ("video", found[b[1]] or Media(link, b[1].caption))
        if b not in out or b[0] != "video":
            out.append(b)
    return out


def load(a):
    got, full = _load(a)
    return _resolve(got, a["link"]), full


def _load(a):
    """(blocks, complete?) for an article. Falls back to the summary when the page gives no text."""
    body, lead = store.content(a["id"]), a["image"] if a["image"] != "none" else ""
    got = from_html(body, a["link"], lead) if "<" in body else []
    promised = re.search(r"\bvideo\b|\bsnim", fold(a["title"])) and not any(k == "video" for k, _ in got)      # feeds often leave videos out
    if size(got) < 900 or promised:
        try:
            page = from_page(page_html(a["link"]), a["link"], lead)
            if size(page) > size(got) or (promised and size(page) > 0.8 * size(got) and any(k == "video" for k, _ in page)):
                got = page
        except Exception:
            pass
    if size(got) > max(250, len(a["summary"]) * 0.8):
        return got, True
    return ([("p", a["summary"])] if a["summary"] else []) + [b for b in got if b[0] in ("img", "video")], False


def to_html(got):
    """Blocks as HTML that from_html() reads back the same."""
    tag, out = {"p": "p", "h": "h2", "li": "li", "quote": "blockquote"}, []
    for k, t in got:
        if k in tag:
            out.append(f"<{tag[k]}>{escape(t)}</{tag[k]}>")
        else:
            el = f'<img src="{escape(t.url)}">' if k == "img" else f'<video src="{escape(t.url)}" poster="{escape(t.poster)}"></video>'
            out.append(f"<figure>{el}<figcaption>{escape(t.caption)}</figcaption></figure>")
    return "".join(out)


def saved_pictures():
    """Addresses of the pictures in saved articles: these are never cleaned up."""
    urls = set()
    for a in store.saved():
        urls |= {a["image"], *(unescape(u) for u in re.findall(r'(?:src|poster)="([^"]+)"', store.content(a["id"])))}
    return urls - {"", "none"}


def keep(a):
    """Store a saved article's text for offline reading, pictures and videos by address. Returns its blocks."""
    got, full = load(a)
    if full:
        store.save_content(a["id"], to_html(got))
    return got
