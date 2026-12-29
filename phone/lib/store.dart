/// SQLite: articles, read/saved marks, settings and feed state. The same file and tables as the earlier Python app,
/// so an update over it keeps what was saved.
library;

import 'dart:convert';
import 'dart:io';

import 'package:sqflite/sqflite.dart';

import 'model.dart';
import 'tables.dart';
import 'text.dart';

const _cols = 'id, source, title, summary, image, link, ts, section, promo, read, saved';
const _defaults = <String, Object>{
  'theme': 'Black',
  'latin': true,
  'group': true,
  'hide_promo': true,
  'refresh': '10 minutes',
  'keep': '3',
  'text_size': 17,
  'update_auto': true,
  'muted': <Object?>[],
  'on': <String, Object?>{},
  'custom': <Object?>[],
};

/// What the list-making needs of the settings; plain data, so it can go to another isolate.
class Prefs {
  const Prefs(this.latin, this.hidePromo, this.muted);
  final bool latin, hidePromo;
  final List<String> muted;
}

class Store {
  Store._(this._db, this.dir);
  final Database _db;
  final Directory dir; // vesti.db and images/
  final _settings = <String, Object?>{};
  final _meta = <String, Object?>{};

  static Future<Store> open(Directory dir, [DatabaseFactory? factory]) async {
    await Directory('${dir.path}/images').create(recursive: true);
    final db = await (factory ?? databaseFactory).openDatabase(
      '${dir.path}/vesti.db',
      options: OpenDatabaseOptions(onConfigure: (db) => db.rawQuery('PRAGMA journal_mode=WAL')),
    );
    await db.execute(
      'CREATE TABLE IF NOT EXISTS articles(id TEXT PRIMARY KEY, source TEXT, title TEXT, summary TEXT, content TEXT, '
      'image TEXT, link TEXT, ts INTEGER, section TEXT, promo INTEGER DEFAULT 0, read INTEGER DEFAULT 0, saved INTEGER DEFAULT 0)',
    );
    await db.execute('CREATE INDEX IF NOT EXISTS articles_ts ON articles(source, ts)');
    await db.execute('CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)');
    final s = Store._(db, dir);
    for (final r in await db.query('meta')) {
      s._meta[r['k'] as String] = jsonDecode(r['v'] as String);
    }
    s._settings.addAll(((s._meta['settings'] ?? {}) as Map).cast());
    if (!const {'2', '3'}.contains(s._settings['keep'])) s._settings.remove('keep');
    return s;
  }

  Future<void> close() => _db.close();

  // ---------------- settings ----------------
  Object? meta(String k) => _meta[k];
  Future<void> setMeta(String k, Object? v) {
    _meta[k] = v;
    return _db.insert('meta', {'k': k, 'v': jsonEncode(v)}, conflictAlgorithm: ConflictAlgorithm.replace);
  }

  T get<T>(String k) => (_settings[k] ?? _defaults[k]) as T;
  Future<void> set(String k, Object v) {
    _settings[k] = v;
    return setMeta('settings', _settings);
  }

  int get keepDays => int.parse(get<String>('keep'));
  int get oldest => nowSeconds() - keepDays * 86400;
  Prefs get prefs => Prefs(get('latin'), get('hide_promo'), [for (final w in get<List>('muted')) fold('$w')]);

  // ---------------- outlets ----------------
  Map<String, Source> get sources => {
    for (final s in builtin) s.id: s,
    for (final c in get<List>('custom')) c['id'] as String: Source(c['id'], c['name'], own, 0xff7f8894, [(c['url'], null)]),
  };
  bool isOn(Source s) => get<Map>('on')[s.id] as bool? ?? s.on;
  List<Source> get enabled => [
    for (final s in sources.values)
      if (isOn(s)) s,
  ];
  Future<void> turn(Map<String, bool> which) => set('on', {...get<Map>('on'), ...which});

  /// Read every feed afresh next time, not only what changed.
  Future<void> forgetFeeds() {
    _meta.removeWhere((k, _) => k.startsWith('feed:'));
    return _db.delete('meta', where: "k LIKE 'feed:%'");
  }

  // ---------------- articles ----------------
  /// Insert new articles, refresh the text of known ones (a saved one keeps its stored text). Returns how many were new.
  Future<int> add(List<Article> items) => items.isEmpty
      ? Future.value(0)
      : _db.transaction((t) async {
          final known = <Object?>{};
          for (var i = 0; i < items.length; i += 500) {
            final part = items.skip(i).take(500).map((a) => a.id).toList();
            known.addAll((await t.rawQuery('SELECT id FROM articles WHERE id IN (${_marks(part)})', part)).map((r) => r['id']));
          }
          var fresh = 0;
          final b = t.batch();
          for (final a in items) {
            final promo = a.promo ? 1 : 0;
            if (known.add(a.id)) {
              fresh++;
              b.insert('articles', {
                'id': a.id, 'source': a.source, 'title': a.title, 'summary': a.summary, 'content': a.content, //
                'image': a.image, 'link': a.link, 'ts': a.ts, 'section': a.section, 'promo': promo,
              });
            } else {
              b.rawUpdate(
                "UPDATE articles SET title=?, summary=?, promo=?, content=CASE WHEN saved=1 AND content<>'' THEN content ELSE ? END, "
                "image=COALESCE(NULLIF(?,''),image), section=COALESCE(NULLIF(section,''),?) WHERE id=?",
                [a.title, a.summary, promo, a.content, a.image, a.section, a.id],
              );
            }
          }
          await b.commit(noResult: true);
          return fresh;
        });

  static String _marks(List x) => List.filled(x.length, '?').join(',');

  /// Newest first. Read in small parts: a big answer is unpacked on the screen's own thread and would make it stutter.
  Future<List<Article>> _rows(String where, List<Object?> args, int limit) async {
    final out = <Article>[];
    while (out.length < limit) {
      final part = await _db.rawQuery('SELECT $_cols FROM articles WHERE $where ORDER BY ts DESC, id LIMIT 400 OFFSET ${out.length}', args);
      out.addAll(part.map(Article.row));
      if (part.length < 400) break;
    }
    return out;
  }

  Future<List<Article>> recent(Iterable<String> ids, [int limit = 4000]) async {
    final l = ids.toList();
    return l.isEmpty ? [] : _rows('source IN (${_marks(l)}) AND ts>?', [...l, oldest], limit);
  }

  Future<List<Article>> saved() => _rows('saved=1', [], 2000);
  Future<List<Article>> everything() => _rows('1', [], 60000);
  Future<List<Article>> withoutImage(Iterable<String> ids, int limit) async {
    final l = ids.toList();
    return l.isEmpty ? [] : _rows("image='' AND source IN (${_marks(l)})", l, limit);
  }

  Future<String> content(String id) async =>
      (await _db.query('articles', columns: ['content'], where: 'id=?', whereArgs: [id])).firstOrNull?['content'] as String? ?? '';

  Future<void> _put(String id, String field, Object v) => _db.update('articles', {field: v}, where: 'id=?', whereArgs: [id]);
  Future<void> markRead(String id) => _put(id, 'read', 1);
  Future<void> markSaved(String id, bool on) => _put(id, 'saved', on ? 1 : 0);
  Future<void> setContent(String id, String html) => _put(id, 'content', html);
  Future<void> setImage(String id, String url) => _put(id, 'image', url);

  /// Drop unsaved articles past their days. Once a third of the file is empty, give that space back.
  Future<void> prune() async {
    await _db.delete('articles', where: 'saved=0 AND ts<?', whereArgs: [oldest]);
    Future<int> pragma(String p) async => (await _db.rawQuery('PRAGMA $p')).first.values.first as int;
    final free = await pragma('freelist_count');
    if (free > 500 && free * 3 > await pragma('page_count')) {
      await _db.execute('VACUUM');
      await _db.rawQuery('PRAGMA wal_checkpoint(TRUNCATE)');
    }
  }
}
