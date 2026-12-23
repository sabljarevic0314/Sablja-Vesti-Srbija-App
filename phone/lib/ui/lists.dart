/// The article lists: Glavno, Najnovije, Istraživanja, Sačuvano and Pretraga.
library;

import 'dart:async';

import 'package:flutter/material.dart';

import '../model.dart';
import '../state.dart';
import '../tables.dart';
import '../text.dart';
import 'reader.dart';
import 'sources_page.dart';
import 'widgets.dart';

void openArticle(BuildContext context, List<Article> order, Article a) {
  FocusManager.instance.primaryFocus?.unfocus();
  Navigator.push(
    context,
    MaterialPageRoute<void>(
      builder: (_) => ReaderPage(order: order, first: a),
    ),
  );
}

/// A picture on top, as wide as the screen: the main stories.
class StoryTile extends StatelessWidget {
  const StoryTile(this.a, this.order, {super.key});
  final Article a;
  final List<Article> order;

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), src = app.source(a.source), n = app.outlets(a), c = context.colors;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      elevation: 0,
      clipBehavior: Clip.antiAlias,
      color: c.surfaceContainerLow,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: InkWell(
        onTap: () => openArticle(context, order, a),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(height: 190, child: Pic(a.image, src)),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 10, 6, 4),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                spacing: 4,
                children: [
                  Text(
                    a.title,
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 16, height: 1.3, fontWeight: FontWeight.w600, color: a.read ? c.onSurfaceVariant : null),
                  ),
                  if (a.summary.isNotEmpty) Muted(a.summary, size: 13, lines: 2),
                  Row(
                    spacing: 7,
                    children: [
                      Dot(src),
                      Flexible(child: _Name(src)),
                      Muted(age(a.ts), lines: 1),
                      const Spacer(),
                      if (n > 1) CountPill(n),
                      SaveButton(a, small: true),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Name extends StatelessWidget {
  const _Name(this.source);
  final Source source;

  @override
  Widget build(BuildContext context) => Text(
    source.name,
    maxLines: 1,
    overflow: TextOverflow.ellipsis,
    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
  );
}

/// Headline on the left, small picture on the right: every other list.
class ArticleRow extends StatelessWidget {
  const ArticleRow(this.a, this.order, {super.key});
  final Article a;
  final List<Article> order;

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), src = app.source(a.source), n = app.outlets(a), c = context.colors;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      elevation: 0,
      clipBehavior: Clip.antiAlias,
      color: c.surfaceContainerLow,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      child: InkWell(
        onTap: () => openArticle(context, order, a),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            spacing: 12,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  spacing: 4,
                  children: [
                    Row(
                      spacing: 7,
                      children: [
                        Dot(src),
                        Flexible(child: _Name(src)),
                        Muted(age(a.ts), lines: 1),
                      ],
                    ),
                    Text(
                      a.title,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 16, height: 1.3, fontWeight: FontWeight.w600, color: a.read ? c.onSurfaceVariant : null),
                    ),
                    Row(
                      spacing: 8,
                      children: [
                        if (n > 1) CountPill(n),
                        Expanded(child: Muted(topics[a.section] ?? '', lines: 1)),
                        SaveButton(a, small: true),
                      ],
                    ),
                  ],
                ),
              ),
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: SizedBox(width: 108, height: 88, child: Pic(a.image, src)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Rows with a heading for each day.
class DayList extends StatelessWidget {
  const DayList(this.items, {super.key, required this.controller, this.top, this.empty});
  final List<Article> items;
  final ScrollController controller;
  final Widget? top, empty;

  @override
  Widget build(BuildContext context) {
    final days = [for (final a in items) day(a.ts)];
    final lead = top == null ? 0 : 1;
    return ListView.builder(
      controller: controller,
      physics: const AlwaysScrollableScrollPhysics(),
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      padding: const EdgeInsets.fromLTRB(16, 2, 16, 20),
      itemCount: lead + (items.isEmpty ? 1 : items.length),
      itemBuilder: (context, i) {
        if (i < lead) return top;
        if (items.isEmpty) return empty ?? const SizedBox.shrink();
        i -= lead;
        final row = ArticleRow(items[i], items, key: ValueKey(items[i].id));
        if (i > 0 && days[i] == days[i - 1]) return row;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: EdgeInsets.fromLTRB(4, i == 0 ? 0 : 6, 0, 10),
              child: Text(days[i], style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold)),
            ),
            row,
          ],
        );
      },
    );
  }
}

class TopicChips extends StatelessWidget {
  const TopicChips(this.topic, this.pick, {super.key});
  final String topic;
  final void Function(String) pick;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: 48,
    child: ListView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      children: [
        for (final e in topics.entries)
          Padding(
            padding: const EdgeInsets.only(right: 6),
            child: ChoiceChip(
              label: Text(e.value, style: const TextStyle(fontSize: 13)),
              selected: e.key == topic,
              showCheckmark: false,
              onSelected: (_) => pick(e.key),
            ),
          ),
      ],
    ),
  );
}

Widget _nothing(BuildContext context, AppState app, String topic) {
  if (app.store.enabled.isEmpty) {
    return Empty(
      Icons.rss_feed,
      'Nijedan medij nije uključen',
      'Izaberite medije koje želite da pratite.',
      extra: FilledButton(onPressed: () => openSources(context), child: const Text('Izaberi medije')),
    );
  }
  if (app.news.arts.isEmpty && (app.busy || !app.loaded)) {
    return const Empty(
      Icons.newspaper,
      'Preuzimam vesti',
      'Prvi put to traje nekoliko sekundi.',
      extra: SizedBox.square(dimension: 26, child: CircularProgressIndicator(strokeWidth: 3)),
    );
  }
  if (topic != 'All') return Empty(Icons.inbox_outlined, '${topics[topic]}: trenutno nema vesti', 'Izaberite drugu temu iznad.');
  return Empty(
    Icons.inbox_outlined,
    'Još nema vesti',
    'Proverite internet vezu i izabrane medije u odeljku Mediji, pa pritisnite Osveži.',
    extra: FilledButton.icon(onPressed: app.refresh, icon: const Icon(Icons.refresh), label: const Text('Osveži')),
  );
}

class TopTab extends StatefulWidget {
  const TopTab(this.controller, {super.key});
  final ScrollController controller;

  @override
  State<TopTab> createState() => _TopTabState();
}

class _TopTabState extends State<TopTab> {
  String _topic = 'All';
  (News, String)? _made;
  List<Article> _items = const [];

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), key = (app.news, _topic);
    if (_made != key) {
      _made = key;
      _items = topStories(app.news, _topic, nowSeconds());
    }
    return Column(
      children: [
        TopicChips(_topic, (t) {
          setState(() => _topic = t);
        }),
        Expanded(
          child: RefreshIndicator(
            onRefresh: app.refresh,
            child: LayoutBuilder(
              builder: (context, box) {
                final cols = box.maxWidth < 620 ? 1 : 2; // two on a tablet, or a phone on its side
                return ListView.builder(
                  key: ValueKey((app.shown, _topic)), // another list: from the top
                  controller: widget.controller,
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(16, 2, 16, 20),
                  itemCount: _items.isEmpty ? 1 : (_items.length + cols - 1) ~/ cols,
                  itemBuilder: (context, i) {
                    if (_items.isEmpty) return _nothing(context, app, _topic);
                    if (cols == 1) return StoryTile(_items[i], _items, key: ValueKey(_items[i].id));
                    return Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      spacing: 12,
                      children: [
                        for (var j = i * 2; j < i * 2 + 2; j++)
                          Expanded(child: j < _items.length ? StoryTile(_items[j], _items, key: ValueKey(_items[j].id)) : const SizedBox()),
                      ],
                    );
                  },
                );
              },
            ),
          ),
        ),
      ],
    );
  }
}

class LatestTab extends StatefulWidget {
  const LatestTab(this.controller, {super.key});
  final ScrollController controller;

  @override
  State<LatestTab> createState() => _LatestTabState();
}

class _LatestTabState extends State<LatestTab> {
  String _topic = 'All';
  (List, String, bool)? _made;
  List<Article> _items = const [];

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), group = app.store.get<bool>('group');
    final key = (app.outlet != null ? app.news.mine : app.news.groups, _topic, group);
    if (_made != key) {
      _made = key;
      final all = app.outlet != null
          ? app.news.mine
          : group
          ? [for (final g in app.news.groups) g.first]
          : app.news.arts;
      final some = [
        for (final a in all)
          if (_topic == 'All' || a.section == _topic) a,
      ];
      _items = [for (final i in sortedOrder(some.length, (x, y) => some[y].ts - some[x].ts)) some[i]];
    }
    return Column(
      children: [
        TopicChips(_topic, (t) {
          setState(() => _topic = t);
        }),
        Expanded(
          child: RefreshIndicator(
            onRefresh: app.refresh,
            child: DayList(
              _items,
              key: ValueKey((app.shown, _topic)),
              controller: widget.controller,
              empty: app.outlet != null && _topic == 'All' && !app.busy
                  ? Empty(Icons.inbox_outlined, 'Nema ničega iz ovog medija', 'U poslednja ${app.store.keepDays} dana nije ništa objavio.')
                  : _nothing(context, app, _topic),
            ),
          ),
        ),
      ],
    );
  }
}

/// Investigative outlets only, so CINS, BIRN and KRIK don't drown in the daily news.
class DeepTab extends StatelessWidget {
  const DeepTab(this.controller, {super.key});
  final ScrollController controller;

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), days = app.store.keepDays;
    final names = [
      for (final s in app.store.enabled)
        if (s.deep) s.name,
    ];
    final list = names.length > 1 ? '${names.take(names.length - 1).join(', ')} i ${names.last}' : names.join();
    return RefreshIndicator(
      onRefresh: app.refresh,
      child: DayList(
        app.news.deep,
        controller: controller,
        top: names.isEmpty
            ? null
            : Padding(
                padding: const EdgeInsets.fromLTRB(4, 0, 0, 12),
                child: Muted(
                  'Istraživačke priče i provere činjenica iz poslednja $days dana: $list. Ovi mediji objavljuju ređe, '
                  'pa im se tekstovi lako izgube među dnevnim vestima.',
                  size: 13,
                ),
              ),
        empty: app.news.arts.isEmpty
            ? _nothing(context, app, 'All')
            : Empty(
                Icons.travel_explore,
                'Nema istraživanja',
                'U poslednja $days dana nije ništa objavljeno. Proverite i da li su CINS, BIRN, KRIK, Istinomer i Raskrikavanje uključeni u odeljku Mediji.',
              ),
      ),
    );
  }
}

class SavedTab extends StatelessWidget {
  const SavedTab(this.controller, {super.key});
  final ScrollController controller;

  @override
  Widget build(BuildContext context) => DayList(
    App.of(context).savedOnes,
    controller: controller,
    empty: const Empty(
      Icons.bookmark_border,
      'Još ništa nije sačuvano',
      'Pritisnite obeleživač na članku da ga sačuvate ovde. Sačuvani članci se ne brišu i otvaraju se bez interneta.',
    ),
  );
}

class SearchTab extends StatefulWidget {
  const SearchTab(this.controller, this.focus, {super.key});
  final ScrollController controller;
  final FocusNode focus;

  @override
  State<SearchTab> createState() => _SearchTabState();
}

class _SearchTabState extends State<SearchTab> {
  final _field = TextEditingController();
  Timer? _wait;
  int _n = 0;
  String _query = '';
  List<Article> _found = const [];

  @override
  void dispose() {
    _wait?.cancel();
    _field.dispose();
    super.dispose();
  }

  void _typed(String s) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 250), () async {
      final n = ++_n, found = await App.read(context).search(s);
      if (!mounted || n != _n) return;
      setState(() {
        _query = s.trim();
        _found = found;
      });
    });
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 2, 16, 8),
        child: TextField(
          controller: _field,
          focusNode: widget.focus,
          onChanged: _typed,
          textInputAction: TextInputAction.search,
          decoration: InputDecoration(
            isDense: true,
            prefixIcon: const Icon(Icons.search),
            hintText: 'Pretražite sve članke iz poslednja ${App.of(context).store.keepDays} dana',
            border: OutlineInputBorder(borderRadius: BorderRadius.circular(20)),
          ),
        ),
      ),
      Expanded(
        child: DayList(
          _found,
          key: ValueKey(_query),
          controller: widget.controller,
          top: _query.isEmpty || _found.isEmpty
              ? null
              : Padding(padding: const EdgeInsets.fromLTRB(4, 0, 0, 8), child: Muted(plural(_found.length, 'članak', 'članka', 'članaka'))),
          empty: _query.isNotEmpty
              ? const Empty(
                  Icons.search_off,
                  'Nema rezultata',
                  'Probajte kraću reč. Može ćirilica ili latinica, sa kvačicama ili bez njih.',
                )
              : const Empty(
                  Icons.search,
                  'Pretražite vesti',
                  'Upišite ime, mesto ili temu. Može ćirilica ili latinica, sa kvačicama ili bez njih.',
                ),
        ),
      ),
    ],
  );
}
