/// Mediji: switch outlets on and off, add any other RSS feed. And the first start, where they are chosen.
library;

import 'package:flutter/material.dart';

import '../state.dart';
import '../tables.dart';
import '../text.dart';
import 'widgets.dart';

const _hints = {
  critical: 'Nezavisne redakcije i istraživački mediji.',
  business: 'Specijalizovani mediji.',
  other: 'Državni, provladini, tabloidni i opšti mediji. Isključeni su dok ih ne uključite.',
  own: 'Mediji koje ste sami dodali.',
};

void openSources(BuildContext context) => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => const SourcesPage()));

class _Outlet extends StatelessWidget {
  const _Outlet(this.source, {required this.end, this.note, this.onTap});
  final Source source;
  final Widget? note;
  final List<Widget> end;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: context.colors.surfaceContainerHigh,
    borderRadius: BorderRadius.circular(12),
    child: InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(10, 6, 6, 6),
        child: Row(
          children: [
            Badge2(source),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    source.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                  ),
                  ?note,
                ],
              ),
            ),
            ...end,
          ],
        ),
      ),
    ),
  );
}

class SourcesPage extends StatefulWidget {
  const SourcesPage({super.key});

  @override
  State<SourcesPage> createState() => _SourcesPageState();
}

class _SourcesPageState extends State<SourcesPage> {
  final _url = TextEditingController(), _name = TextEditingController();
  String _message = '';
  bool _looking = false;

  @override
  void dispose() {
    _url.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    if (_url.text.trim().isEmpty || _looking) return;
    setState(() {
      _looking = true;
      _message = 'Tražim RSS';
    });
    final (said, added) = await App.read(context).addOutlet(_url.text, _name.text);
    if (!mounted) return;
    setState(() {
      _looking = false;
      _message = said;
      if (added) {
        _url.clear();
        _name.clear();
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final app = App.of(context), all = app.store.sources.values.toList();
    final on = all.where(app.store.isOn).length;
    void every(bool to) => app.switchOutlets([
      for (final s in all)
        if (app.store.isOn(s) != to) s.id,
    ], to);
    return Scaffold(
      appBar: AppBar(title: const Text('Mediji'), backgroundColor: Theme.of(context).scaffoldBackgroundColor),
      body: ListView(
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: EdgeInsets.fromLTRB(16, 0, 16, 20 + MediaQuery.paddingOf(context).bottom),
        children: [
          Panel(
            title: 'Uključeno: $on od ${all.length}',
            children: [
              Wrap(
                spacing: 8,
                children: [
                  OutlinedButton.icon(onPressed: () => every(true), icon: const Icon(Icons.done_all), label: const Text('Uključi sve')),
                  OutlinedButton.icon(
                    onPressed: () => every(false),
                    icon: const Icon(Icons.remove_done),
                    label: const Text('Isključi sve'),
                  ),
                ],
              ),
            ],
          ),
          for (final g in groupNames)
            if (all.any((s) => s.group == g))
              Panel(title: g, children: [Muted(_hints[g]!), for (final s in all.where((s) => s.group == g)) _row(context, app, s)]),
          Panel(
            title: 'Dodajte još jedan medij',
            children: [
              TextField(
                controller: _url,
                keyboardType: TextInputType.url,
                autocorrect: false,
                decoration: const InputDecoration(labelText: 'Adresa sajta ili RSS-a', isDense: true, border: OutlineInputBorder()),
              ),
              Row(
                spacing: 10,
                children: [
                  Expanded(
                    child: TextField(
                      controller: _name,
                      onSubmitted: (_) => _add(),
                      decoration: const InputDecoration(labelText: 'Naziv (nije obavezno)', isDense: true, border: OutlineInputBorder()),
                    ),
                  ),
                  FilledButton.icon(onPressed: _looking ? null : _add, icon: const Icon(Icons.add), label: const Text('Dodaj')),
                ],
              ),
              if (_message.isNotEmpty) Muted(_message, size: 13),
            ],
          ),
        ],
      ),
    );
  }

  Widget _row(BuildContext context, AppState app, Source s) {
    final on = app.store.isOn(s), error = on ? app.errors[s.id] : null;
    final note =
        error ??
        (!on
            ? Uri.parse(s.feeds.first.$1).host.replaceFirst('www.', '')
            : app.pending.contains(s.id)
            ? 'Preuzimam vesti'
            : '${plural(app.news.counts[s.id] ?? 0, 'članak', 'članka', 'članaka')} za ${app.store.keepDays} dana');
    return _Outlet(
      s,
      note: Text(
        note,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: TextStyle(fontSize: 11, color: error != null ? context.colors.error : context.colors.onSurfaceVariant),
      ),
      onTap: () => app.switchOutlets([s.id], !on),
      end: [
        if (s.group == own)
          IconButton(icon: const Icon(Icons.delete_outline, size: 20), tooltip: 'Ukloni', onPressed: () => app.removeOutlet(s.id)),
        Switch(value: on, onChanged: (v) => app.switchOutlets([s.id], v)),
      ],
    );
  }
}

/// First start: choose the outlets to follow. Nothing is downloaded before that.
class Welcome extends StatefulWidget {
  const Welcome(this.done, {super.key});
  final VoidCallback done;

  @override
  State<Welcome> createState() => _WelcomeState();
}

class _WelcomeState extends State<Welcome> {
  late final AppState _app = App.read(context);
  late final Map<String, bool> _on = {for (final s in _app.store.sources.values) s.id: _app.store.isOn(s)};

  void _all(bool to) => setState(() => _on.updateAll((_, _) => to));

  Future<void> _finish() async {
    await _app.store.turn(_on);
    await _app.store.setMeta('welcomed', true);
    widget.done();
  }

  @override
  Widget build(BuildContext context) {
    final n = _on.values.where((v) => v).length, all = _app.store.sources.values;
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  const Text('Koje medije želite da pratite?', style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  const Muted(
                    'Sablja Vesti Srbija preuzima vesti samo iz medija koje izaberete. Izbor kasnije menjate u odeljku Mediji.',
                    size: 13,
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Wrap(
                      spacing: 8,
                      children: [
                        OutlinedButton(onPressed: () => _all(true), child: const Text('Izaberi sve')),
                        OutlinedButton(onPressed: () => _all(false), child: const Text('Poništi sve')),
                      ],
                    ),
                  ),
                  for (final g in groupNames)
                    if (all.any((s) => s.group == g))
                      Panel(
                        title: g,
                        children: [
                          for (final s in all.where((s) => s.group == g))
                            _Outlet(
                              s,
                              onTap: () => setState(() => _on[s.id] = !_on[s.id]!),
                              end: [Checkbox(value: _on[s.id], onChanged: (v) => setState(() => _on[s.id] = v!))],
                            ),
                        ],
                      ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
              child: SizedBox(
                width: double.infinity,
                height: 48,
                child: FilledButton(
                  onPressed: n == 0 ? null : _finish,
                  child: Text(n == 0 ? 'Izaberite bar jedan medij' : 'Nastavi (${plural(n, 'medij', 'medija', 'medija')})'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
