/// One article. Swiping back, the phone's back button or the arrow closes it.
library;

import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';

import '../model.dart';
import '../state.dart';
import '../tables.dart';
import '../text.dart';
import 'widgets.dart';

const _mostPics = 25; // pictures shown inside one article
const _hosts = {
  'youtube.com': 'YouTube',
  'facebook.com': 'Facebook',
  'vimeo.com': 'Vimeo',
  'dailymotion.com': 'Dailymotion',
  'tiktok.com': 'TikTok',
  'x.com': 'X',
  'instagram.com': 'Instagram',
  'rumble.com': 'Rumble',
  'streamable.com': 'Streamable',
};

class ReaderPage extends StatefulWidget {
  const ReaderPage({super.key, required this.order, required this.first});
  final List<Article> order; // the list it was opened from: < and > step through it
  final Article first;

  @override
  State<ReaderPage> createState() => _ReaderPageState();
}

class _ReaderPageState extends State<ReaderPage> {
  late Article _a = widget.first;
  late int _at = widget.order.indexWhere((x) => x.id == widget.first.id);
  List<Block>? _blocks; // null while loading
  bool _full = true;
  final _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final a = _a, app = App.read(context);
    app.markRead(a);
    var (blocks, full) = await app.readArticle(a);
    if (!mounted || _a != a) return; // moved on to another article meanwhile
    if (app.store.get<bool>('latin')) {
      blocks = [for (final b in blocks) b.isMedia ? Block.media(b.kind, b.url, latin(b.caption), b.poster) : Block(b.kind, latin(b.text))];
    }
    setState(() {
      _blocks = blocks;
      _full = full;
    });
  }

  void _open(Article a) {
    setState(() {
      _a = a;
      _blocks = null;
      _full = true;
    });
    if (_scroll.hasClients) _scroll.jumpTo(0);
    unawaited(_load());
  }

  void _step(int by) {
    _at += by;
    _open(widget.order[_at]);
  }

  void _resize(int by) {
    final app = App.read(context);
    unawaited(app.store.set('text_size', (app.store.get<int>('text_size') + by).clamp(13, 26)));
    app.touch();
  }

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), a = _a, src = app.source(a.source), n = app.store.get<int>('text_size').toDouble();
    Widget button(IconData icon, String tip, VoidCallback? tap) =>
        IconButton(icon: Icon(icon), tooltip: tip, onPressed: tap, constraints: const BoxConstraints.tightFor(width: 44, height: 44));
    final others = app.group(a).where((x) => x.id != a.id).take(14).toList();
    final body = _body(context, app, src, n);
    return Scaffold(
      appBar: AppBar(
        toolbarHeight: 52,
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        scrolledUnderElevation: 0,
        leading: button(Icons.arrow_back, 'Nazad', () => Navigator.pop(context)),
        actionsPadding: const EdgeInsets.only(right: 6),
        actions: [
          button(Icons.chevron_left, 'Prethodni članak', _at > 0 ? () => _step(-1) : null),
          button(Icons.chevron_right, 'Sledeći članak', _at >= 0 && _at + 1 < widget.order.length ? () => _step(1) : null),
          button(Icons.text_decrease, 'Manja slova', () => _resize(-1)),
          button(Icons.text_increase, 'Veća slova', () => _resize(1)),
          SaveButton(a),
          button(Icons.open_in_new, 'Otvori sajt', () => openLink(a.link)),
        ],
      ),
      body: SelectionArea(
        child: SingleChildScrollView(
          controller: _scroll,
          padding: EdgeInsets.fromLTRB(16, 8, 16, 40 + MediaQuery.paddingOf(context).bottom),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 740),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: n + 3,
                children: [
                  Wrap(
                    spacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Dot(src, size: 10),
                      Text(src.name, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold)),
                      Muted(fullDate(a.ts)),
                      if (a.section.isNotEmpty) Muted('· ${topics[a.section]}'),
                    ],
                  ),
                  Text(
                    a.title,
                    style: TextStyle(fontSize: n * 1.5, height: 1.22, fontWeight: FontWeight.bold),
                  ),
                  if (a.image.isNotEmpty) _wide(Pic(a.image, src)),
                  ...body,
                  if (_blocks != null)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: FilledButton.tonalIcon(
                        onPressed: () => openLink(a.link),
                        icon: const Icon(Icons.open_in_new),
                        label: const Text('Otvori sajt'),
                      ),
                    ),
                  if (others.isNotEmpty) ...[
                    const Divider(),
                    const Text('Kako pišu drugi', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                    for (final x in others) _other(context, app, x),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _wide(Widget child) => LayoutBuilder(
    builder: (_, box) => ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(height: (box.maxWidth * .56).clamp(180, 340), child: child),
    ),
  );

  Widget _other(BuildContext context, AppState app, Article x) {
    final s = app.source(x.source);
    return Material(
      color: context.colors.surfaceContainerLow,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => _open(x),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 4,
            children: [
              Row(
                spacing: 7,
                children: [
                  Dot(s),
                  Text(s.name, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                  Muted(clock(x.ts)),
                ],
              ),
              Text(
                x.title,
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 15, color: x.read ? context.colors.onSurfaceVariant : null),
              ),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _body(BuildContext context, AppState app, Source src, double n) {
    final c = context.colors, tall = TextStyle(fontSize: n, height: 1.7);
    Widget intro(String t) => Text(
      t,
      style: TextStyle(fontSize: n + 2, height: 1.55, fontWeight: FontWeight.w600),
    );
    final blocks = _blocks;
    if (blocks == null) {
      return [
        if (_a.summary.isNotEmpty) intro(_a.summary),
        const Row(
          spacing: 10,
          children: [
            SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            Muted('Učitavam ceo članak'),
          ],
        ),
      ];
    }
    var pics = 0;
    final out = <Widget>[];
    for (final (i, b) in blocks.indexed) {
      switch (b.kind) {
        case 'h':
          out.add(
            Text(
              b.text,
              style: TextStyle(fontSize: n + 4, height: 1.3, fontWeight: FontWeight.bold),
            ),
          );
        case 'li':
          out.add(
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              spacing: 10,
              children: [
                Text('•', style: tall.copyWith(color: c.primary)),
                Expanded(child: Text(b.text, style: tall)),
              ],
            ),
          );
        case 'quote':
          out.add(
            Container(
              padding: const EdgeInsets.only(left: 18),
              decoration: BoxDecoration(
                border: Border(left: BorderSide(width: 3, color: c.primary)),
              ),
              child: Text(b.text, style: tall.copyWith(fontStyle: FontStyle.italic)),
            ),
          );
        case 'img':
          if (++pics <= _mostPics) {
            out.add(
              Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 8,
                children: [
                  ClipRRect(borderRadius: BorderRadius.circular(12), child: Pic(b.url, src, whole: true)),
                  if (b.caption.isNotEmpty) Muted(b.caption, size: 13),
                ],
              ),
            );
          }
        case 'video':
          out.add(_video(context, b, src));
        default:
          out.add(i == 0 && b.text.length <= 350 ? intro(b.text) : Text(b.text, style: tall));
      }
    }
    if (!_full)
      out.add(_note(context, '${src.name}: ostatak članka nije dostupan u aplikaciji. Ceo tekst je na sajtu (dugme Otvori sajt).'));
    if (pics > _mostPics) {
      out.add(_note(context, 'Na sajtu ima još ${plural(pics - _mostPics, 'slika', 'slike', 'slika')} (dugme Otvori sajt).'));
    }
    return out;
  }

  Widget _note(BuildContext context, String text) => Container(
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(color: context.colors.surfaceContainerLow, borderRadius: BorderRadius.circular(12)),
    child: Row(
      spacing: 10,
      children: [
        Icon(Icons.info_outline, size: 18, color: context.colors.onSurfaceVariant),
        Expanded(child: Text(text, style: const TextStyle(fontSize: 13))),
      ],
    ),
  );

  /// A card that plays the video in the browser or the site's own app.
  Widget _video(BuildContext context, Block b, Source src) {
    final host = (Uri.tryParse(b.url)?.host ?? '').replaceFirst(RegExp(r'^www\.'), ''), c = context.colors;
    final where = _hosts[host] ?? (b.url == _a.link || b.url.contains('.mp4') || host.startsWith('cdn') ? src.name : host);
    final said = host == 'x.com' || b.url.contains('instagram.com/p/'); // a post, which may or may not hold a video
    return Material(
      color: c.surfaceContainerLow,
      borderRadius: BorderRadius.circular(12),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => openLink(b.url),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (b.poster.isNotEmpty)
              LayoutBuilder(
                builder: (_, box) => SizedBox(
                  height: max(180, min(340, box.maxWidth * .56)),
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      Pic(b.poster, src),
                      Center(
                        child: Container(
                          width: 68,
                          height: 68,
                          decoration: const BoxDecoration(color: Color(0xa6000000), shape: BoxShape.circle),
                          child: const Icon(Icons.play_arrow_rounded, size: 44, color: Colors.white),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            Padding(
              padding: const EdgeInsets.all(14),
              child: Row(
                spacing: 10,
                children: [
                  Icon(said ? Icons.chat_bubble_outline : Icons.play_circle_outline, size: 20, color: c.primary),
                  Expanded(
                    child: Text(
                      b.caption.isNotEmpty ? b.caption : (said ? 'Pogledaj objavu' : 'Pogledaj video'),
                      maxLines: 6,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                  ),
                  Muted(where),
                  Icon(Icons.open_in_new, size: 16, color: c.onSurfaceVariant),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
