/// Reader view: an article's text, pictures and videos in reading order. Plain functions, so they can run in another
/// isolate. A port of vesti/article.py: a fix for one outlet's pages belongs in both.
library;

import 'dart:convert';

import 'package:html/dom.dart';
import 'package:html/parser.dart' as html;

import 'feeds.dart' show join;
import 'model.dart';
import 'text.dart';

RegExp _i(String p, {bool dotAll = false}) => RegExp(p, caseSensitive: false, dotAll: dotAll);

const _block = {'p', 'div', 'ul', 'ol', 'table', 'section', 'article', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'img', 'li', 'media'};
final _junk = _i(
  r'\bcomm[A-Z]|related|povezan|srodn|comment|koment|share|social|newsletter|banner|advert|promo|tags?\b|breadcrumb|author-box|'
  r'recommended|najcitan|procitaj|read-?(more|also)|widget|cookie|sidebar|subscribe|donat|caption|instagram|twitter',
);
final _skip = RegExp(
  r'^(procitajte (i|jos)|procitaj (i|jos)|citajte jos|bonus video|pratite nas|podrzite nas|izvor:|foto:|'
  r'pogledajte (i|jos)|prijavite se|the post |preuzmite (nasu )?(android|ios)|\*{2,}|pridruzite se|zapratite|vise informacija:|autorka?, |'
  r'foto |video:|u staroj, novoj)|pratite nas ovde|prati(te)? nas na|na tiktoku',
);
// drops a box even with a video in it
final _junkVideo = _i(r'related|povezan|srodn|recommended|najcitan|procitaj|sidebar|banner|advert|breadcrumb|author-box|comment');

/// The player used by N1, Nova, Danas, Informer, Sport klub: /player/video.json
const targetPlayer = 'https://player.target-video.com/services/get/video/';
const _kinds = {'p': 'p', 'h2': 'h', 'h3': 'h', 'h4': 'h', 'li': 'li', 'blockquote': 'quote'};
final _noPic = _i(r'^data:|\.svg|pixel|1x1|emoji|gravatar|avatar|logo|icon|banner|placeholder|feedburner|spacer|blank\.');
final _picFile = _i(r'\.(jpe?g|png|webp|avif|gif)$');

// ---------------- small tree helpers ----------------
/// The element and everything in it, in reading order. A snapshot: the tree may change while it is walked.
List<Element> _walk(Element el) {
  final out = <Element>[];
  void go(Element e) {
    out.add(e);
    e.children.forEach(go);
  }

  go(el);
  return out;
}

bool _has(Element el, bool Function(Element) test) => el.children.any((c) => test(c) || _has(c, test));

Iterable<Element> _up(Element el) sync* {
  for (var p = el.parent; p != null; p = p.parent) {
    yield p;
  }
}

String _text(Element el) => squeeze(el.text.replaceAll('\u00ad', ''));
String _at(Element el, String k) => el.attributes[k] ?? '';

/// The same element under another tag.
Element _retag(Element el, String tag) {
  final n = Element.tag(tag)..attributes.addAll(el.attributes);
  el.reparentChildren(n);
  el.replaceWith(n);
  return n;
}

Element _media(String kind, String url, [String poster = '', String caption = '']) =>
    Element.tag('media')..attributes.addAll({'kind': kind, 'url': url, 'poster': poster, 'caption': caption});

Block _toBlock(Element m) => Block.media(_at(m, 'kind'), _at(m, 'url'), _at(m, 'caption'), _at(m, 'poster'));

String _path(String url) => url.split(RegExp('[?#]')).first.replaceFirst(RegExp(r'^[a-zA-Z]+://[^/]*'), '');

/// How much text there is.
int textSize(List<Block> got) => got.fold(0, (n, b) => n + b.text.length);

/// The same for every size of one picture: a.width-1200.jpg, a-300x200.jpg, a-scaled.jpg, a=w650-rw.
String picKey(String url) {
  final name = _path(url).split('/').last.replaceFirst(RegExp(r'=w\d+.*$'), '').toLowerCase();
  final key = name.replaceFirst(
    RegExp(r'(\.(width|height|max|fill|format)-\w+|-\d+x\d+|-scaled|-e\d{9,}|\.(jpe?g|png|webp|avif|gif))+$'),
    '',
  );
  return key.isEmpty ? url : key;
}

/// The best address of an `<img>`: the widest one up to 1600 px, lazy loading included. '' for icons, ads and link thumbnails.
String _picUrl(Element img, String base) {
  for (final k in ['width', 'height']) {
    final m = RegExp(r'^(\d+)(px)?$').firstMatch(_at(img, k));
    if (m != null && int.parse(m[1]!) < 120) return '';
  }
  final a = _up(img).where((p) => p.localName == 'a').firstOrNull;
  if (a != null && _at(a, 'href').isNotEmpty && !_picFile.hasMatch(_path(_at(a, 'href')))) {
    return ''; // it leads somewhere else: an ad or another article
  }
  if (_up(img).any((p) => RegExp('recommend|related').hasMatch(_at(p, 'data-e2e') + _at(p, 'aria-labelledby')))) {
    return ''; // BBC's "Najčitanije" in the middle of a story
  }
  if (_at(img, 'data-url').contains(r'${formatId}')) {
    return _at(img, 'data-url').replaceAll(r'${formatId}', '6'); // DW fills in the size with a script
  }
  var widest = 0, best = '';
  for (final k in ['srcset', 'data-srcset', 'data-lazy-srcset']) {
    for (final m in RegExp(r'(\S+)\s+(\d+)w').allMatches(_at(img, k))) {
      final w = int.parse(m[2]!);
      if (w <= 1600 && w >= widest) {
        widest = w;
        best = m[1]!;
      }
    }
  }
  for (final u in [
    best,
    for (final k in ['data-src', 'data-lazy-src', 'data-original', 'src']) _at(img, k),
  ]) {
    if (u.isNotEmpty && !_noPic.hasMatch(u)) {
      final full = join(base, u);
      return full.startsWith('http') ? full : '';
    }
  }
  return '';
}

/// (address to open, thumbnail) of an embedded player, or null when it is not a known video site.
(String, String)? video(String url, [String base = '']) {
  final u = Uri.tryParse(join(base.isEmpty ? 'https://x/' : base, url));
  if (u == null) return null;
  final host = u.host.replaceFirst(RegExp(r'^www\.'), '').replaceFirst(RegExp(r'^m\.'), '');
  Map<String, String> q;
  try {
    q = u.queryParameters;
  } catch (_) {
    q = const {};
  }
  String get(String k) => q[k] ?? '';
  if (const {'youtube.com', 'youtube-nocookie.com', 'youtu.be'}.contains(host)) {
    final m = RegExp(r'^/(?:embed/|shorts/|live/|v/)?([\w-]{11})$').firstMatch(u.path);
    final vid = get('v').isNotEmpty ? get('v') : (m != null && m[1] != 'videoseries' ? m[1]! : '');
    if (RegExp(r'^[\w-]{11}$').hasMatch(vid)) {
      final start = RegExp(r'^\d+').firstMatch(get('start').isNotEmpty ? get('start') : get('t'));
      return ('https://www.youtube.com/watch?v=$vid${start == null ? '' : '&t=${start[0]}s'}', 'https://i.ytimg.com/vi/$vid/hqdefault.jpg');
    }
    return get('list').isEmpty ? null : ('https://www.youtube.com/playlist?list=${get('list')}', '');
  }
  if (host == 'facebook.com' && u.path.contains('/plugins/video') && get('href').startsWith('https://')) return (get('href'), '');
  final m = RegExp(r'/video/(\w+)').firstMatch(u.path);
  if (host == 'player.vimeo.com' && m != null) return ('https://vimeo.com/${m[1]}', '');
  if (host.endsWith('dailymotion.com') && (m != null || get('video').isNotEmpty)) {
    final vid = m?[1] ?? get('video');
    return ('https://www.dailymotion.com/video/$vid', 'https://www.dailymotion.com/thumbnail/video/$vid');
  }
  final t = RegExp(r'/(?:embed/(?:v2/)?|player/v1/)(\d+)').firstMatch(u.path);
  if (host == 'tiktok.com' && t != null) return ('https://www.tiktok.com/@/video/${t[1]}', '');
  if (RegExp(r'(^|\.)(rumble|streamable)\.com$').hasMatch(host) && u.path.length > 1) return (u.toString(), '');
  return null;
}

final _post = RegExp(
  r'^https?://(?:www\.|mobile\.)?(?:(?:x|twitter)\.com/(\w+/status/\d+)|(instagram\.com/(?:p|reel|tv)/[\w-]+)|(tiktok\.com/@[\w.-]+/video/\d+))',
);

/// The address of a post on X, Instagram or TikTok without tracking, '' for anything else.
String post(String url) {
  final m = _post.firstMatch(url);
  return m == null ? '' : (m[1] != null ? 'https://x.com/${m[1]}' : 'https://www.${m[2] ?? m[3]}');
}

/// Embedded posts and script players, which leave no iframe or `<video>` in the page.
void _markPlayers(Element tree, String base) {
  final ids = <String, String>{};
  for (final s in _walk(tree).where((e) => e.localName == 'script')) {
    for (final m in RegExp(r'''\$bp\(\s*["']([\w-]+)["']\s*,\s*(\{[^{}]*\})''').allMatches(s.text)) {
      String? num(String k) => RegExp('"$k"\\s*:\\s*"?(\\d+)').firstMatch(m[2]!)?[1];
      final v = num('video'), p = num('id');
      if (v != null && p != null) ids[m[1]!] = '$targetPlayer$p/$v.json';
    }
  }
  for (final el in _walk(tree)) {
    final tag = el.localName;
    if (!const {'div', 'blockquote', 'script', 'mov-player', 'img'}.contains(tag) || el.parent == null) continue;
    final cls = _at(el, 'class'), src = _at(el, 'src');
    Element? now;
    final jw = tag == 'script' ? RegExp(r'cdn\.jwplayer\.com/players/(\w{8})-(\w{8})\.js').firstMatch(src) : null;
    if (tag == 'div' && ids.containsKey(_at(el, 'id'))) {
      now = _media('video', ids[_at(el, 'id')]!);
    } else if (tag == 'blockquote' && RegExp('twitter-tweet|instagram-media|tiktok-embed').hasMatch(cls)) {
      final url = [
        _at(el, 'data-instgrm-permalink'),
        _at(el, 'cite'),
        ...el.querySelectorAll('a').reversed.map((a) => _at(a, 'href')),
      ].map(post).firstWhere((u) => u.isNotEmpty, orElse: () => '');
      if (url.isNotEmpty) {
        var said = cls.contains('twitter') ? el.querySelectorAll('p').map(_text).join(' ') : '';
        said = said.replaceAll(RegExp(r'\s*(https://t\.co/|pic\.(x|twitter)\.com/)\w+'), '');
        now = _media('video', url, '', (said.length > 300 ? said.substring(0, 300) : said).trim());
      }
    } else if (cls.contains('pulsembed')) {
      // Blic
      for (final a in el.querySelectorAll('a')) {
        final p = post(_at(a, 'href')), known = video(_at(a, 'href')) ?? (p.isEmpty ? null : (p, ''));
        if (known != null) {
          now = _media('video', known.$1, known.$2);
          break;
        }
      }
    } else if (jw != null) {
      now = _media(
        'video',
        'https://cdn.jwplayer.com/players/${jw[1]}-${jw[2]}.html',
        'https://cdn.jwplayer.com/v2/media/${jw[1]}/poster.jpg',
      );
    } else if (tag == 'mov-player' || src.contains('vms=VMS_') || (tag == 'img' && src.contains('boxType=embed'))) {
      // Mondo, Euronews, Alo: only their page can show it
      if (base.isNotEmpty) now = _media('video', base, '', tag == 'img' ? 'Video ili objava na sajtu' : '');
    }
    if (now != null) el.replaceWith(now);
  }
}

bool _isMedia(Element e) => const {'img', 'iframe', 'video'}.contains(e.localName);

/// Turn pictures and videos into `<media>` elements, before the cleaning drops figures, captions and iframes.
void _markMedia(Element tree, String base) {
  _markPlayers(tree, base);
  for (var fig in _walk(tree)) {
    if (fig.localName != 'figure' && !(fig.localName == 'div' && _at(fig, 'class').contains('wp-caption'))) continue;
    final inside = _walk(fig).where(_isMedia).toList();
    if (inside.isEmpty) continue;
    if (!_has(fig, (e) => e.localName == 'figure')) {
      for (final c in _walk(fig)) {
        final caption =
            c.localName == 'figcaption' || (const {'p', 'div'}.contains(c.localName) && _at(c, 'class').contains('wp-caption-text'));
        if (caption && c.parent != null && !_has(c, (e) => e.localName == 'img' || e.localName == 'iframe')) {
          final t = squeeze(_texts(c).join(' '));
          inside.last.attributes['data-caption'] = t.length > 300 ? t.substring(0, 300) : t;
          c.remove();
        }
      }
    }
    if (fig.localName == 'figure' && fig.parentNode != null) fig = _retag(fig, 'div');
    if (_at(fig, 'class').contains('caption')) fig.attributes.remove('class');
  }
  for (final el in _walk(tree).where(_isMedia)) {
    if (el.parent == null) continue;
    var kind = 'video', cap = _at(el, 'data-caption');
    (String, String)? found;
    if (el.localName == 'img') {
      final url = _picUrl(el, base);
      if (url.isEmpty) continue;
      kind = 'img';
      found = (url, '');
      if (cap.startsWith('Potpis ispod videa')) {
        kind = 'video'; // BBC: the still of a video only its own page plays
        found = (base, url);
      }
      cap = cap.replaceFirst(RegExp('^Potpis ispod (fotografije|videa), ?'), '');
    } else if (el.localName == 'iframe') {
      for (final k in ['src', 'data-src', 'data-lazy-src', 'data-litespeed-src', 'data-cookieblock-src']) {
        if (_at(el, k).isNotEmpty) found ??= video(_at(el, k), base);
      }
    } else {
      final src = [
        _at(el, 'src'),
        _at(el, 'data-src'),
        ...el.querySelectorAll('source').map((s) => _at(s, 'src')),
      ].firstWhere((s) => s.isNotEmpty, orElse: () => '');
      // a scripted player: open the article itself
      final url = src.isNotEmpty && !RegExp(r'^blob:|\.(m3u8|mpd)').hasMatch(src) ? join(base, src) : base;
      final shot = _at(el, 'data-posterurl').isNotEmpty ? _at(el, 'data-posterurl') : _at(el, 'poster');
      final poster = shot.isNotEmpty && !shot.startsWith('data:') ? join(base, shot) : '';
      if (url.startsWith('http') && !_up(el).any((p) => p.localName == 'a')) {
        // a clip inside a link is an ad
        found = (video(url)?.$1 ?? url, poster.startsWith('http') ? poster : '');
      }
    }
    if (found != null) el.replaceWith(_media(kind, found.$1, found.$2, cap));
  }
}

Iterable<String> _texts(Node n) sync* {
  for (final c in n.nodes) {
    if (c is Text) {
      yield c.data;
    } else {
      yield* _texts(c);
    }
  }
}

final _bareLink = RegExp(r'^https?://\S+$');

/// Readable blocks under an element, without link lists and 'read also' boxes, nor the lead picture again.
List<Block> _blocks(Element root, [String lead = '']) {
  final out = <Block>[], seen = {if (lead.isNotEmpty) picKey(lead)};
  void go(Element el, bool inside) {
    final kind = _kinds[el.localName];
    if (el.localName == 'media') {
      final b = _toBlock(el);
      if (seen.add(b.kind == 'img' ? picKey(b.url) : b.url)) out.add(b);
    } else if (kind != null && !inside) {
      final t = _text(el), v = _bareLink.hasMatch(t) ? video(t) : null;
      if (v != null) {
        // a bare link the site turns into a player
        if (seen.add(v.$1)) out.add(Block.media('video', v.$1, '', v.$2));
      } else {
        final links = _walk(el).where((e) => e.localName == 'a').fold(0, (n, a) => n + _text(a).length);
        if (t.isNotEmpty && !_skip.hasMatch(fold(t)) && links <= 0.7 * t.length && (kind != 'li' || t.length >= 15) && seen.add(t)) {
          out.add(Block(kind, t));
        }
      }
    }
    final now = inside || (el != root && (el.localName == 'li' || el.localName == 'blockquote'));
    for (final c in el.children) {
      go(c, now);
    }
  }

  go(root, false);
  while (out.isNotEmpty && out.last.kind == 'h') {
    out.removeLast();
  }
  return out;
}

const _drop = {'script', 'style', 'nav', 'footer', 'aside', 'form', 'figure', 'noscript', 'iframe', 'button', 'header'};

void _clean(Element tree) {
  // Broken markup can nest the whole story inside a menu (Nova), so nothing holding an <article> is dropped.
  bool holdsStory(Element el) =>
      const {'html', 'body', 'article', 'main'}.contains(el.localName) || _has(el, (e) => e.localName == 'article');
  int paragraphs(Element el) => _walk(el).where((e) => e.localName == 'p').fold(0, (n, p) => n + _text(p).length);

  for (final el in _walk(tree)) {
    if (!_drop.contains(el.localName) || el.parent == null || holdsStory(el)) continue;
    if (el.localName != 'header' || !_has(el, (e) => e.localName == 'p')) el.remove();
  }
  for (final el in _walk(tree)) {
    if (!const {'div', 'section', 'ul', 'p', 'span'}.contains(el.localName) || el.parent == null) continue;
    final name = '${_at(el, 'class')} ${el.id}';
    if (_junk.hasMatch(name) &&
        !holdsStory(el) &&
        (_junkVideo.hasMatch(name) || !_has(el, (e) => e.localName == 'media' && _at(e, 'kind') == 'video')) &&
        paragraphs(el) < 1200) {
      el.remove();
    }
  }
  for (final el in _walk(tree)) {
    // sites that write paragraphs as plain <div>s (021)
    if (el.localName == 'div' && el.parent != null && !_has(el, (e) => _block.contains(e.localName)) && _text(el).length > 40)
      _retag(el, 'p');
  }
}

/// Blocks of a piece of HTML: a feed's text, or a saved article.
List<Block> fromHtml(String body, [String base = '', String lead = '']) {
  final tree = Element.tag('div');
  html.parseFragment(body).reparentChildren(tree);
  _markMedia(tree, base);
  return _blocks(tree, lead);
}

/// Embeds kept only in a page's script data (Kurir, Mozzart). Their place in the text is not known.
List<Block> _hiddenEmbeds(String page) {
  final raw = unescape(page.replaceAll(r'\u002F', '/').replaceAll(r'\/', '/').replaceAll(r'\u003C', '<').replaceAll(r'\"', '"'));
  final urls = <String>{
    for (final m in RegExp('data-instgrm-permalink="([^"]+)').allMatches(raw)) post(m[1]!),
    for (final m in RegExp(r'<blockquote class="twitter-tweet.{0,3000}?href="([^"]+/status/\d+)', dotAll: true).allMatches(raw))
      post(m[1]!),
    for (final m in RegExp('<iframe[^>]+?src="([^"]+)').allMatches(raw)) video(m[1]!)?.$1 ?? '',
  }..remove('');
  return [for (final u in urls.take(4)) Block.media('video', u, '', video(u)?.$2 ?? '')];
}

/// The article on an outlet's page.
List<Block> fromPage(String data, [String base = '', String lead = '']) {
  final got = _fromPage(data, base, lead);
  return got.isEmpty || got.any((b) => b.kind == 'video') ? got : [...got, ..._hiddenEmbeds(data)];
}

final _ldBody = RegExp(r'"articleBody"\s*:\s*("(?:[^"\\]|\\.)*")', dotAll: true);
final _control = RegExp('[\u0000-\u001f]');

List<Block> _fromPage(String data, String base, String lead) {
  final tree = html.parse(data).documentElement!;
  var ld = '';
  for (final s in _walk(tree).where((e) => e.localName == 'script' && _at(e, 'type') == 'application/ld+json')) {
    final m = _ldBody.firstMatch(s.text);
    if (m == null) continue;
    try {
      final t =
          jsonDecode(m[1]!.replaceAllMapped(_control, (c) => '\\u${c[0]!.codeUnitAt(0).toRadixString(16).padLeft(4, '0')}')) as String;
      if (t.length > ld.length) ld = t;
    } on FormatException {
      // broken data: the page's own text is still there
    }
  }
  _markMedia(tree, base);
  _clean(tree);
  final score = <Element, double>{};
  for (final p in _walk(tree).where((e) => e.localName == 'p')) {
    final n = _text(p).length - 2 * _walk(p).where((e) => e.localName == 'a').fold(0, (n, a) => n + _text(a).length);
    if (n <= 40) continue;
    var i = 0;
    for (final up in _up(p).take(3)) {
      score[up] = (score[up] ?? 0) + n * const [1, 0.6, 0.35][i++];
    }
  }
  Element? root;
  score.forEach((el, s) => root = root == null || s > score[root]! ? el : root);
  final got = root == null ? <Block>[] : _blocks(root!, lead);
  if (root != null) {
    // a video above the text (N1, Nova) lies outside the text's own element
    final have = {
      for (final b in got)
        if (b.kind == 'video') b.url,
      base,
    };
    for (final el in _walk(tree)) {
      if (el == root) break;
      if (el.localName == 'media' && _at(el, 'kind') == 'video' && post(_at(el, 'url')).isEmpty && !have.contains(_at(el, 'url'))) {
        got.insert(0, _toBlock(el));
        break;
      }
    }
  }
  final goal = RegExp(r"Clappr\.Player\(.{0,300}?poster: *.?'(https://[^'\\]+)", dotAll: true).firstMatch(data);
  if (goal != null && base.isNotEmpty) got.add(Block.media('video', base, '', goal[1]!)); // Mozzart: goals, played only by its page
  if (ld.length > 1.5 * textSize(got)) {
    final media = got.where((b) => b.isMedia);
    if (ld.contains('<p')) {
      final text = fromHtml(ld, base, lead);
      return [...text, ...media.where((b) => !text.contains(b))];
    }
    return [
      for (final t in ld.replaceAll(RegExp('<[^>]+>'), ' ').split(RegExp(r'\n+')))
        if (t.trim().isNotEmpty) Block('p', t.trim()),
      ...media,
    ];
  }
  return got;
}

/// The picture a page gives for sharing.
String ogImage(String page) {
  for (final m in RegExp('<meta[^>]+>').allMatches(page)) {
    if (!RegExp(r'''(property|name)=["'](og:image|twitter:image)["']''').hasMatch(m[0]!)) continue;
    final c = RegExp(r'''content=["']([^"']+)''').firstMatch(m[0]!);
    if (c != null && c[1]!.startsWith('http')) return c[1]!.replaceAll('&amp;', '&');
  }
  return '';
}

/// Blocks as HTML that fromHtml() reads back the same (and the Windows app too).
String toHtml(List<Block> got) {
  const esc = HtmlEscape(HtmlEscapeMode(escapeLtGt: true, escapeQuot: true, escapeApos: true));
  const tag = {'p': 'p', 'h': 'h2', 'li': 'li', 'quote': 'blockquote'};
  final out = StringBuffer();
  for (final b in got) {
    if (b.isMedia) {
      final u = esc.convert(b.url);
      out.write(b.kind == 'img' ? '<figure><img src="$u">' : '<figure><video src="$u" poster="${esc.convert(b.poster)}"></video>');
      out.write('<figcaption>${esc.convert(b.caption)}</figcaption></figure>');
    } else {
      out.write('<${tag[b.kind]}>${esc.convert(b.text)}</${tag[b.kind]}>');
    }
  }
  return out.toString();
}

/// Addresses of the pictures in a saved article's stored text.
Iterable<String> picturesIn(String content) => RegExp('(?:src|poster)="([^"]+)"').allMatches(content).map((m) => unescape(m[1]!));

/// A Target Video player's file, title and thumbnail; '' for the file when there is none to play.
(String, String, String) targetFile(String json) {
  var v = (jsonDecode(json) as Map)['Video'];
  if (v is List) v = v.first;
  final src = v['source'] as Map? ?? const {};
  final url = [
    for (final k in ['hd', 'sd', 'ld']) '${src[k] ?? ''}',
  ].firstWhere((u) => u.startsWith('https://') && u.contains('.mp4'), orElse: () => '');
  return (url, '${v['name'] ?? ''}', '${v['image'] ?? ''}');
}
