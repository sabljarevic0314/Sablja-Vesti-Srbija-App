/// Theme and small widgets. Same look as the Windows app: near-black cards, one accent.
library;

import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../updates.dart';
import '../model.dart';
import '../state.dart';
import '../tables.dart';
import '../text.dart';

ThemeData theme(bool dark) {
  Color c(int black, int white) => Color(0xff000000 | (dark ? black : white));
  final bg = c(0x0f1012, 0xeef0f3), card = c(0x1d1f24, 0xffffff), high = c(0x26292f, 0xe3e6eb), text = c(0xe7e9ed, 0x1f2126);
  final scheme = ColorScheme.fromSeed(seedColor: const Color(0xffff7468), brightness: dark ? Brightness.dark : Brightness.light).copyWith(
    primary: c(0xff7468, 0xb3261e),
    onPrimary: c(0x2b0705, 0xffffff),
    secondaryContainer: c(0x4a2622, 0xf6d5d1),
    onSecondaryContainer: text,
    surface: c(0x16171b, 0xf7f8fa),
    onSurface: text,
    onSurfaceVariant: c(0x9298a3, 0x5f6570),
    surfaceContainerLowest: bg,
    surfaceContainerLow: card,
    surfaceContainer: card,
    surfaceContainerHigh: high,
    surfaceContainerHighest: high,
    outlineVariant: c(0x2a2d33, 0xd4d8de),
  );
  return ThemeData(
    colorScheme: scheme,
    scaffoldBackgroundColor: bg,
    navigationBarTheme: NavigationBarThemeData(
      labelTextStyle: WidgetStateProperty.resolveWith(
        (s) => TextStyle(
          fontSize: 11.5,
          fontWeight: FontWeight.w600,
          color: s.contains(WidgetState.selected) ? scheme.onSurface : scheme.onSurfaceVariant,
        ),
      ),
    ),
    appBarTheme: AppBarTheme(
      titleTextStyle: TextStyle(fontFamily: 'Roboto', fontSize: 21, fontWeight: FontWeight.bold, color: text),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: high,
      contentTextStyle: TextStyle(fontFamily: 'Roboto', fontSize: 14, color: text),
    ),
  );
}

extension Look on BuildContext {
  ColorScheme get colors => Theme.of(this).colorScheme;
}

/// The app's state, for every screen below it.
class App extends InheritedNotifier<AppState> {
  const App({super.key, required AppState state, required super.child}) : super(notifier: state);

  /// Rebuilds the caller whenever the state changes.
  static AppState of(BuildContext c) => c.dependOnInheritedWidgetOfExactType<App>()!.notifier!;
  static AppState read(BuildContext c) => c.getInheritedWidgetOfExactType<App>()!.notifier!;
}

class Muted extends StatelessWidget {
  const Muted(this.text, {super.key, this.size = 12, this.lines, this.align});
  final String text;
  final double size;
  final int? lines;
  final TextAlign? align;

  @override
  Widget build(BuildContext context) => Text(
    text,
    maxLines: lines,
    overflow: lines == null ? null : TextOverflow.ellipsis,
    textAlign: align,
    style: TextStyle(fontSize: size, color: context.colors.onSurfaceVariant),
  );
}

class Dot extends StatelessWidget {
  const Dot(this.source, {super.key, this.size = 8});
  final Source source;
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(color: Color(source.color), shape: BoxShape.circle),
  );
}

/// How many outlets carry the story.
class CountPill extends StatelessWidget {
  const CountPill(this.n, {super.key});
  final int n;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(color: context.colors.surfaceContainerHigh, borderRadius: BorderRadius.circular(10)),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      spacing: 4,
      children: [
        Icon(Icons.layers_outlined, size: 13, color: context.colors.primary),
        Text(
          plural(n, 'medij', 'medija', 'medija'),
          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: context.colors.primary),
        ),
      ],
    ),
  );
}

class Panel extends StatelessWidget {
  const Panel({super.key, required this.children, this.title, this.icon});
  final String? title;
  final IconData? icon;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.only(bottom: 12),
    elevation: 0,
    color: context.colors.surfaceContainerLow,
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        spacing: 8,
        children: [
          if (title != null)
            Row(
              spacing: 10,
              children: [
                if (icon != null) Icon(icon, color: context.colors.primary),
                Expanded(
                  child: Text(title!, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                ),
              ],
            ),
          ...children,
        ],
      ),
    ),
  );
}

/// An outlet's first letter on its colour.
class Badge2 extends StatelessWidget {
  const Badge2(this.source, {super.key});
  final Source source;

  @override
  Widget build(BuildContext context) => Container(
    width: 34,
    height: 34,
    alignment: Alignment.center,
    decoration: BoxDecoration(color: Color(source.color), borderRadius: BorderRadius.circular(10)),
    child: Text(
      source.name[0],
      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Colors.white),
    ),
  );
}

/// What a list shows when it has nothing to list.
class Empty extends StatelessWidget {
  const Empty(this.icon, this.title, this.text, {super.key, this.extra});
  final IconData icon;
  final String title, text;
  final Widget? extra;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(40, 80, 40, 40),
    child: Column(
      spacing: 8,
      children: [
        Icon(icon, size: 44, color: context.colors.onSurfaceVariant),
        Text(
          title,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
        ),
        Muted(text, size: 13, align: TextAlign.center),
        if (extra != null) Padding(padding: const EdgeInsets.only(top: 8), child: extra),
      ],
    ),
  );
}

/// A picture. Until (or unless) there is one, a box shows the outlet's name on its colour; [whole] ones, inside an
/// article, keep their shape and take no room when they can't be loaded.
class Pic extends StatefulWidget {
  const Pic(this.url, this.source, {super.key, this.whole = false});
  final String url;
  final Source source;
  final bool whole;

  @override
  State<Pic> createState() => _PicState();
}

class _PicState extends State<Pic> {
  File? _file;
  String? _asked; // address we wait for
  bool _gone = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_file == null && _asked == null) _get();
  }

  @override
  void didUpdateWidget(Pic old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) {
      _drop();
      _file = null;
      _gone = false;
      _get();
    }
  }

  @override
  void dispose() {
    _drop();
    super.dispose();
  }

  late AppState _app;

  void _drop() {
    if (_asked case final String url) _app.pics.release(url);
    _asked = null;
  }

  void _get() {
    _app = App.read(context);
    final url = widget.url;
    if (url.isEmpty) return;
    _file = _app.pics.ready(url);
    if (_file != null) return;
    _asked = url;
    unawaited(
      _app.pics.get(url).then((f) {
        if (_asked != url) return;
        _asked = null;
        if (mounted) {
          setState(() {
            _file = f;
            _gone = f == null;
          });
        }
      }),
    );
  }

  Widget _name() => widget.whole
      ? const SizedBox.shrink()
      : Container(
          color: Color(widget.source.color).withValues(alpha: .55),
          alignment: Alignment.center,
          padding: const EdgeInsets.all(6),
          child: Text(
            widget.source.name,
            textAlign: TextAlign.center,
            style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Colors.white),
          ),
        );

  @override
  Widget build(BuildContext context) {
    final f = _file;
    if (f == null) {
      if (!widget.whole || _gone) return _name();
      return Container(
        height: 240,
        alignment: Alignment.center,
        decoration: BoxDecoration(color: context.colors.surfaceContainerLow, borderRadius: BorderRadius.circular(12)),
        child: const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)),
      );
    }
    return LayoutBuilder(
      builder: (context, box) {
        final px = box.maxWidth * MediaQuery.devicePixelRatioOf(context) * (widget.whole ? 1 : 1.25);
        final image = Image(
          image: ResizeImage(FileImage(f), width: px.clamp(80, 1600).ceil()),
          fit: widget.whole ? BoxFit.scaleDown : BoxFit.cover,
          alignment: widget.whole ? Alignment.center : const Alignment(0, -.3),
          width: widget.whole ? null : box.maxWidth,
          height: widget.whole ? null : box.maxHeight,
          gaplessPlayback: true,
          errorBuilder: (_, _, _) => _name(),
        );
        // the outlet's colour until it is decoded
        return widget.whole ? image : ColoredBox(color: Color(widget.source.color).withValues(alpha: .55), child: image);
      },
    );
  }
}

/// Opens an address in the browser or in its own app.
Future<void> openLink(String url) async {
  final u = Uri.tryParse(url);
  if (u != null && (u.scheme == 'https' || u.scheme == 'http')) await launchUrl(u, mode: LaunchMode.externalApplication);
}

void offerUpdate(BuildContext context, Release r) => showDialog<void>(
  context: context,
  builder: (context) => AlertDialog(
    title: Text('Verzija ${r.version} je dostupna'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        spacing: 12,
        children: [
          const Muted('Imate verziju $version.'),
          if (r.notes.isNotEmpty) Text(r.notes),
          const Muted('Pregledač preuzima novu verziju. Otvorite preuzeti fajl da je instalirate preko ove; sačuvani članci ostaju.'),
        ],
      ),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Kasnije')),
      FilledButton(
        onPressed: () {
          Navigator.pop(context);
          openLink(r.apk);
        },
        child: const Text('Preuzmi'),
      ),
    ],
  ),
);

class SaveButton extends StatelessWidget {
  const SaveButton(this.article, {super.key, this.small = false});
  final Article article;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), on = article.saved;
    return IconButton(
      tooltip: 'Sačuvaj za kasnije',
      visualDensity: small ? VisualDensity.compact : null,
      iconSize: small ? 20 : 24,
      color: on ? context.colors.primary : (small ? context.colors.onSurfaceVariant : null),
      icon: Icon(on ? Icons.bookmark : Icons.bookmark_border),
      onPressed: () => app.toggleSaved(article),
    );
  }
}
