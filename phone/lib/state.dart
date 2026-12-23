/// The data every screen shares, and refreshing it. Heavy work (parsing, grouping) runs in other isolates.
library;

import 'dart:async';
import 'dart:io';
import 'dart:isolate';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';

import 'article.dart';
import 'feeds.dart';
import 'model.dart';
import 'net.dart';
import 'pics.dart';
import 'store.dart';
import 'tables.dart';
import 'text.dart';

const refreshMinutes = {'5 minutes': 5, '10 minutes': 10, '30 minutes': 30, 'Only when I ask': 0};
const unknown = Source('?', 'Uklonjen medij', own, 0xff7f8894, []);

/// Everything the lists show, worked out from the database.
class News {
  News(this.arts, this.groups, this.deep, this.mine, this.picked) {
    for (final g in groups) {
      for (final a in g) {
        of[a.id] = g;
      }
    }
    for (final a in arts) {
      counts[a.source] = (counts[a.source] ?? 0) + 1;
    }
  }
  final List<Article> arts, deep;
  final List<List<Article>> groups;
  final String? picked; // the outlet `mine` belongs to
  List<Article> mine;
  final of = <String, List<Article>>{};
  final counts = <String, int>{};

  Iterable<Article> get all => arts.followedBy(deep).followedBy(mine);
}

/// Settings applied to rows from the database: script, muted words, sponsored articles.
List<Article> prepare(List<Article> arts, Prefs p) {
  final out = <Article>[];
  for (final a in arts) {
    if (!a.saved) {
      if (a.promo && p.hidePromo) continue;
      if (p.muted.isNotEmpty) {
        final t = fold('${a.title} ${a.summary}');
        if (p.muted.any(t.contains)) continue;
      }
    }
    if (p.latin) {
      a
        ..title = latin(a.title)
        ..summary = latin(a.summary);
    }
    if (a.image == 'none') a.image = '';
    out.add(a);
  }
  return out;
}

News _compute((List<Article>, List<Article>, List<Article>, String?, Prefs) d) {
  final (all, deep, mine, picked, prefs) = d;
  final arts = prepare(all, prefs), groups = cluster(arts);
  guessSections(arts, groups);
  final have = {for (final a in arts) a.id: a};
  List<Article> share(List<Article> l) => [for (final a in prepare(l, prefs)) have[a.id] ?? a];
  final m = share(mine);
  guessSections([...arts, ...m.where((a) => !have.containsKey(a.id))]);
  return News(arts, groups, share(deep), m, picked);
}

List<(String, Article)> _index((List<Article>, Prefs) d) => [for (final a in prepare(d.$1, d.$2)) (fold('${a.title} ${a.summary}'), a)];

/// Main stories: what most outlets are writing about, newest and widest coverage first.
List<Article> topStories(News news, String topic, int now) {
  final ranked = <(double, List<Article>)>[], rest = <List<Article>>[];
  for (final g in news.groups) {
    final sec = commonest(g.map((a) => a.section).where((s) => s.isNotEmpty)) ?? '';
    final outlets = g.map((a) => a.source).toSet().length;
    final hours = (now - g.fold(0, (s, a) => s + a.ts) / g.length) / 3600;
    if ((topic == 'All' || sec == topic) && outlets >= 2 && hours <= 48) {
      ranked.add((outlets * pow(0.5, hours / 10).toDouble(), g));
    } else if (topic != 'All' && g.first.section == topic) {
      rest.add(g);
    }
  }
  final out = [for (final i in sortedOrder(ranked.length, (x, y) => ranked[y].$1.compareTo(ranked[x].$1))) ranked[i].$2];
  if (out.length < 12 && topic != 'All') {
    // a quiet topic: add single-outlet stories
    out.addAll([for (final i in sortedOrder(rest.length, (x, y) => rest[y].first.ts - rest[x].first.ts)) rest[i]].take(24));
  }
  // the version that stands for a story: one with a picture, then the newest
  return [
    for (final g in out.take(49))
      g.reduce((a, b) => a.image.isEmpty != b.image.isEmpty ? (a.image.isEmpty ? b : a) : (b.ts > a.ts ? b : a)),
  ];
}

class AppState extends ChangeNotifier {
  AppState(this.store) : pics = Pics(Directory('${store.dir.path}/images'));

  final Store store;
  final Pics pics;
  News news = News([], [], [], [], null);
  News? waiting; // freshly loaded news held back so the list doesn't move while you read
  int waitingCount = 0;
  Map<String, String> errors = {}; // outlet -> why it didn't answer
  bool busy = false;
  bool loaded = false;
  String? outlet; // the outlet picked in the list, and shown under Najnovije
  List<Article> savedOnes = [];
  Future<List<(String, Article)>>? _searchable;
  late double updated = (store.meta('updated') as num? ?? 0).toDouble();
  void Function(String message, {bool error}) toast = (_, {error = false}) {};
  int shown = 0; // grows when other stories take a list's place: it then starts at the top
  Timer? _timer;
  double _tried = 0;

  Source source(String id) => _sources[id] ?? unknown;
  late Map<String, Source> _sources = store.sources;
  List<Article> group(Article a) => news.of[a.id] ?? [a];
  int outlets(Article a) => group(a).map((x) => x.source).toSet().length;

  /// Something small changed: let the screens show it.
  void touch() => notifyListeners();

  // ---------------- making the lists ----------------
  int _made = 0;

  Future<News> _load() async {
    final on = store.enabled, picked = outlet;
    final d = (
      await store.recent(on.map((s) => s.id)),
      await store.recent(on.where((s) => s.deep).map((s) => s.id), 400),
      picked == null ? <Article>[] : await store.recent([picked], 2000),
      picked,
      store.prefs,
    );
    return compute(_compute, d);
  }

  void _use(News n) {
    // read or saved while this was being made
    final old = {for (final a in news.all) a.id: a};
    for (final a in n.all) {
      if (old[a.id] case final Article o) {
        a
          ..read = a.read || o.read
          ..saved = o.saved;
      }
    }
    if (n.picked != outlet) n.mine = news.mine;
    news = n;
    waiting = null;
    waitingCount = 0;
    _sources = store.sources;
    errors.removeWhere((k, _) => _sources[k] == null || !store.isOn(_sources[k]!));
    if (outlet != null && !(_sources[outlet] != null && store.isOn(_sources[outlet]!))) outlet = null;
    _searchable = null;
    loaded = true;
  }

  Future<void> reload() async {
    final n = ++_made, made = await _load();
    if (n != _made) return; // a later one is on its way
    _use(made);
    await loadSaved();
  }

  Future<void> loadSaved() async {
    savedOnes = prepare(await store.saved(), store.prefs);
    notifyListeners();
  }

  void takeWaiting() {
    if (waiting == null) return;
    _use(waiting!);
    shown++;
    notifyListeners();
  }

  Future<void> pickOutlet(String? id) async {
    outlet = id;
    final mine = id == null ? <Article>[] : await store.recent([id], 2000);
    if (outlet != id) return; // another one was picked meanwhile
    final have = {for (final a in news.arts) a.id: a};
    news.mine = [for (final a in prepare(mine, store.prefs)) have[a.id] ?? a];
    shown++;
    notifyListeners();
  }

  // ---------------- refreshing ----------------
  Future<(int, Map<String, String>)> _fetchFeeds(List<Source> srcs) async {
    var fresh = 0;
    final failed = <String, String>{}, ok = <String>{};
    await pool(
      [
        for (final s in srcs)
          for (final f in s.feeds) (s, f),
      ],
      8,
      (job) async {
        final (s, (url, topic)) = job;
        try {
          final items = await readFeed(s, url, topic);
          ok.add(s.id);
          fresh += await store.add(items);
        } catch (e) {
          failed[s.id] = explain(e);
        }
      },
    );
    await store.prune();
    return (fresh, failed..removeWhere((k, _) => ok.contains(k)));
  }

  /// One feed; nothing when it hasn't changed.
  Future<List<Article>> readFeed(Source s, String url, String? topic) async {
    final state = store.meta('feed:$url') as Map? ?? const {}, oldest = store.oldest;
    final r = await fetch(
      url,
      headers: {if (state['etag'] != null) 'If-None-Match': state['etag'], if (state['mod'] != null) 'If-Modified-Since': state['mod']},
    );
    if (r.status == 304) return [];
    final text = r.text, items = await Isolate.run(_parser(s, url, topic, text, oldest));
    await store.setMeta('feed:$url', {'etag': r.headers.value('etag'), 'mod': r.headers.value('last-modified')});
    return items;
  }

  /// Made here so that the isolate gets only these values, not the whole app.
  static List<Article> Function() _parser(Source s, String url, String? topic, String text, int oldest) =>
      () => parseFeed(s, url, topic, text, oldest);

  /// Fetch news. [quiet] (the timer): offer the new stories instead of moving the list being read.
  Future<void> refresh({List<Source>? only, bool quiet = false}) async {
    if (busy) {
      if (only == null) return;
      while (busy) {
        await Future<void>.delayed(const Duration(milliseconds: 200));
      }
    }
    busy = true;
    notifyListeners();
    final srcs = only ?? store.enabled, had = news.arts.isNotEmpty;
    var lost = const <String, String>{};
    try {
      final int fresh;
      (fresh, lost) = await _fetchFeeds(srcs);
      final asked = srcs.map((s) => s.id).toSet();
      errors = {
        for (final e in errors.entries)
          if (!asked.contains(e.key)) e.key: e.value,
        ...lost,
      };
      if (lost.length < srcs.length && only == null) {
        updated = nowSeconds().toDouble();
        await store.setMeta('updated', updated);
      }
      if (fresh > 0 || only != null || !had) {
        final n = ++_made, made = await _load();
        if (n == _made) {
          if (quiet && had) {
            final known = {for (final a in news.arts) a.id};
            waitingCount = made.arts.where((a) => !known.contains(a.id)).length;
            waiting = waitingCount > 0 ? made : null;
          } else {
            _use(made);
          }
        }
      } else if (!quiet && waiting != null) {
        _use(waiting!);
      }
    } finally {
      busy = false;
      notifyListeners();
    }
    if (!quiet && srcs.isNotEmpty && lost.length == srcs.length) {
      toast('Sajtovi sa vestima nisu dostupni. Proverite internet vezu.', error: true);
    }
    await _fillImages(srcs);
    await trimPics();
  }

  /// Outlets whose feeds carry no pictures: look each new article's picture up once, a few at a time.
  Future<void> _fillImages(List<Source> srcs) async {
    final found = <String, String>{};
    await pool(await store.withoutImage(srcs.map((s) => s.id), 120), 4, (a) async {
      var img = '';
      try {
        img = ogImage((await fetch(a.link)).text);
      } catch (_) {
        // counts as looked up
      }
      await store.setImage(a.id, img.isEmpty ? 'none' : img);
      if (img.isNotEmpty) found[a.id] = img;
    });
    if (found.isEmpty) return;
    for (final a in news.all.followedBy(waiting?.all ?? const [])) {
      a.image = found[a.id] ?? a.image;
    }
    notifyListeners();
  }

  Future<void> trimPics({bool everything = false}) async {
    final keep = <String>{};
    for (final a in await store.saved()) {
      keep
        ..add(a.image)
        ..addAll(picturesIn(await store.content(a.id)));
    }
    await pics.trim(everything ? null : store.keepDays, keep);
  }

  /// Starts the clock: news is fetched when due while the app is on screen.
  void start() {
    _timer ??= Timer.periodic(const Duration(seconds: 20), (_) => tick());
    tick();
  }

  void stop() {
    _timer?.cancel();
    _timer = null;
  }

  void tick() {
    final now = nowSeconds(), every = refreshMinutes[store.get<String>('refresh')] ?? 10;
    if (every == 0 || busy || store.enabled.isEmpty || now - updated < every * 60 || now - _tried < 120) {
      return notifyListeners(); // "pre 5 min" moves on
    }
    _tried = now.toDouble();
    unawaited(refresh(quiet: true).catchError((Object e) => debugPrint('refresh: $e')));
  }

  // ---------------- one article ----------------
  void markRead(Article a) {
    if (a.read) return;
    for (final x in news.all.followedBy(savedOnes)) {
      if (x.id == a.id) x.read = true;
    }
    a.read = true;
    unawaited(store.markRead(a.id));
    notifyListeners();
  }

  Future<void> toggleSaved(Article a) async {
    final on = !a.saved;
    a.saved = on;
    for (final x in news.all.followedBy(savedOnes).followedBy(waiting?.all ?? const [])) {
      if (x.id == a.id) x.saved = on;
    }
    notifyListeners();
    toast(on ? 'Sačuvano' : 'Uklonjeno iz sačuvanih');
    await store.markSaved(a.id, on);
    await loadSaved();
    if (on) unawaited(_keep(a));
  }

  /// Store a saved article's text and pictures for reading without internet.
  Future<void> _keep(Article a) async {
    final (got, full) = await readArticle(a);
    if (full && a.saved) await store.setContent(a.id, toHtml(got));
    final want = {
      a.image,
      ...got.where((b) => b.kind == 'img').take(25).map((b) => b.url),
      ...got.where((b) => b.kind == 'video').map((b) => b.poster),
    }..remove('');
    await Future.wait(want.map(pics.get));
  }

  static List<Block> Function() _html(String body, String link, String lead) =>
      () => fromHtml(body, link, lead);
  static List<Block> Function() _page(String page, String link, String lead) =>
      () => fromPage(page, link, lead);

  /// (blocks, complete?). Falls back to the summary when the page gives no text.
  Future<(List<Block>, bool)> readArticle(Article a) async {
    final body = await store.content(a.id), link = a.link, lead = a.image;
    var got = body.contains('<') ? await Isolate.run(_html(body, link, lead)) : <Block>[];
    bool hasVideo(List<Block> l) => l.any((b) => b.kind == 'video');
    // feeds often leave videos out
    final promised = RegExp(r'\bvideo\b|\bsnim').hasMatch(fold(a.title)) && !hasVideo(got);
    if (textSize(got) < 900 || promised) {
      try {
        final text = (await fetch(link)).text, page = await Isolate.run(_page(text, link, lead));
        if (textSize(page) > textSize(got) || (promised && textSize(page) > 0.8 * textSize(got) && hasVideo(page))) got = page;
      } catch (_) {
        // what the feed gave has to do
      }
    }
    final full = textSize(got) > max(250, a.summary.length * 0.8);
    if (!full) got = [if (a.summary.isNotEmpty) Block('p', a.summary), ...got.where((b) => b.isMedia)];
    return (await _resolve(got, link), full);
  }

  /// Look up the players that only give a number. Without its file the card opens the article.
  Future<List<Block>> _resolve(List<Block> got, String link) async {
    if (!got.any((b) => b.url.startsWith(targetPlayer))) return got;
    final all = await Future.wait(
      got.map((b) async {
        if (!b.url.startsWith(targetPlayer)) return b;
        try {
          final page = await fetch(b.url).timeout(const Duration(seconds: 8));
          final (url, name, image) = targetFile(page.text);
          if (url.isNotEmpty) return Block.media('video', url, b.caption.isEmpty ? name : b.caption, image);
        } catch (_) {
          // open the article instead
        }
        return Block.media('video', link, b.caption);
      }),
    );
    final out = <Block>[];
    for (final b in all) {
      if (b.kind != 'video' || !out.contains(b)) out.add(b);
    }
    return out;
  }

  // ---------------- search ----------------
  Future<List<Article>> search(String query) async {
    final words = fold(query).split(RegExp(r'\s+')).where((w) => w.isNotEmpty).toList();
    if (words.isEmpty) return [];
    final all = await (_searchable ??= store.everything().then((l) => compute(_index, (l, store.prefs))));
    final have = {for (final a in news.all) a.id: a};
    return [for (final (_, a) in all.where((x) => words.every(x.$1.contains)).take(400)) have[a.id] ?? a];
  }

  // ---------------- outlets ----------------
  Timer? _settle;
  final pending = <String>{}; // switched on, news not fetched yet

  /// Shown at once. The news follows in one go, after the last tap.
  void switchOutlets(Iterable<String> ids, bool on) {
    unawaited(store.turn({for (final id in ids) id: on}));
    on ? pending.addAll(ids) : pending.removeAll(ids.toSet());
    notifyListeners();
    _settle?.cancel();
    _settle = Timer(const Duration(milliseconds: 800), () async {
      final fresh = [
        for (final s in store.enabled)
          if (pending.contains(s.id)) s,
      ];
      if (fresh.isEmpty) return reload();
      await refresh(only: fresh);
      pending.removeAll(fresh.map((s) => s.id));
      notifyListeners();
    });
  }

  /// Returns what to tell the user, and whether it was added.
  Future<(String, bool)> addOutlet(String url, String name) async {
    url = url.trim();
    if (!url.startsWith(RegExp('https?://'))) url = 'https://$url';
    final base = url.replaceFirst(RegExp(r'/+$'), '');
    String? found, why;
    for (final u in {url, '$base/feed/', '$base/rss', '$base/rss.xml', '$base/feed.xml'}) {
      try {
        final r = await fetch(u);
        if (parseFeed(const Source('test', '', own, 0, []), u, null, r.text, store.oldest).isNotEmpty) {
          found = u;
          break;
        }
      } catch (e) {
        why ??= explain(e);
      }
    }
    if (found == null) {
      return ('Na toj adresi nema RSS-a sa vestima (${why ?? 'nema novih članaka'}). Probajte tačnu RSS adresu sajta.', false);
    }
    if (store.sources.values.any((s) => s.feeds.any((f) => f.$1 == found))) return ('Taj medij je već na listi iznad.', false);
    name = name.trim().isEmpty ? Uri.parse(found).host.replaceFirst('www.', '') : name.trim();
    final id = 'my-${sha1.convert(found.codeUnits).toString().substring(0, 10)}';
    await store.set('custom', [
      ...store.get<List>('custom'),
      {'id': id, 'name': name, 'url': found},
    ]);
    _sources = store.sources;
    unawaited(refresh(only: [store.sources[id]!]));
    return ('Dodato: $name.', true);
  }

  Future<void> removeOutlet(String id) async {
    await store.set('custom', [
      for (final c in store.get<List>('custom'))
        if (c['id'] != id) c,
    ]);
    await reload();
  }

  /// Shorter: clean up now. Longer: read the feeds again for the older articles they still list.
  Future<void> keepChanged() async {
    toast('Članci i slike čuvaju se ${store.keepDays} dana');
    if (store.keepDays > 2) {
      await store.forgetFeeds();
      await refresh(only: store.enabled);
    } else {
      await store.prune();
      await trimPics();
      await reload();
    }
  }
}
