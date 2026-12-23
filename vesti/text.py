"""Serbian text helpers: Cyrillic to Latin, HTML to text, sections, and grouping the same story across outlets."""

import html
import math
import re
from collections import Counter, defaultdict

_C2L = dict(zip("абвгдђежзијклмнопрстћуфхцчш", "abvgdđežzijklmnoprstćufhcčš"))
_C2L |= {k.upper(): v.upper() for k, v in _C2L.items()}
_DI = {"љ": "lj", "њ": "nj", "џ": "dž"}
_TABLE = str.maketrans(_C2L | _DI)
_CAP = re.compile("[ЉЊЏ]")


def latin(s):
    """Serbian Cyrillic to Latin; Њ becomes NJ inside an all-caps word and Nj elsewhere."""
    def cap(m):
        around = s[m.end():m.end() + 1] or s[max(0, m.start() - 1):m.start()]
        d = _DI[m[0].lower()]
        return d.upper() if around.isupper() else d.capitalize()
    return _CAP.sub(cap, s).translate(_TABLE) if s else s


_PLAIN = str.maketrans("čćžš", "cczs")


def fold(s):
    """For searching: Latin, lower case, no diacritics."""
    s = latin(s or "").lower().replace("đ", "dj")
    return s.translate(_PLAIN)


def strip(s):
    s = re.sub(r"(?is)<(script|style|figure|iframe).*?</\1>", " ", html.unescape(s or ""))
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\u00ad", "")
    return " ".join(s.split())


# ---------------- sections ----------------
_SEC = [("Sport", "sport kosarka fudbal tenis evroliga nba odbojka vaterpolo reprezentacija superliga"),
        ("Crime", "hronika crna-hronika kriminal kriminal-vesti korupcija-vesti pravosudje sudjenja sudjenje hapsenja hapsenje"),
        ("Politics", "politika izbori politics"),
        ("Economy", "ekonomija biznis biz-news finansije novac economy berza privreda energetika"),
        ("Region", "region balkan crna-gora republika-srpska bih hrvatska bosna-i-hercegovina kosovo"),
        ("World", "svet svijet planeta world evropa global globalno rat-u-ukrajini"),
        ("Culture", "kultura kultura-radar film knjige muzika pozoriste umetnost culture"),
        ("Tech", "tehnologija tehnologije nove-tehnologije nauka nauka-i-tehnologija sci-tech scitech it tech tehnopolis"),
        ("Life", "zabava magazin lifestyle showbiz zivot zdravlje putovanja scena poznati recepti stil lepota-i-zdravlje"),
        ("Society", "drustvo beograd obrazovanje ekologija novi-sad nis")]
_SEC_OF = {w: name for name, ws in _SEC for w in ws.split()}
PROMO = {"promo", "pr", "advertorial", "sponzorisano", "oglas", "promocija", "promo-tekst", "pr-tekst"}


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")


def section(link, cats):
    """From the URL's folders first (editors file stories there), then the feed's categories."""
    path = [p.lower() for p in re.sub(r"^https?://[^/]+/", "", link).split("/")[:-1] if p]
    for w in list(reversed(path)) + [slug(c) for c in cats]:
        if w in _SEC_OF:
            return _SEC_OF[w]
    return ""


def is_promo(link, cats):
    return any(slug(c) in PROMO for c in cats) or bool(re.search(r"/(promo|pr|advertorial|sponzorisano)/", link))


HINT_W = 1.4          # how much one telling word counts against the learnt score


# Telling words per topic, as the start of a word (folded). "=" in front: the whole word only.
_HINTS = {name: re.compile(r"\b(?:" + "|".join(w[1:] + r"\b" if w[0] == "=" else w for w in ws.split()) + ")") for name, ws in {
    "Sport": """fudbal kosark tenis =nba evrolig odbojk vaterpol rukomet atletik olimpijsk reprezentativ partizan zvezd djokovic jokic
        utakmic golov strelac trener navijac superlig =fifa =uefa medalj prvenstv =kup =kupa =derbi stadion transfer formul""",
    "Crime": """uhaps hapsen ubistv ubij ubic osumnjic pritvor zadrzavanj tuzilast tuzioc optuzni optuzen presud sudjenj osudjen =mup
        kradj razbojni droga droge kokain narkotik silovan pucnjav zaplen krivicn falsifik istragu kriminal =bombe napadac""",
    "Politics": """izbor vlad skupstin poslani ministar ministr premijer predsednic mandat strank koalicij opozicij =sns =sps glasanj
        glasac kampanj vucic vucev brnabic dacic studentsk =parlament politic referendum =dss =ssp ostavk""",
    "Economy": """ekonom =nbs inflacij =bdp budzet dinar evra kredit =banka =banke  bankarsk investic privred izvoz uvoz
        =cene =cena plate penzij porez akciz kompanij fabrik berz akcij gasovod naft =nis rudnik subvencij trziste""",
    "World": """tramp putin zelensk ukrajin rusij ruski rusk izrael gaza gazi iran kin =sad amerik evropsk =eu nato =nemacka nemack
        francusk britansk london =nju =un sirij papa orban makron""",
    "Region": """=bih bosn hercegov dodik republik.srpsk sarajev mostar banjaluk hrvatsk zagreb plenkovic milanovic crn[aeu].gor podgoric
        spajic kosov kurti pristin makedonij skoplj sloven albanij""",
    "Culture": """film knjig roman pozorist predstav izlozb muzej koncert festival pisac pisc knjizev glum redite galerij slikar
        poezij pesni =album opera balet umetni kulturn =fest""",
    "Tech": """tehnolog telefon smartfon ajfon iphone android samsung xiaomi =apple =epl gugl google majkrosoft microsoft openai chatgpt
        =ai vestack robot softver hardver aplikacij program(?:er|irani) procesor =cip =cipovi cipov laptop racunar kompjuter internet
        hakeri hakersk sajber kaspersky =windows video.igr =igrica playstation satelit svemir =nasa astronom naucnic startap kvant
        elektricn[a-z]*.(?:auto|voz) deepmind nvidia =amd tiktok""",
    "Life": """recept zdravlj lekar bolest vitamin ishran =dijet horoskop pevac pevacic glumic rijaliti moda modn letovanj putovanj turist
        grip virus kolac salat praznic venca trudn""",
    "Society": """skol ucenic nastavni fakultet univerzitet student protest blokad saobrac vremenska rhmz =kise poplav =sneg stanovni
        gradjan komunaln bolnic vatrogas eksplozij ekolog zagadj vodovod struj gradilist sindikat strajk prosvet pravoslavn""",
}.items()}


def hints(a):
    """Telling words found: 2 for each in the headline, 1 for each only in the start of the summary."""
    title, rest = fold(a["title"]), fold(a["summary"][:300])
    out = {}
    for name, rx in _HINTS.items():
        head = set(rx.findall(title))
        n = 2 * len(head) + len(set(rx.findall(rest)) - head)
        if n:
            out[name] = n
    return out


def guess_sections(arts, groups=()):
    """Fill in a topic where the outlet gives none (Insajder, BBC). Marks them a["guessed"].

    First from other outlets' versions of the same story, then from telling words plus a small naive Bayes learnt
    from the articles that do have a topic. Unsure ones stay blank and only show under All.
    """
    for g in groups:
        known = Counter(a["section"] for a in g if a["section"] and not a.get("guessed"))
        for a in g:
            if known and not a["section"]:
                a["section"], a["guessed"] = known.most_common(1)[0][0], True
    words, total = defaultdict(Counter), Counter()
    for a in arts:
        if a["section"] and not a.get("guessed"):
            total[a["section"]] += 1
            words[a["section"]].update(tokens(a).keys())
    n = sum(total.values())
    learnt = n >= 100
    size = {c: sum(w.values()) for c, w in words.items()}
    vocab = len(set().union(*words.values())) if words else 0
    for a in arts:
        if a["section"]:
            continue
        hint = hints(a)
        score = {c: HINT_W * hint.get(c, 0) for c in _HINTS}
        if learnt:
            tk = tokens(a)
            for c in score:
                score[c] += (0.5 * math.log((total[c] + 1) / n) + sum(
                    w * math.log((words[c][t] + 0.3) / (size.get(c, 0) + 0.3 * vocab)) for t, w in tk.items()))
        top = sorted(score.values(), reverse=True)
        if top[0] - top[1] > 0.8:
            a["section"], a["guessed"] = max(score, key=score.get), True


# ---------------- same story ----------------
_STOP = {fold(w) for w in """ali bez bila bile bili bilo bio biti ceo čak dok gde hoće ili iako ima imaju ipak iza iznad jedan
jedna jedno jer još kada kako kao koja koje koji kojih kojim kroz međutim može mogu nad nakon nego neće neka neki nema nije nisu
novi nova novo oko ona oni ono osim ova ovaj ove ovo pod pored posle pred preko prema prvi protiv sada sam samo smo ste šta što
sve svi svoj svoju tako taj toga tokom treba uoči uvek vam više video foto uživo već zašto zbog the and for srbija srbije srbiji
srpski srpska srpske kaže rekao rekla izjavio danas sutra juče godine godina dan dana ljudi blog""".split()}


def tokens(a):
    """Word stems (first 5 letters: Serbian inflects endings) weighted: title 1, start of the summary 0.35."""
    out = {}
    for text, w in ((a["summary"][:220], 0.35), (a["title"], 1.0)):
        for t in re.findall(r"[a-z0-9]+", fold(text)):
            if (len(t) > 2 or t.isdigit()) and t not in _STOP:
                out[t[:5]] = w
    return out


def cluster(arts, threshold=0.36, window=30 * 3600):
    """Group articles about one story. Returns a list of groups, each newest first.

    TF-IDF cosine against the members of each candidate group; the average must pass, so a long chain
    of loosely related pieces (one big event, many separate stories) doesn't melt into a single group.
    """
    toks = [tokens(a) for a in arts]
    df = Counter(t for tk in toks for t in tk)
    n = len(arts) or 1
    vecs = []
    for tk in toks:
        v = {t: w * math.log(1 + n / df[t]) for t, w in tk.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vecs.append({t: x / norm for t, x in v.items()})
    common = max(25, n * 0.06)
    # A pair is compared only when it shares a less common word. Those products are summed straight from the index;
    # the few common words are added only where they could still lift the pair over 0.12.
    rare = [[(t, x) for t, x in v.items() if df[t] <= common] for v in vecs]
    often = [{t: x for t, x in v.items() if df[t] > common} for v in vecs]
    rest = [math.sqrt(sum(x * x for x in v.values())) for v in often]
    index, start, groups, of = defaultdict(list), defaultdict(int), [], {}
    for i in sorted(range(len(arts)), key=lambda i: arts[i]["ts"]):
        near, since = defaultdict(float), arts[i]["ts"] - window
        for t, x in rare[i]:
            posts, k = index[t], start[t]
            while k < len(posts) and arts[posts[k][0]]["ts"] <= since:
                k += 1                                    # too old for this one, and so for all that follow
            start[t] = k
            for j, y in posts[k:] if k else posts:
                near[j] += x * y
        sims, mine, most = defaultdict(float), often[i], rest[i]
        for j, s in near.items():
            if s + most * rest[j] > 0.12:
                other = often[j]
                for t, x in mine.items():
                    if t in other:
                        s += x * other[t]
                if s > 0.12:
                    sims[of[j]] += s
        best = max(sims, key=lambda g: sims[g] / len(groups[g]), default=None)
        if best is not None and sims[best] / len(groups[best]) >= threshold:
            groups[best].append(i)
        else:
            best = len(groups)
            groups.append([i])
        of[i] = best
        for t, x in rare[i]:
            index[t].append((i, x))
    return [[arts[i] for i in reversed(g)] for g in groups]
