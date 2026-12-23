/// Serbian text helpers: Cyrillic to Latin, HTML to text, topics, and grouping the same story across outlets.
/// A port of vesti/text.py: a change to the rules belongs in both.
library;

import 'dart:math';
import 'dart:typed_data';

import 'package:html/parser.dart' as html;

import 'model.dart';
import 'tables.dart';

bool _isUpper(String c) => c.isNotEmpty && c == c.toUpperCase() && c != c.toLowerCase();

/// Serbian Cyrillic to Latin; Њ becomes NJ inside an all-caps word and Nj elsewhere.
String latin(String s) {
  if (!s.codeUnits.any((c) => c >= 0x400 && c < 0x500)) return s;
  final out = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    final c = s[i];
    if (c == 'Љ' || c == 'Њ' || c == 'Џ') {
      final d = cyrillic[c.toLowerCase()]!;
      final around = i + 1 < s.length ? s[i + 1] : (i > 0 ? s[i - 1] : '');
      out.write(_isUpper(around) ? d.toUpperCase() : d[0].toUpperCase() + d.substring(1));
    } else {
      out.write(cyrillic[c] ?? c);
    }
  }
  return out.toString();
}

const _plain = {0x10d: 'c', 0x107: 'c', 0x17e: 'z', 0x161: 's', 0x111: 'dj'};

/// For searching: Latin, lower case, no diacritics.
String fold(String s) {
  s = latin(s).toLowerCase();
  if (!s.codeUnits.any((c) => c > 0x7f)) return s;
  final out = StringBuffer();
  for (final c in s.codeUnits) {
    final p = _plain[c];
    p == null ? out.writeCharCode(c) : out.write(p);
  }
  return out.toString();
}

final _entity = RegExp(r'&(#[xX]?[0-9a-fA-F]+;?|[a-zA-Z][a-zA-Z0-9]*;?)');
final _entities = <String, String>{};

/// HTML entities to characters.
String unescape(String s) =>
    !s.contains('&') ? s : s.replaceAllMapped(_entity, (m) => _entities[m[0]!] ??= html.parseFragment(m[0]).text ?? m[0]!);

final _space = RegExp(r'\s+');
String squeeze(String s) => s.replaceAll(_space, ' ').trim();

final _boxes = RegExp(r'<(script|style|figure|iframe).*?</\1>', caseSensitive: false, dotAll: true);
final _tags = RegExp(r'<[^>]+>');

/// HTML to plain text.
String strip(String s) => squeeze(unescape(unescape(s).replaceAll(_boxes, ' ').replaceAll(_tags, ' ')).replaceAll('\u00ad', ''));

// ---------------- topics ----------------
final _notSlug = RegExp('[^a-z0-9]+');
final _dashes = RegExp(r'^-+|-+$');
String slug(String s) => fold(s).replaceAll(_notSlug, '-').replaceAll(_dashes, '');

final _host = RegExp(r'^https?://[^/]+/');

/// From the address's folders first (editors file stories there), then the feed's categories.
String sectionFor(String link, List<String> cats) {
  final path = link.replaceFirst(_host, '').split('/')..removeLast();
  for (final w in [...path.reversed.map((p) => p.toLowerCase()), ...cats.map(slug)]) {
    if (sectionOf[w] case final String found) return found;
  }
  return '';
}

final _promoPath = RegExp(r'/(promo|pr|advertorial|sponzorisano)/');
bool isPromo(String link, List<String> cats) => cats.any((c) => promoWords.contains(slug(c))) || _promoPath.hasMatch(link);

const _hintWeight = 1.4; // how much one telling word counts against the learnt score
final _hints = {for (final e in hintPatterns.entries) e.key: RegExp(e.value)};

/// Telling words found: 2 for each in the headline, 1 for each only in the start of the summary.
Map<String, int> hints(Article a) {
  final title = fold(a.title), rest = fold(a.summary.length > 300 ? a.summary.substring(0, 300) : a.summary);
  final out = <String, int>{};
  _hints.forEach((name, rx) {
    final head = rx.allMatches(title).map((m) => m[0]!).toSet();
    final n = 2 * head.length + rx.allMatches(rest).map((m) => m[0]!).toSet().difference(head).length;
    if (n > 0) out[name] = n;
  });
  return out;
}

/// The most frequent one; the earliest of equals.
String? commonest(Iterable<String> all) {
  final n = <String, int>{};
  for (final x in all) {
    n[x] = (n[x] ?? 0) + 1;
  }
  String? best;
  n.forEach((k, v) => best = best == null || v > n[best]! ? k : best);
  return best;
}

/// Fill in a topic where the outlet gives none (Insajder, BBC), marked as guessed.
///
/// First from other outlets' versions of the same story, then from telling words plus a small naive Bayes learnt
/// from the articles that do have a topic. Unsure ones stay blank and only show under Sve.
void guessSections(List<Article> arts, [List<List<Article>> groups = const []]) {
  for (final g in groups) {
    final known = commonest(g.where((a) => a.section.isNotEmpty && !a.guessed).map((a) => a.section));
    if (known == null) continue;
    for (final a in g.where((a) => a.section.isEmpty)) {
      a
        ..section = known
        ..guessed = true;
    }
  }
  final words = <String, Map<String, int>>{}, total = <String, int>{};
  for (final a in arts) {
    if (a.section.isEmpty || a.guessed) continue;
    total[a.section] = (total[a.section] ?? 0) + 1;
    final w = words[a.section] ??= {};
    for (final t in tokens(a).keys) {
      w[t] = (w[t] ?? 0) + 1;
    }
  }
  final n = total.values.fold(0, (x, y) => x + y), learnt = n >= 100;
  final size = words.map((c, w) => MapEntry(c, w.values.fold(0, (x, y) => x + y)));
  final vocab = {for (final w in words.values) ...w.keys}.length;
  for (final a in arts) {
    if (a.section.isNotEmpty) continue;
    final hint = hints(a), tk = learnt ? tokens(a) : const <String, double>{};
    String? best;
    var top = double.negativeInfinity, second = double.negativeInfinity;
    for (final c in _hints.keys) {
      var s = _hintWeight * (hint[c] ?? 0);
      if (learnt) {
        final under = (size[c] ?? 0) + 0.3 * vocab, mine = words[c] ?? const {};
        s += 0.5 * log(((total[c] ?? 0) + 1) / n);
        tk.forEach((t, w) => s += w * log(((mine[t] ?? 0) + 0.3) / under));
      }
      if (s > top) {
        second = top;
        top = s;
        best = c;
      } else if (s > second) {
        second = s;
      }
    }
    if (top - second > 0.8) {
      a
        ..section = best!
        ..guessed = true;
    }
  }
}

// ---------------- same story ----------------
final _word = RegExp('[a-z0-9]+'), _digits = RegExp(r'^\d+$');
final _cached = Expando<Map<String, double>>();

/// Word stems (first 5 letters: Serbian inflects endings) weighted: title 1, start of the summary 0.35.
Map<String, double> tokens(Article a) => _cached[a] ??= _tokens(a);

Map<String, double> _tokens(Article a) {
  final out = <String, double>{};
  void add(String text, double w) {
    for (final m in _word.allMatches(fold(text))) {
      final t = m[0]!;
      if ((t.length > 2 || _digits.hasMatch(t)) && !stopWords.contains(t)) out[t.length > 5 ? t.substring(0, 5) : t] = w;
    }
  }

  add(a.summary.length > 220 ? a.summary.substring(0, 220) : a.summary, 0.35);
  add(a.title, 1);
  return out;
}

/// The order that sorts a list, equals in their old order (List.sort does not promise that).
List<int> sortedOrder(int n, int Function(int, int) by) => List.generate(n, (i) => i)
  ..sort((x, y) {
    final d = by(x, y);
    return d != 0 ? d : x - y;
  });

/// Group articles about one story. Each group is newest first.
///
/// TF-IDF cosine against the members of each candidate group; the average must pass, so a long chain of loosely
/// related pieces (one big event, many separate stories) doesn't melt into a single group.
List<List<Article>> cluster(List<Article> arts, {double threshold = 0.36, int window = 30 * 3600}) {
  final toks = [for (final a in arts) tokens(a)], df = <String, int>{};
  for (final tk in toks) {
    for (final t in tk.keys) {
      df[t] = (df[t] ?? 0) + 1;
    }
  }
  final n = max(1, arts.length), common = max(25, n * 0.06);
  // A pair is compared only when it shares a less common word. Those products are summed straight from the index;
  // the few common words are added only where they could still lift the pair over 0.12.
  final rare = <List<(String, double)>>[], often = <Map<String, double>>[], rest = <double>[];
  for (final tk in toks) {
    final v = tk.map((t, w) => MapEntry(t, w * log(1 + n / df[t]!)));
    var norm = sqrt(v.values.fold(0.0, (s, x) => s + x * x));
    if (norm == 0) norm = 1;
    final r = <(String, double)>[], o = <String, double>{};
    v.forEach((t, x) => df[t]! <= common ? r.add((t, x / norm)) : o[t] = x / norm);
    rare.add(r);
    often.add(o);
    rest.add(sqrt(o.values.fold(0.0, (s, x) => s + x * x)));
  }
  final index = <String, List<(int, double)>>{}, start = <String, int>{};
  final groups = <List<int>>[], of = List.filled(arts.length, 0), near = Float64List(arts.length);
  for (final i in sortedOrder(arts.length, (x, y) => arts[x].ts - arts[y].ts)) {
    final since = arts[i].ts - window, touched = <int>[];
    for (final (t, x) in rare[i]) {
      final posts = index[t];
      if (posts == null) continue;
      var k = start[t] ?? 0;
      while (k < posts.length && arts[posts[k].$1].ts <= since) {
        k++; // too old for this one, and so for all that follow
      }
      start[t] = k;
      for (; k < posts.length; k++) {
        final (j, y) = posts[k];
        if (near[j] == 0) touched.add(j);
        near[j] += x * y;
      }
    }
    final sims = <int, double>{}, mine = often[i];
    for (final j in touched) {
      var s = near[j];
      near[j] = 0;
      if (s + rest[i] * rest[j] <= 0.12) continue;
      final other = often[j];
      mine.forEach((t, x) => s += x * (other[t] ?? 0));
      if (s > 0.12) sims[of[j]] = (sims[of[j]] ?? 0) + s;
    }
    int? best;
    var top = 0.0;
    sims.forEach((g, s) {
      if (best == null || s / groups[g].length > top) {
        best = g;
        top = s / groups[g].length;
      }
    });
    if (best != null && top >= threshold) {
      groups[best!].add(i);
    } else {
      best = groups.length;
      groups.add([i]);
    }
    of[i] = best!;
    for (final (t, x) in rare[i]) {
      (index[t] ??= []).add((i, x));
    }
  }
  return [
    for (final g in groups) [for (final i in g.reversed) arts[i]],
  ];
}

// ---------------- words for people ----------------
/// 1 članak, 2 članka, 5 članaka.
String plural(int n, String one, String few, String many) {
  final d = n % 10, h = n % 100;
  return '$n ${d == 1 && h != 11
      ? one
      : d >= 2 && d <= 4 && (h < 12 || h > 14)
      ? few
      : many}';
}

const _days = ['Ponedeljak', 'Utorak', 'Sreda', 'Četvrtak', 'Petak', 'Subota', 'Nedelja'];
const _months = ['januar', 'februar', 'mart', 'april', 'maj', 'jun', 'jul', 'avgust', 'septembar', 'oktobar', 'novembar', 'decembar'];

DateTime _date(int ts) => DateTime.fromMillisecondsSinceEpoch(ts * 1000);
int nowSeconds() => DateTime.now().millisecondsSinceEpoch ~/ 1000;

String age(int ts) {
  final d = max(0, nowSeconds() - ts);
  if (d < 60) return 'upravo sada';
  if (d < 3600) return 'pre ${d ~/ 60} min';
  if (d < 86400) return 'pre ${d ~/ 3600} h';
  return d < 7 * 86400 ? 'pre ${plural(d ~/ 86400, 'dan', 'dana', 'dana')}' : day(ts);
}

String day(int ts) {
  final d = _date(ts), now = DateTime.now();
  bool same(DateTime x) => x.year == d.year && x.month == d.month && x.day == d.day;
  if (same(now)) return 'Danas';
  if (same(DateTime(now.year, now.month, now.day - 1))) return 'Juče';
  return '${_days[d.weekday - 1]}, ${d.day}. ${_months[d.month - 1]}';
}

String clock(int ts) {
  final d = _date(ts);
  return '${'${d.hour}'.padLeft(2, '0')}:${'${d.minute}'.padLeft(2, '0')}';
}

String fullDate(int ts) {
  final d = _date(ts);
  return '${_days[d.weekday - 1]}, ${d.day}. ${_months[d.month - 1]} ${d.year}, ${clock(ts)}';
}
