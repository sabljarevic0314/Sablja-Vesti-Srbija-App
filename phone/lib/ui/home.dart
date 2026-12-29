/// The shell: tabs at the bottom, each kept as you left it.
library;

import 'package:flutter/material.dart';

import '../state.dart';
import '../text.dart';
import '../updates.dart';
import 'lists.dart';
import 'settings_page.dart';
import 'sources_page.dart';
import 'widgets.dart';

const _tabs = [
  ('Glavno', 'Glavne vesti', Icons.local_fire_department_outlined, Icons.local_fire_department),
  ('Najnovije', 'Najnovije', Icons.newspaper_outlined, Icons.newspaper),
  ('Istraživanja', 'Istraživanja', Icons.travel_explore_outlined, Icons.travel_explore),
  ('Sačuvano', 'Sačuvano', Icons.bookmark_border, Icons.bookmark),
  ('Pretraga', 'Pretraga', Icons.search, Icons.search),
];

class Home extends StatefulWidget {
  const Home({super.key});

  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> with WidgetsBindingObserver {
  int _at = 0;
  final _seen = {0}; // tabs opened so far: the others are not built yet
  final _scrolls = List.generate(_tabs.length, (_) => ScrollController());
  final _search = FocusNode();
  late final AppState _app = App.read(context);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _app.reload().whenComplete(_app.start);
    if (due(_app.store)) _checkUpdate();
  }

  Future<void> _checkUpdate() async {
    try {
      final r = await findUpdate(_app.store);
      if (r != null && mounted) offerUpdate(context, r);
    } catch (_) {} // offline: the next start tries again
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _app.stop();
    for (final s in _scrolls) {
      s.dispose();
    }
    _search.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      if (_app.loaded) _app.start();
    } else if (state == AppLifecycleState.paused) {
      _app.stop(); // no work while the app is in the background
    }
  }

  void _show(int i) {
    if (i == _at) {
      // tapped again: back to the top
      final s = _scrolls[i];
      if (s.hasClients) s.animateTo(0, duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
    } else {
      setState(() {
        _at = i;
        _seen.add(i);
      });
      if (i < 3) _app.takeWaiting();
    }
    if (i == 4) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _search.requestFocus());
    } else {
      _search.unfocus();
    }
  }

  void _chooseOutlet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) {
        final on = _app.store.enabled;
        Widget item(String? id, Widget mark, String name) => ListTile(
          dense: true,
          leading: SizedBox(width: 18, child: Center(child: mark)),
          title: Text(name, style: const TextStyle(fontSize: 14)),
          selected: _app.outlet == id,
          selectedTileColor: context.colors.secondaryContainer,
          selectedColor: context.colors.onSurface,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          onTap: () {
            Navigator.pop(context);
            if (id != null && _at != 1) _show(1);
            _app.pickOutlet(id);
          },
        );
        return ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .7),
          child: ListView(
            shrinkWrap: true,
            padding: EdgeInsets.fromLTRB(12, 0, 12, 16 + MediaQuery.paddingOf(context).bottom),
            children: [
              item(null, Icon(Icons.layers_outlined, size: 18, color: context.colors.primary), 'Svi mediji'),
              for (final s in on) item(s.id, Dot(s, size: 10), s.name),
            ],
          ),
        );
      },
    );
  }

  String _status(AppState app) {
    if (app.busy) return 'Preuzimam vesti';
    final out = [
      if (app.updated > 0) 'Osveženo ${age(app.updated.toInt())}',
      if (app.errors.isNotEmpty) plural(app.errors.length, 'medij ne odgovara', 'medija ne odgovaraju', 'medija ne odgovara'),
    ];
    return out.join(' · ');
  }

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), one = _at == 1 ? app.outlet : null;
    Widget button(IconData icon, String tip, VoidCallback tap, {Color? color}) => IconButton(
      icon: Icon(icon, color: color),
      tooltip: tip,
      onPressed: tap,
      constraints: const BoxConstraints.tightFor(width: 44, height: 44),
    );
    final pages = [
      TopTab(_scrolls[0]),
      LatestTab(_scrolls[1]),
      DeepTab(_scrolls[2]),
      SavedTab(_scrolls[3]),
      SearchTab(_scrolls[4], _search),
    ];
    return PopScope(
      canPop: _at == 0,
      onPopInvokedWithResult: (popped, _) {
        if (!popped) _show(0); // from another tab, back leads to the first one
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 6, 6, 6),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            one == null ? _tabs[_at].$2 : app.source(one).name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 21, fontWeight: FontWeight.bold),
                          ),
                          Muted(_status(app), size: 11, lines: 1),
                        ],
                      ),
                    ),
                    app.busy
                        ? const SizedBox.square(
                            dimension: 44,
                            child: Center(child: SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))),
                          )
                        : button(Icons.refresh, 'Osveži', app.refresh),
                    if (_at < 2)
                      button(
                        one == null ? Icons.filter_list : Icons.filter_alt,
                        'Izaberi medij',
                        _chooseOutlet,
                        color: one == null ? null : context.colors.primary,
                      ),
                    button(Icons.rss_feed, 'Mediji', () => openSources(context)),
                    button(
                      Icons.settings_outlined,
                      'Podešavanja',
                      () => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => const SettingsPage())),
                    ),
                  ],
                ),
              ),
              if (app.waitingCount > 0 && _at < 3)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: FilledButton.icon(
                    onPressed: app.takeWaiting,
                    icon: const Icon(Icons.arrow_upward),
                    label: Text(plural(app.waitingCount, 'nov članak', 'nova članka', 'novih članaka')),
                  ),
                ),
              Expanded(
                child: IndexedStack(
                  index: _at,
                  sizing: StackFit.expand,
                  children: [for (final (i, p) in pages.indexed) _seen.contains(i) ? p : const SizedBox.shrink()],
                ),
              ),
            ],
          ),
        ),
        // its own height grows by the room Android's buttons need
        bottomNavigationBar: NavigationBar(
          selectedIndex: _at,
          onDestinationSelected: _show,
          destinations: [
            for (final (label, _, icon, on) in _tabs) NavigationDestination(icon: Icon(icon), selectedIcon: Icon(on), label: label),
          ],
        ),
      ),
    );
  }
}
