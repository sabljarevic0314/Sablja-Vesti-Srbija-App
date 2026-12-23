"""SQLite: articles, read/saved marks, settings and feed state. One connection behind a lock."""

import json
import sqlite3
import threading
import time

from .config import DB_FILE, DEFAULTS, KEEP_SR

_lock = threading.RLock()
_db = sqlite3.connect(DB_FILE, check_same_thread=False)
_db.row_factory = sqlite3.Row
_db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS articles(id TEXT PRIMARY KEY, source TEXT, title TEXT, summary TEXT, content TEXT,
  image TEXT, link TEXT, ts INTEGER, section TEXT, promo INTEGER DEFAULT 0, read INTEGER DEFAULT 0, saved INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS articles_ts ON articles(source, ts);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
""")
COLS = "id, source, title, summary, image, link, ts, section, promo, read, saved"
_settings = {}


def meta(k, default=None):
    with _lock:
        r = _db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return json.loads(r[0]) if r else default


def set_meta(k, v):
    with _lock, _db:
        _db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))


_settings.update(meta("settings", {}))
if _settings.get("keep") not in KEEP_SR:
    _settings.pop("keep", None)       # 7 or 30 days, from an earlier build


if meta("topics", 1) < 2:         # data from the first build: topics are worked out better. Drop the doubtful ones and read every feed afresh.
    with _lock, _db:
        _db.execute("UPDATE articles SET section='' WHERE section='Society' OR source='dw'")
        _db.execute("DELETE FROM meta WHERE k LIKE 'feed:%' OR k='updated'")   # refresh right away
    set_meta("topics", 2)


def S(k):
    return _settings.get(k, DEFAULTS[k])


def setv(k, v):
    _settings[k] = v
    set_meta("settings", _settings)


def keep_days():
    return int(S("keep"))


def forget_feeds():
    """Read every feed afresh next time, not only what changed."""
    with _lock, _db:
        _db.execute("DELETE FROM meta WHERE k LIKE 'feed:%'")


def add(items):
    """Insert new articles, refresh the text of known ones (a saved one keeps its stored text). Returns how many were new."""
    new = 0
    with _lock, _db:
        for a in items:
            cur = _db.execute(
                "INSERT OR IGNORE INTO articles(id,source,title,summary,content,image,link,ts,section,promo) "
                "VALUES(:id,:source,:title,:summary,:content,:image,:link,:ts,:section,:promo)", a)
            if cur.rowcount:
                new += 1
            else:
                _db.execute("UPDATE articles SET title=:title, summary=:summary, promo=:promo, "
                            "content=CASE WHEN saved=1 AND content<>'' THEN content ELSE :content END, "
                            "image=COALESCE(NULLIF(:image,''),image), section=COALESCE(NULLIF(section,''),:section) "
                            "WHERE id=:id", a)
    return new


def _rows(where, args, limit):
    with _lock:
        return [dict(r) for r in _db.execute(
            f"SELECT {COLS} FROM articles WHERE {where} ORDER BY ts DESC LIMIT ?", (*args, limit))]


def recent(ids, hours, limit=4000):
    ids = list(ids)
    return _rows(f"source IN ({','.join('?' * len(ids))}) AND ts>?", (*ids, time.time() - hours * 3600), limit) if ids else []


def saved():
    return _rows("saved=1", (), 2000)


def everything(limit=60000):
    return _rows("1", (), limit)


def content(aid):
    with _lock:
        r = _db.execute("SELECT content FROM articles WHERE id=?", (aid,)).fetchone()
    return (r[0] or "") if r else ""


def mark(aid, field, on):
    assert field in ("read", "saved")
    with _lock, _db:
        _db.execute(f"UPDATE articles SET {field}=? WHERE id=?", (int(on), aid))


def save_content(aid, html):
    """Keep a saved article's full text, so it stays readable offline."""
    with _lock, _db:
        _db.execute("UPDATE articles SET content=? WHERE id=?", (html, aid))


def set_image(aid, url):
    with _lock, _db:
        _db.execute("UPDATE articles SET image=? WHERE id=?", (url, aid))


def without_image(ids, limit):
    ids = list(ids)
    return _rows(f"image='' AND source IN ({','.join('?' * len(ids))})", ids, limit) if ids else []


def prune():
    """Drop unsaved articles past their days. Once a third of the file is empty, give that space back to the disk."""
    with _lock:
        with _db:
            _db.execute("DELETE FROM articles WHERE saved=0 AND ts<?", (time.time() - keep_days() * 86400,))
        free, pages = (_db.execute("PRAGMA " + p).fetchone()[0] for p in ("freelist_count", "page_count"))
        if free > 500 and free * 3 > pages:
            _db.execute("VACUUM")
            _db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
