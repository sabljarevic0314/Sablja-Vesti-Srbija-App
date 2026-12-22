"""The outlets. To add one: another S(...) line. Feeds are (url, section or None to work it out).

kind "wp" reads a WordPress site's public JSON API, for sites with no RSS feed (BIRN).
"""

from dataclasses import dataclass, field

from . import store

CRITICAL, BUSINESS, OTHER, MINE = "Nezavisni i kritički", "Biznis, tehnologija i sport", "Ostali mediji", "Dodali ste"
GROUPS = [CRITICAL, BUSINESS, OTHER, MINE]


@dataclass
class S:
    id: str
    name: str
    group: str
    color: str
    feeds: list = field(default_factory=list)
    on: bool = True             # default; the user's switch wins
    deep: bool = False          # investigative: also listed under In depth
    kind: str = "rss"
    tags: bool = True           # False: its feed files everything under one topic (DW), so don't believe it

    @property
    def enabled(self):
        return store.S("on").get(self.id, self.on)

_N1, _DN, _NV = "https://n1info.rs/", "https://www.danas.rs/", "https://nova.rs/"
BUILTIN = [
    S("n1", "N1", CRITICAL, "#2f7de1", [(_N1 + "feed/", None), (_N1 + "biznis/feed/", "Economy"), (_N1 + "svet/feed/", "World"),
                                    (_N1 + "region/feed/", "Region"), (_N1 + "kultura/feed/", "Culture"),
                                    (_N1 + "magazin/feed/", None)]),
    S("insajder", "Insajder", CRITICAL, "#e0a526", [("https://insajder.net/feed.xml", None)]),
    S("birn", "BIRN", CRITICAL, "#d8483f", [("https://birn.rs/wp-json/wp/v2/posts?per_page=30"
                                         "&_embed=wp:featuredmedia,wp:term", None)], deep=True, kind="wp"),
    S("cins", "CINS", CRITICAL, "#3aa58f", [("https://www.cins.rs/feed/", None)], deep=True),
    S("danas", "Danas", CRITICAL, "#c9384a", [(_DN + "feed/", None), (_DN + "rubrika/vesti/politika/feed/", "Politics"),
                                              (_DN + "rubrika/vesti/ekonomija/feed/", "Economy"),
                                              (_DN + "rubrika/sport/feed/", "Sport"),
                                              (_DN + "rubrika/kultura/feed/", "Culture"),
                                              (_DN + "rubrika/tehnologije/feed/", "Tech"),
                                              (_DN + "rubrika/svet/feed/", "World"), (_DN + "rubrika/zivot/feed/", None)]),
    S("nova", "Nova", CRITICAL, "#e4572e", [(_NV + "feed/", None), (_NV + "vesti/politika/feed/", "Politics"),
                                            (_NV + "vesti/drustvo/feed/", "Society"), (_NV + "kultura/feed/", "Culture"),
                                            (_NV + "it/feed/", "Tech"), (_NV + "vesti/hronika/feed/", "Crime"),
                                            (_NV + "vesti/biznis/feed/", "Economy")]),
    S("krik", "KRIK", CRITICAL, "#b8443a", [("https://www.krik.rs/feed/", None)], deep=True),
    S("vreme", "Vreme", CRITICAL, "#c43c3c", [("https://vreme.com/feed/", None)]),
    S("radar", "Radar", CRITICAL, "#7a5cd6", [("https://radar.nova.rs/feed/", None)]),
    S("nedeljnik", "Nedeljnik", CRITICAL, "#4d79a8", [("https://www.nedeljnik.rs/feed/", None)]),
    S("beta", "Beta", CRITICAL, "#2b8fb3", [("https://www.beta.rs/rss", None)]),
    S("021", "021", CRITICAL, "#3f8f4f", [("https://www.021.rs/rss/all", None)]),
    S("juzne", "Južne vesti", CRITICAL, "#d07a2d", [("https://www.juznevesti.com/feed", None)]),
    S("rse", "Slobodna Evropa", CRITICAL, "#e07b39", [("https://www.slobodnaevropa.org/api/zototl-vomx-tpepomq", None)]),
    S("bbc", "BBC na srpskom", CRITICAL, "#b3202a", [("https://feeds.bbci.co.uk/serbian/lat/rss.xml", None)]),
    S("dw", "DW", CRITICAL, "#2a7ab8", [("https://rss.dw.com/xml/rss-ser-all", None)], tags=False),
    S("istinomer", "Istinomer", CRITICAL, "#5b9b3c", [("https://www.istinomer.rs/feed/", None)], deep=True),
    S("raskrikavanje", "Raskrikavanje", CRITICAL, "#a8823a", [("https://www.raskrikavanje.rs/feed", None)], deep=True),
    S("masina", "Mašina", CRITICAL, "#c2453f", [("https://www.masina.rs/feed/", None)]),
    S("pescanik", "Peščanik", CRITICAL, "#a99463", [("https://pescanik.net/feed/", None)]),
    S("zoomer", "Zoomer", CRITICAL, "#9a5bd0", [("https://zoomer.rs/feed/", None)], on=False),

    S("forbes", "Forbes Srbija", BUSINESS, "#8a6d3b", [("https://forbes.n1info.rs/feed/", "Economy")]),
    S("novaekonomija", "Nova ekonomija", BUSINESS, "#3c8d8d", [("https://novaekonomija.rs/feed", "Economy")]),
    S("sportklub", "Sport Klub", BUSINESS, "#2e9b57", [("https://sportklub.n1info.rs/feed/", "Sport")]),
    S("biznis", "Biznis.rs", BUSINESS, "#4a7fb5", [("https://biznis.rs/feed/", "Economy")], on=False),
    S("bif", "BIF", BUSINESS, "#7b7f3f", [("https://bif.rs/feed/", "Economy")], on=False),
    S("mozzart", "Mozzart Sport", BUSINESS, "#c9a227", [("https://www.mozzartsport.com/rss/0.xml", "Sport")], on=False),
    S("pcpress", "PC Press", BUSINESS, "#c0504d", [("https://pcpress.rs/feed/", "Tech")]),
    S("benchmark", "Benchmark", BUSINESS, "#5e81ac", [("https://benchmark.rs/feed/", "Tech")]),

    S("rts", "RTS", OTHER, "#c8323c", [("https://www.rts.rs/vesti/rss.html", None)], on=False),
    S("politika", "Politika", OTHER, "#6d7684", [("https://www.politika.rs/sr/rss", None)], on=False),
    S("nin", "NIN", OTHER, "#b0343c", [("https://www.nin.rs/rss/najnovije", None)], on=False),
    S("euronews", "Euronews Srbija", OTHER, "#2c6fbb", [("https://www.euronews.rs/rss/srbija", None)], on=False),
    S("tanjug", "Tanjug", OTHER, "#3a6ea5", [("https://www.tanjug.rs/rss/srbija", None)], on=False),
    S("blic", "Blic", OTHER, "#d23b3b", [("https://www.blic.rs/rss/danasnje-vesti", None)], on=False),
    S("b92", "B92", OTHER, "#cc5a28", [("https://www.b92.net/rss/b92/info", None)], on=False),
    S("telegraf", "Telegraf", OTHER, "#b5383f", [("https://www.telegraf.rs/rss/vesti", None)], on=False),
    S("mondo", "Mondo", OTHER, "#4f9d69", [("https://www.mondo.rs/rss/629/Info", None)], on=False),
    S("kurir", "Kurir", OTHER, "#c63a34", [("https://www.kurir.rs/rss/vesti", None)], on=False),
    S("novosti", "Večernje novosti", OTHER, "#b33a3a", [("https://www.novosti.rs/rss/danasnje-vesti", None)], on=False),
    S("republika", "Republika", OTHER, "#8f4b8f", [("https://www.republika.rs/rss/najnovije-vesti", None)], on=False),
    S("informer", "Informer", OTHER, "#d43d2a", [("https://informer.rs/rss/najnovije-vesti", None)], on=False),
    S("alo", "Alo", OTHER, "#d8602c", [("https://www.alo.rs/rss.html", None)], on=False),
]


def all_sources():
    mine = [S(c["id"], c["name"], MINE, "#7f8894", [(c["url"], None)]) for c in store.S("custom")]
    return {s.id: s for s in BUILTIN + mine}


def enabled():
    return {k: s for k, s in all_sources().items() if s.enabled}
