/// Podešavanja.
library;

import 'package:flutter/material.dart';

import '../state.dart';
import '../updates.dart';
import 'widgets.dart';

class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late final _words = TextEditingController(text: App.read(context).store.get<List>('muted').join(', '));

  @override
  void dispose() {
    _words.dispose();
    super.dispose();
  }

  Widget _pick(AppState app, String label, String key, Map<String, String> values, void Function() after) => Row(
    spacing: 12,
    children: [
      Expanded(child: Text(label)),
      DropdownButton<String>(
        value: app.store.get<String>(key),
        borderRadius: BorderRadius.circular(12),
        items: [for (final e in values.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
        onChanged: (v) async {
          if (v == null || v == app.store.get<String>(key)) return;
          await app.store.set(key, v);
          app.touch();
          after();
        },
      ),
    ],
  );

  Widget _switch(AppState app, String label, String key) => Row(
    spacing: 12,
    children: [
      Expanded(child: Text(label)),
      Switch(
        value: app.store.get<bool>(key),
        onChanged: (v) async {
          await app.store.set(key, v);
          app.touch();
          await app.reload();
        },
      ),
    ],
  );

  Future<void> _mute(AppState app) async {
    final words = [
      for (final w in _words.text.split(','))
        if (w.trim().isNotEmpty) w.trim(),
    ];
    FocusManager.instance.primaryFocus?.unfocus();
    await app.store.set('muted', words);
    await app.reload();
    app.toast(words.isEmpty ? 'Nijedna reč se ne sakriva' : 'Sakrivam članke sa rečima: ${words.join(', ')}');
  }

  Future<void> _checkUpdate(AppState app) async {
    try {
      final r = await findUpdate(app.store);
      if (r == null) {
        app.toast('Imate najnoviju verziju ($version)');
      } else if (mounted) {
        offerUpdate(context, r);
      }
    } catch (_) {
      app.toast('Provera nije uspela. Proverite internet vezu.', error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = App.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Podešavanja'),
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        actions: [
          // the same three, in this order, in every Sablja app
          IconButton(
            icon: const Icon(Icons.favorite, color: Color(0xffff5e5b)),
            tooltip: 'Podržite aplikaciju na Ko-fi',
            onPressed: () => openLink('https://ko-fi.com/sabljarevic'),
          ),
          IconButton(icon: const Icon(Icons.system_update_alt), tooltip: 'Proveri ažuriranje', onPressed: () => _checkUpdate(app)),
          IconButton(
            icon: const Icon(Icons.contrast),
            tooltip: 'Svetla ili tamna tema',
            onPressed: () async {
              await app.store.set('theme', app.store.get<String>('theme') == 'White' ? 'Black' : 'White');
              app.touch();
            },
          ),
          const SizedBox(width: 4),
        ],
      ),
      body: ListView(
        padding: EdgeInsets.fromLTRB(16, 0, 16, 20 + MediaQuery.paddingOf(context).bottom),
        children: [
          Panel(
            title: 'Izgled',
            icon: Icons.palette_outlined,
            children: [
              _pick(app, 'Tema', 'theme', const {'Black': 'Tamna', 'White': 'Svetla'}, () {}),
              _switch(app, 'Prikaži ćirilične članke latinicom', 'latin'),
            ],
          ),
          Panel(
            title: 'Vesti',
            icon: Icons.newspaper,
            children: [
              _pick(app, 'Proveravaj vesti na', 'refresh', const {
                '5 minutes': '5 minuta',
                '10 minutes': '10 minuta',
                '30 minutes': '30 minuta',
                'Only when I ask': 'Samo ručno',
              }, () {}),
              const Muted('dok je aplikacija otvorena'),
              _switch(app, 'Najnovije: vest koju prenosi više medija prikaži jednom', 'group'),
              _switch(app, 'Sakrij sponzorisane članke', 'hide_promo'),
              TextField(
                controller: _words,
                onSubmitted: (_) => _mute(app),
                decoration: const InputDecoration(
                  labelText: 'Sakrij članke koji sadrže',
                  hintText: 'npr. rijaliti, horoskop',
                  isDense: true,
                  border: OutlineInputBorder(),
                ),
              ),
              Align(
                alignment: Alignment.centerRight,
                child: FilledButton(onPressed: () => _mute(app), child: const Text('Sačuvaj')),
              ),
              const Muted('Reči razdvojite zarezom. Važe i nastavci: „horoskop“ sakriva i „horoskopa“.'),
            ],
          ),
          Panel(
            title: 'Ažuriranje',
            icon: Icons.system_update,
            children: [
              Row(
                spacing: 12,
                children: [
                  const Expanded(child: Text('Jednom dnevno proveri da li postoji nova verzija')),
                  Switch(
                    value: app.store.get<bool>('update_auto'),
                    onChanged: (v) async {
                      await app.store.set('update_auto', v);
                      app.touch();
                    },
                  ),
                ],
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton.icon(
                  onPressed: () => _checkUpdate(app),
                  icon: const Icon(Icons.refresh),
                  label: const Text('Proveri sada'),
                ),
              ),
            ],
          ),
          Panel(
            title: 'Podaci',
            icon: Icons.storage,
            children: [
              _pick(app, 'Čuvaj članke i slike', 'keep', const {'2': '2 dana', '3': '3 dana'}, app.keepChanged),
              const Muted('Starije se samo briše. Sačuvani članci i njihove slike ostaju trajno.'),
              const Muted('Sablja Vesti Srbija $version. Sve ostaje na ovom telefonu i briše se sa aplikacijom.'),
              Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton.icon(
                  onPressed: () async {
                    await app.trimPics(everything: true);
                    app.toast('Slike su obrisane, osim onih u sačuvanim člancima');
                  },
                  icon: const Icon(Icons.delete_sweep),
                  label: const Text('Obriši slike'),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
