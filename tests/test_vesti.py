"""Offline tests: parsing, dates, script conversion, story grouping, article text, storage.

    .venv\\Scripts\\python -m pytest -q --tb=short tests
"""

import os
import tempfile
import time

os.environ["SABLJA_DATA_DIR"] = tempfile.mkdtemp(prefix="vesti-test-")

from vesti import article, feeds, sources, store, text  # noqa: E402

RSS = """<?xml version="1.0"?><rss xmlns:media="http://search.yahoo.com/mrss/"><channel><title>X</title><item>
<title><![CDATA[Вучић &amp; Њујорк]]></title><link>https://x.rs/vesti/politika/a?utm_source=rss&amp;id=5#top</link>
<description>&lt;img src="https://x.rs/p.jpg"&gt; Opis vesti</description><category>Vesti</category>
<pubDate>%s</pubDate><media:content url="https://www.youtube.com/embed/abc"/></item></channel></rss>"""


def art(i, title, source="a", hours=1.0, summary="", section=""):
    return dict(id=str(i), source=source, title=title, summary=summary, ts=int(time.time() - hours * 3600), section=section)


def test_parse_rss():
    a, = feeds.parse_rss((RSS % "Tue, 22 Dec 2026 09:00:00 +0100").encode(), "https://x.rs/feed")
    assert text.strip(a["title"]) == "Вучић & Њујорк"
    assert a["image"] == "https://x.rs/p.jpg"                 # not the YouTube embed
    assert feeds.clean_url(a["link"]) == "https://x.rs/vesti/politika/a?id=5"
    assert text.section(a["link"], a["cats"]) == "Politics"


def test_dates():
    assert feeds.when("2020-01-01T00:00:00Z") == 1577836800
    assert feeds.when("уто, 22 дец 2020 10:30:00 +0100") == feeds.when("Tue, 22 Dec 2020 10:30:00 +0100") == 1608629400
    assert abs(feeds.when("nonsense") - time.time()) < 3
    assert feeds.when("2099-01-01T00:00:00Z") <= time.time()  # never in the future


def test_latin():
    assert text.latin("Љубав, Његош и Џеј") == "Ljubav, Njegoš i Džej"
    assert text.latin("ЊУЈОРК СЕЊ") == "NJUJORK SENJ"
    assert text.fold("Đoković ЧАЧАК") == "djokovic cacak"


def test_teaser():
    assert feeds.teaser("Cela rečenica.") == "Cela rečenica."
    assert feeds.teaser("Ovo je prekinuto na sred re") == "Ovo je prekinuto na sred…"


def test_same_story_is_grouped():
    filler = [art(100 + i, f"Tema{i} grad{i} most{i} škola{i}", "z") for i in range(40)]
    a = [art(1, "Dačić: Broj žrtava u Bariču porastao na 20", "a"), art(2, "Dačić: Broj stradalih u Bariču porastao na 20", "b"),
         art(3, "Nikola Jokić poslao poruku saigračima", "c"), art(4, "Dačić: Broj žrtava u Bariču porastao na 20", "d", hours=60)]
    groups = {frozenset(x["id"] for x in g) for g in text.cluster(a + filler)}
    assert frozenset("12") in groups                          # same story
    assert frozenset("3") in groups and frozenset("4") in groups   # another story; same words days apart


def test_article_text():
    long = "Ovo je rečenica o jednoj važnoj temi koja ima dovoljno slova. " * 3
    page = f"""<html><body class="tag-vesti"><nav><p>{long}</p></nav><div class="menu"><article><div><p>{long}1</p><h2>Podnaslov</h2>
      <p>{long}2</p><p><a href="/x">Pročitajte još: nešto sasvim drugo</a></p></div></article></div>
      <div class="related"><p>{long}3</p></div></body></html>"""
    got = article.from_page(page)
    assert [k for k, _ in got] == ["p", "h", "p"]
    divs = f"<html><body><div class='innerBody'><div>{long}1</div><div>{long}2</div></div></body></html>"
    assert len(article.from_page(divs)) == 2


def test_pictures_and_videos_in_an_article():
    long = "Ovo je rečenica o jednoj važnoj temi koja ima dovoljno slova. " * 3
    page = f"""<html><body><article><img src="/m/lead.format-jpeg.width-900.jpg"><p>{long}1</p>
      <figure class="wp-caption"><img src="data:image/gif;base64,x" data-src="/m/a-300x200.jpg" srcset="/m/a-300x200.jpg 300w, /m/a.jpg 1200w">
      <figcaption>Foto: Beta</figcaption></figure><p>{long}2</p>
      <p><iframe src="https://www.youtube.com/embed/lGz6rGhr77U?start=85"></iframe></p>
      <a href="https://ad.rs/x"><img src="/m/ad.jpg"></a><img src="/m/tiny.jpg" width="40"><iframe src="https://ads.rs/frame"></iframe>
      <p>{long}3</p><video src="blob:x" poster="/m/v.jpg"></video></article>
      <div class="related"><img src="/m/other.jpg"></div></body></html>"""
    got = article.from_page(page, "https://x.rs/vest", "https://x.rs/m/lead.width-1200.jpg")
    assert [k for k, _ in got] == ["p", "img", "p", "video", "p", "video"]
    assert got[1][1] == article.Media("https://x.rs/m/a.jpg", "Foto: Beta")
    assert got[3][1] == article.Media("https://www.youtube.com/watch?v=lGz6rGhr77U&t=85s", "", "https://i.ytimg.com/vi/lGz6rGhr77U/hqdefault.jpg")
    assert got[5][1] == article.Media("https://x.rs/vest", "", "https://x.rs/m/v.jpg")        # only the site's own page plays it
    assert article.from_html(article.to_html(got), "https://x.rs/vest") == got               # a saved article reads back the same


def test_script_players_and_posts(monkeypatch):
    long = "Ovo je rečenica o jednoj važnoj temi koja ima dovoljno slova. " * 3
    page = f"""<html><body><h1>N</h1><div class="top"><div id="TV_1"></div><script>$bp("TV_1", {{"video":"11","width":"16","id":"22"}});</script></div>
      <article><p>{long}1</p><div class="embed source-instagram"><blockquote class="instagram-media" data-instgrm-permalink="https://www.instagram.com/reel/AbC_1/?utm=1">
      <p>View this post</p></blockquote></div><p>{long}2</p><blockquote class="twitter-tweet"><p>Zdravo https://t.co/abc</p>
      <a href="https://twitter.com/n1/status/123?ref=x">d</a></blockquote>
      <p>{long}3</p><script src="https://cdn.jwplayer.com/players/s7SEsxeM-8Y9gU3vI.js"></script></article>
      <div class="related-video"><div id="TV_2"></div><script>$bp("TV_2", {{"video":"12","id":"22"}});</script></div></body></html>"""
    got = article.from_page(page, "https://x.rs/vest")
    assert [k for k, _ in got] == ["video", "p", "video", "p", "video", "p", "video"]
    urls = [m.url for k, m in got if k == "video"]
    assert urls[0].endswith("/22/11.json") and urls[1:] == ["https://www.instagram.com/reel/AbC_1", "https://x.com/n1/status/123",
                                                            "https://cdn.jwplayer.com/players/s7SEsxeM-8Y9gU3vI.html"]
    assert got[4][1].caption == "Zdravo"
    reply = {"Video": [{"name": "Naslov", "image": "https://c/i.jpg", "source": {"sd": "https://c/11.mp4"}}]}
    monkeypatch.setattr(article.requests, "get", lambda *a, **k: type("R", (), {"json": lambda s: reply, "raise_for_status": lambda s: None})())
    assert article._resolve(got, "https://x.rs/vest")[0] == ("video", article.Media("https://c/11.mp4", "Naslov", "https://c/i.jpg"))
    monkeypatch.setattr(article.requests, "get", lambda *a, **k: 1 / 0)
    assert article._resolve(got, "https://x.rs/vest")[0][1].url == "https://x.rs/vest"      # no answer: the card opens the article


def test_video_addresses():
    v = lambda u: (article.video(u) or [None])[0]  # noqa: E731
    assert v("//www.youtube-nocookie.com/embed/lGz6rGhr77U") == v("https://youtu.be/lGz6rGhr77U") == "https://www.youtube.com/watch?v=lGz6rGhr77U"
    assert v("https://www.facebook.com/plugins/video.php?href=https%3A%2F%2Fwww.facebook.com%2Freel%2F27%2F&width=300") == "https://www.facebook.com/reel/27/"
    assert v("https://player.vimeo.com/video/123?h=a") == "https://vimeo.com/123"
    assert v("https://www.googletagmanager.com/ns.html?id=1") is None and v("https://www.youtube.com/@N1infoTV") is None


def test_store_keeps_marks_and_saved():
    a = dict(id="u", source="n1", title="T", summary="", content="", image="", link="u", ts=int(time.time()), section="", promo=0)
    old = {**a, "id": "old", "ts": 1000}
    assert store.add([a, old]) == 2
    store.mark("u", "read", True)
    store.mark("old", "saved", True)
    assert store.add([{**a, "title": "T2"}]) == 0             # an updated headline is not a new article
    store.prune()
    rows = {r["id"]: r for r in store.everything()}
    assert rows["u"]["read"] == 1 and rows["u"]["title"] == "T2" and rows["old"]["saved"] == 1


def test_saved_article_keeps_its_full_text():
    a = dict(id="full", source="n1", title="T", summary="", content="kratko", image="", link="full", ts=int(time.time()), section="", promo=0)
    store.add([a])
    store.add([{**a, "content": "novo"}])
    assert store.content("full") == "novo"                    # not saved: follows the feed
    store.mark("full", "saved", True)
    store.save_content("full", "<p>ceo tekst</p>")
    store.add([{**a, "title": "T2", "content": "kratko"}])
    assert store.content("full") == "<p>ceo tekst</p>"
    assert next(r for r in store.saved() if r["id"] == "full")["title"] == "T2"


def test_sources():
    ids = [s.id for s in sources.BUILTIN]
    assert len(ids) == len(set(ids))
    on = sources.enabled()
    assert {"n1", "insajder", "birn", "cins", "danas"} <= set(on)
    assert not {"informer", "kurir", "novosti", "politika", "rts"} & set(on)
    store.setv("on", {"informer": True})
    assert "informer" in sources.enabled()


def test_picture_survives_a_deleted_cache_folder(monkeypatch):
    import io
    import shutil

    from PIL import Image

    from vesti.ui import core
    buf = io.BytesIO()
    Image.new("RGB", (300, 169), "red").save(buf, "PNG")
    reply = type("R", (), {"content": buf.getvalue(), "raise_for_status": lambda self: None})()
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: reply)
    shutil.rmtree(core.CACHE)
    data = core.Pics._get(None, "https://x.rs/p.png", (570, 270))
    assert Image.open(io.BytesIO(data)).size == (570, 270) and list(core.CACHE.glob("*.jpg"))


def test_article_picture_is_kept_whole(monkeypatch):
    import io

    from PIL import Image

    from vesti.ui import core
    buf = io.BytesIO()
    Image.new("RGBA", (2240, 400), (0, 0, 0, 0)).save(buf, "PNG")
    reply = type("R", (), {"content": buf.getvalue(), "raise_for_status": lambda self: None})()
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: reply)
    im = Image.open(io.BytesIO(core.Pics._get(None, "https://x.rs/chart.png", (1120, 900), whole=True)))
    assert im.size == (1120, 200) and im.getpixel((5, 5)) == (255, 255, 255)


def test_one_outlet():
    from types import SimpleNamespace

    from vesti.ui.app import App
    now = art("n-now", "Danas novo", "one")
    store.add([{**x, "link": "https://x.rs/" + x["id"], "image": "", "content": "", "promo": 0} for x in
               (now, art("n-old", "Pre dva dana", "one", hours=60), art("n-other", "Drugi list", "two"))])
    me = SimpleNamespace(prepare=lambda rows: rows)
    mine = App._outlet_articles(me, "one", [now])
    assert {a["id"] for a in mine} == {"n-now", "n-old"}       # only this outlet
    assert next(a for a in mine if a["id"] == "n-now") is now  # the same row, so read and saved marks agree
    assert App._outlet_articles(me, None, [now]) == []


def test_topics_without_an_editor():
    arts = [art(1, "Novi ajfon i veštačka inteligencija: Gugl i OpenAI predstavili aplikaciju"), art(2, "Policija uhapsila osumnjičenog za ubistvo"),
            art(3, "Zvezda i Partizan igraju derbi na stadionu"), art(4, "Kratka vest")]
    text.guess_sections(arts)
    assert [a["section"] for a in arts] == ["Tech", "Crime", "Sport", ""]
    same = [art(5, "Kratka vest"), art(6, "Kratka vest", "b", section="Culture")]
    text.guess_sections(same, [same])
    assert same[0]["section"] == "Culture" and same[0]["guessed"]
    assert text.section("https://x.rs/magazin/scitech/a", ["Srbija"]) == "Tech" and text.section("https://x.rs/a", ["Srbija"]) == ""


def test_serbian_counts():
    from vesti.config import REFRESH, REFRESH_SR, SECTIONS, TOPICS
    from vesti.ui.core import plural
    assert [plural(n, "a", "b", "c") for n in (1, 2, 5, 11, 12, 21, 24)] == ["1 a", "2 b", "5 c", "11 c", "12 c", "21 a", "24 b"]
    assert set(TOPICS) == {"All", *SECTIONS} and list(REFRESH) == list(REFRESH_SR)


def test_storage_is_kept_2_or_3_days():
    from vesti.ui import core
    base = dict(source="n1", title="T", summary="", content="", image="", section="", promo=0)
    rows = [{**base, "id": f"keep{d}", "link": f"keep{d}", "ts": int(time.time() - d * 86400)} for d in (1, 2.5, 5)]
    pics = [core.CACHE / f"keep{d}.jpg" for d in (1, 2.5, 5)]

    def left(days):
        store.setv("keep", days)
        store.add(rows)
        for p, r in zip(pics, rows):
            p.write_bytes(b"x")
            os.utime(p, (r["ts"], r["ts"]))
        store.prune()
        core.Pics.trim()
        ids = {r["id"] for r in store.everything()}
        assert [r["id"] in ids for r in rows] == [p.exists() for p in pics]
        return sum(p.exists() for p in pics)
    assert store.keep_days() == 3                             # unless chosen otherwise
    assert left("3") == 2 and left("2") == 1


def test_saved_article_keeps_its_pictures():
    import hashlib

    from vesti.ui import core
    base = dict(source="n1", title="T", summary="", section="", promo=0, link="x", ts=int(time.time() - 9 * 86400))
    store.add([{**base, "id": "pic-saved", "image": "https://x.rs/a.jpg?a=1&b=2", "content": ""},
               {**base, "id": "pic-not", "image": "https://x.rs/c.jpg", "content": ""}])
    store.mark("pic-saved", "saved", True)
    store.save_content("pic-saved", article.to_html([("img", article.Media("https://x.rs/b.jpg?w=1&h=2", "", ""))]))
    files = [core.CACHE / f"{hashlib.sha1(u.encode()).hexdigest()}.340.jpg"
             for u in ("https://x.rs/a.jpg?a=1&b=2", "https://x.rs/b.jpg?w=1&h=2", "https://x.rs/c.jpg")]
    for everything in (False, True):
        for f in files:
            f.write_bytes(b"x")
            os.utime(f, (base["ts"], base["ts"]))
        core.Pics.trim(everything)
        assert [f.exists() for f in files] == [True, True, False]


def test_first_start_asks_for_outlets():
    import asyncio
    from types import SimpleNamespace

    from vesti.ui.welcome import Welcome, welcome

    async def go():
        page = SimpleNamespace(controls=[], add=lambda c: page.controls.append(c), window=SimpleNamespace())
        w = Welcome(page)
        assert w.boxes["n1"].value and not w.boxes["rts"].value   # the usual ones are ticked already
        w.set(False)
        assert w.go.disabled
        w.boxes["rts"].value = True
        w.count()
        w.finish()
        assert set(sources.enabled()) == {"rts"} and w.done.is_set()
        await welcome(page)                                   # answered: never asked again
        assert not page.controls
    asyncio.run(go())
    store.setv("on", {})


def test_outlets_switch_in_place_and_fetch_once():
    import asyncio
    from types import SimpleNamespace

    from vesti.ui import sources_view
    calls, tasks = [], []

    async def refresh(srcs):
        calls.append({s.id for s in srcs})

    async def reload():
        calls.append("reload")

    async def go():
        page = SimpleNamespace(update=lambda: None, run_task=lambda f, *a: tasks.append(asyncio.create_task(f(*a))))
        v = sources_view.SourcesView(SimpleNamespace(page=page, errors={}, counts={}, busy=False, typing=None, refresh=refresh, reload=reload,
                                                      phone=False))
        v.show()
        v.switch_all(False)
        first = v.rows["n1"][0]
        assert not sources.enabled() and not any(s.value for s, _ in v.rows.values())
        for sid in ("n1", "rts", "danas"):
            v.switch([sid], True)
        v.switch(["danas"], False)
        v.show()
        assert v.rows["n1"][0] is first and first.value       # the same switch, not a new one
        await asyncio.gather(*tasks)
        assert calls == [{"n1", "rts"}] and set(sources.enabled()) == {"n1", "rts"}
        v.switch_all(True)
        assert len(sources.enabled()) == len(sources.all_sources())
        v.switch_all(False)
        await asyncio.gather(*tasks)
        assert calls[1:] == ["reload"]
    asyncio.run(go())
    store.setv("on", {})


def test_phone_pages_open_over_the_list():
    from types import SimpleNamespace

    from vesti.ui.phone import PhoneApp
    page = SimpleNamespace(views=[], window=None, width=360, height=760, update=lambda: None, bgcolor=None, navigation_bar=None,
                           add=lambda *c: page.views.append(c), run_task=lambda *a: None, show_dialog=lambda d: None)
    app = PhoneApp(page)
    app.build()
    a = dict(art("p1", "Naslov"), link="https://x.rs/a", image="", saved=0, read=1)
    app.show("Latest")
    app.show("Sources")
    assert len(page.views) == 2 and app.cur == "Latest" and app.over == "Sources"
    app.back()
    app.reader.a = a
    app.open(a)
    app.open(dict(a, id="p2"))                                # the next article: the same page, not one more
    assert len(page.views) == 2
    app.back()
    assert len(page.views) == 1 and app.reader.a is None and app.cur == "Latest"


def test_phone_tabs_stay_built(monkeypatch):
    from types import SimpleNamespace

    from vesti.ui import news, phone
    monkeypatch.setattr(news, "PAGE", 16)                    # as on a phone
    page = SimpleNamespace(views=[], window=None, width=360, height=760, update=lambda *c: None, bgcolor=None, navigation_bar=None,
                           add=lambda *c: page.views.append(c), run_task=lambda *a: None, show_dialog=lambda d: None)
    app = phone.PhoneApp(page)
    app.build()
    app.arts = [{**art(f"r{i}", f"Naslov {i}", "n1", hours=i / 10), "link": "x", "image": "", "saved": 0, "read": 0, "promo": 0} for i in range(40)]
    app.groups = [[a] for a in app.arts]
    app.fresh.clear()
    app.show("Latest")
    v = app.views["Latest"]
    rows = list(v.list.controls)
    assert 0 < len(v.order) < 40                              # only the first rows, the others as you scroll
    app.show("Top")
    app.show("Latest")
    assert all(a is b for a, b in zip(rows, v.list.controls, strict=True)) and v.control.visible     # not built again
    monkeypatch.setattr(type(v.list), "update", lambda self: None)
    while v.shown < 40:
        v.more()
    assert [a["id"] for a in v.order] == [f"r{i}" for i in range(40)] and v.list.controls[1] is rows[1]
    app.open(app.arts[0])
    assert v.titles["r0"].color == phone.ft.Colors.ON_SURFACE_VARIANT
