/// Reading the feeds. The parsing is plain functions, so it can run in another isolate. A port of vesti/feeds.py.
library;

import 'dart:convert';
import 'dart:math';

import 'model.dart';
import 'tables.dart';
import 'text.dart';

/// An address made absolute. Whole ones stay exactly as written: they are the articles' ids.
String join(String base, String u) {
  u = u.trim();
  if (u.isEmpty || RegExp(r'^[a-zA-Z][a-zA-Z0-9+.-]*:').hasMatch(u)) return u;
  try {
    return Uri.parse(base).resolve(u).toString();
  } on FormatException {
    return u;
  }
}

const _tracking = {'fbclid', 'ref', 'maca', 'at_medium', 'at_campaign'};

/// Without tracking and #fragment. Must give the same as clean_url() on Windows: it is the article's id.
String cleanUrl(String u) {
  u = u.trim().split('#').first;
  final at = u.indexOf('?');
  if (at < 0) return u;
  String part(String s, String Function(String) f) {
    try {
      return f(s);
    } catch (_) {
      return s;
    }
  }

  final keep = <String>[];
  for (final p in u.substring(at + 1).split('&')) {
    final eq = p.indexOf('=');
    if (eq < 0 || eq == p.length - 1) continue;
    final k = part(p.substring(0, eq), Uri.decodeQueryComponent), v = part(p.substring(eq + 1), Uri.decodeQueryComponent);
    if (!k.startsWith('utm_') && !_tracking.contains(k)) keep.add('${Uri.encodeQueryComponent(k)}=${Uri.encodeQueryComponent(v)}');
  }
  return u.substring(0, at) + (keep.isEmpty ? '' : '?${keep.join('&')}');
}

final _rfc = RegExp(r'(\d{1,2}) (\S+?)\.? (\d{4})(?:,? (\d{1,2}):(\d{2})(?::(\d{2}))?)?\s*(\S+)?');
const _zones = {
  'UT': 0,
  'UTC': 0,
  'GMT': 0,
  'Z': 0,
  'EST': -5,
  'EDT': -4,
  'CST': -6,
  'CDT': -5,
  'MST': -7,
  'MDT': -6,
  'PST': -8,
  'PDT': -7,
};

/// A feed date in seconds. Knows RFC 822, ISO, and Serbian month names (Alo).
int when(String? s) {
  final now = nowSeconds();
  s = (s ?? '').trim();
  var d = DateTime.tryParse(s);
  if (d == null) {
    final m = _rfc.firstMatch(latin(s));
    final month = m == null ? null : monthNames[m[2]!.substring(0, min(3, m[2]!.length)).toLowerCase()];
    if (month != null) {
      int n(int i) => int.parse(m![i] ?? '0');
      final zone = m![7] ?? '', num = RegExp(r'^([+-])(\d{2}):?(\d{2})$').firstMatch(zone);
      final off = num != null
          ? (num[1] == '-' ? -1 : 1) * (int.parse(num[2]!) * 60 + int.parse(num[3]!))
          : _zones[zone.toUpperCase()] == null
          ? null
          : _zones[zone.toUpperCase()]! * 60;
      d = off == null
          ? DateTime(n(3), month, n(1), n(4), n(5), n(6))
          : DateTime.utc(n(3), month, n(1), n(4), n(5), n(6)).subtract(Duration(minutes: off));
    }
  }
  return d == null ? now : min(d.millisecondsSinceEpoch ~/ 1000, now);
}

// ---------------- RSS and Atom ----------------
class _El {
  _El(this.name, this.attrs, this.parent);
  final String name; // without the namespace
  final Map<String, String> attrs;
  final _El? parent;
  final children = <_El>[];
  final text = StringBuffer(); // up to the first child

  Iterable<_El> get all sync* {
    yield this;
    for (final c in children) {
      yield* c.all;
    }
  }
}

final _attr = RegExp(r'''([^\s=/]+)\s*=\s*("[^"]*"|'[^']*')''');
final _xmlEntity = RegExp(r'&(?:(amp|lt|gt|quot|apos)|#(\d+)|#[xX]([0-9a-fA-F]+));');
const _named = {'amp': '&', 'lt': '<', 'gt': '>', 'quot': '"', 'apos': "'"};

String _decode(String s) => !s.contains('&')
    ? s
    : s.replaceAllMapped(_xmlEntity, (m) {
        if (m[1] != null) return _named[m[1]]!;
        final c = m[2] != null ? int.tryParse(m[2]!) : int.tryParse(m[3]!, radix: 16);
        return c == null || c == 0 || c > 0x10ffff || (c >= 0xd800 && c < 0xe000) ? '' : String.fromCharCode(c);
      });

/// A forgiving XML reader: outlets publish feeds with bare & signs and unclosed tags, and one slip must not lose the feed.
_El _xml(String s) {
  final root = _El('', const {}, null);
  var at = root, i = 0;
  void text(String t) {
    if (at.children.isEmpty) at.text.write(t);
  }

  while (i < s.length) {
    final lt = s.indexOf('<', i);
    if (lt < 0) {
      text(_decode(s.substring(i)));
      break;
    }
    if (lt > i) text(_decode(s.substring(i, lt)));
    int past(String end, int from) {
      final e = s.indexOf(end, from);
      return e < 0 ? s.length : e + end.length;
    }

    if (s.startsWith('<![CDATA[', lt)) {
      final e = s.indexOf(']]>', lt);
      text(s.substring(lt + 9, e < 0 ? s.length : e));
      i = e < 0 ? s.length : e + 3;
    } else if (s.startsWith('<!--', lt)) {
      i = past('-->', lt);
    } else if (s.startsWith('<?', lt)) {
      i = past('?>', lt);
    } else if (s.startsWith('<!', lt)) {
      i = past('>', lt);
    } else if (s.startsWith('</', lt)) {
      i = past('>', lt);
      final name = s.substring(lt + 2, max(lt + 2, i - 1)).trim().split(':').last;
      for (_El? e = at; e != null && e != root; e = e.parent) {
        if (e.name == name) {
          at = e.parent!;
          break;
        }
      }
    } else if (lt + 1 < s.length && RegExp('[A-Za-z_]').hasMatch(s[lt + 1])) {
      var e = lt + 1, quote = '';
      while (e < s.length && (quote.isNotEmpty || s[e] != '>')) {
        if (quote.isEmpty && (s[e] == '"' || s[e] == "'")) {
          quote = s[e];
        } else if (s[e] == quote) {
          quote = '';
        }
        e++;
      }
      var tag = s.substring(lt + 1, e);
      final slash = tag.endsWith('/'), closed = slash || const {'br', 'hr'}.contains(tag.toLowerCase());
      if (slash) tag = tag.substring(0, tag.length - 1);
      final sp = tag.indexOf(RegExp(r'\s'));
      final el = _El((sp < 0 ? tag : tag.substring(0, sp)).split(':').last, {
        if (sp > 0)
          for (final m in _attr.allMatches(tag, sp)) m[1]!.split(':').last: _decode(m[2]!.substring(1, m[2]!.length - 1)),
      }, at);
      at.children.add(el);
      if (!closed) at = el;
      i = e + 1;
    } else {
      text('<');
      i = lt + 1;
    }
  }
  return root;
}

class _Item {
  _Item(this.link, this.title, this.summary, this.content, this.image, this.date, this.cats);
  final String link, title, summary, content, image;
  final String? date;
  final List<String> cats;
}

final _clip = RegExp(r'\.(mp3|mp4|m4a|webm)|youtube|youtu\.be');
final _firstPic = RegExp(r'''<img[^>]+?src=["']([^"']+)''');
final _notPic = RegExp(r'pixel|1x1|emoji|feedburner');

List<_Item> _parseRss(String data, String base) {
  final items = _xml(data).all.where((e) => e.name == 'item' || e.name == 'entry').toList();
  if (items.isEmpty) throw const FormatException('u ovom RSS-u nema članaka');
  return [for (final it in items) _parseItem(it, base)];
}

_Item _parseItem(_El it, String base) {
  final f = <String, String>{}, cats = <String>[];
  var img = '';
  for (final el in it.all.skip(1)) {
    final t = el.text.toString().trim(), top = el.parent == it;
    if (el.name == 'category') {
      cats.add(t.isNotEmpty ? t : el.attrs['term'] ?? '');
    } else if (el.name == 'link' && top) {
      if ((el.attrs['rel'] ?? 'alternate') == 'alternate') f.putIfAbsent('link', () => t.isNotEmpty ? t : el.attrs['href'] ?? '');
    } else if (const {'enclosure', 'content', 'thumbnail'}.contains(el.name) && (el.attrs['url'] ?? '').isNotEmpty) {
      final url = el.attrs['url']!, type = el.attrs['type'] ?? '';
      if (img.isEmpty && !_clip.hasMatch(url) && !type.contains('audio') && !type.contains('video')) img = url;
    } else if (const {'image', 'url', 'img'}.contains(el.name) && t.startsWith('http')) {
      if (img.isEmpty) img = t;
    } else if (top && t.isNotEmpty) {
      f.putIfAbsent(el.name, () => t);
    }
  }
  String first(List<String> keys) => keys.map((k) => f[k] ?? '').firstWhere((v) => v.isNotEmpty, orElse: () => '');
  final body = first(['encoded', 'content']), desc = first(['description', 'summary']);
  if (img.isEmpty) {
    final m = _firstPic.firstMatch(unescape(desc + body));
    if (m != null && !_notPic.hasMatch(m[1]!)) img = m[1]!;
  }
  return _Item(
    join(base, first(['link', 'guid'])),
    f['title'] ?? '',
    desc,
    body,
    img.isEmpty ? '' : join(base, unescape(img)),
    first(['pubDate', 'published', 'updated', 'date']),
    cats,
  );
}

List<_Item> _parseWp(String data) => [
  for (final p in jsonDecode(data) as List)
    _Item(
      p['link'] as String,
      p['title']['rendered'] as String,
      p['excerpt']['rendered'] as String,
      p['content']['rendered'] as String,
      ((p['_embedded']?['wp:featuredmedia'] as List?)?.firstOrNull as Map?)?['source_url'] as String? ?? '',
      '${p['date_gmt']}+00:00',
      [
        for (final g in p['_embedded']?['wp:term'] as List? ?? const [])
          for (final t in g as List) t['name'] as String,
      ],
    ),
];

/// The summary, ending on a whole word (many feeds cut theirs mid-word).
String teaser(String s, [int most = 600]) {
  if (s.length > most) s = '${s.substring(0, most).replaceFirst(RegExp(r'[ .…]+$'), '')}…';
  if (s.isNotEmpty && !'.!?…"”“\'’):'.contains(s[s.length - 1]) && s.contains(' ')) {
    s = '${s.substring(0, s.lastIndexOf(' ')).replaceFirst(RegExp(r'[ ,;:\-–]+$'), '')}…';
  }
  return s;
}

final _tail = RegExp(r'\s*(The post .+ (?:appeared first|first appeared) on .+|Čitaj dalje.*|Pročitaj još.*|\[…\]|\[&hellip;\])$');

/// One downloaded feed -> its articles, without those older than [oldest].
List<Article> parseFeed(Source src, String url, String? topic, String data, int oldest) {
  final out = <Article>[];
  for (final a in src.wp ? _parseWp(data) : _parseRss(data, url)) {
    final title = strip(a.title), ts = when(a.date);
    if (title.isEmpty || !a.link.startsWith('http') || ts < oldest) continue;
    final link = cleanUrl(a.link), summary = strip(a.summary).replaceFirst(_tail, '');
    out.add(
      Article(
        id: link,
        link: link,
        source: src.id,
        title: title,
        ts: ts,
        content: a.content.length > 200000 ? a.content.substring(0, 200000) : a.content,
        image: a.image,
        summary: teaser(summary.isNotEmpty ? summary : strip(a.content)),
        section: topic ?? (src.tags ? sectionFor(link, a.cats) : ''),
        promo: isPromo(link, a.cats),
      ),
    );
  }
  return out;
}
