// Compares the port with the Windows app's own results on the same downloaded feeds and pages.
// Only runs with the data at hand: flutter test --dart-define=FIXTURES=<folder> test/compare_test.dart
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:sablja_vesti_srbija/article.dart';
import 'package:sablja_vesti_srbija/feeds.dart';
import 'package:sablja_vesti_srbija/model.dart';
import 'package:sablja_vesti_srbija/tables.dart';
import 'package:sablja_vesti_srbija/text.dart';

const dir = String.fromEnvironment('FIXTURES');
dynamic load(String n) => jsonDecode(File('$dir/$n').readAsStringSync());
String cut(Object? s) => '$s'.length > 160 ? '${'$s'.substring(0, 160)}…' : '$s';
List flat(List<Block> bs) => [
  for (final b in bs) b.isMedia ? [b.kind, b.url, b.caption, b.poster] : [b.kind, b.text],
];

void main() {
  if (dir.isEmpty) return;
  test('feeds', () {
    final d = load('feeds.json');
    var same = 0, diff = <String, int>{};
    for (final f in d['feeds']) {
      final src = builtin.firstWhere((s) => s.id == f['source']);
      List<Article> got;
      try {
        got = parseFeed(
          src,
          f['url'],
          f['topic'],
          utf8.decode(File('$dir/${f['file']}').readAsBytesSync(), allowMalformed: true),
          ((d['now'] as num) - 3 * 86400).floor(),
        );
      } catch (e) {
        print('${f['source']} ERROR $e');
        got = [];
      }
      final want = f['rows'] as List;
      if (got.length != want.length) print('${f['url']}: ${got.length} rows, Windows ${want.length}');
      for (var i = 0; i < got.length && i < want.length; i++) {
        final a = got[i], w = want[i];
        final mine = {
          'id': a.id,
          'title': a.title,
          'ts': a.ts,
          'image': a.image,
          'summary': a.summary,
          'section': a.section,
          'promo': a.promo ? 1 : 0,
          'content': a.content,
        };
        var ok = true;
        mine.forEach((k, v) {
          if (v == w[k] || (k == 'ts' && (v as int) - (w[k] as int) < 5 && v >= w[k])) return;
          ok = false;
          final n = diff['${f['source']} $k'] = (diff['${f['source']} $k'] ?? 0) + 1;
          if (n == 1) print('${f['source']} $k:\n   ${cut(v)}\n   ${cut(w[k])}');
        });
        if (ok) same++;
      }
    }
    print('SAME ROWS $same, DIFFERENT $diff');
  });

  test('pages', () {
    var same = 0, all = 0;
    for (final p in load('pages.json')) {
      final data = File('$dir/${p['file']}').readAsStringSync();
      for (final (what, got, want) in [
        ('page', flat(fromPage(data, p['url'], p['lead'])), p['blocks'] as List),
        ('feed', (p['body'] as String).contains('<') ? flat(fromHtml(p['body'], p['url'], p['lead'])) : [], p['feed'] as List),
        ('og', [ogImage(data)], [p['og']]),
      ]) {
        all++;
        final a = got.map(jsonEncode).toList(), b = want.map(jsonEncode).toList();
        if (a.join('\n') == b.join('\n')) {
          same++;
          continue;
        }
        print('${p['source']} $what ${a.length}/${b.length} ${p['url']}');
        for (final x in a.where((x) => !b.contains(x)).take(3)) print('   + ${cut(x)}');
        for (final x in b.where((x) => !a.contains(x)).take(3)) print('   - ${cut(x)}');
      }
    }
    print('SAME PAGES $same of $all');
  });

  test('grouping and topics', () {
    final d = load('arts.json'), arts = [for (final r in d['arts']) Article.row(Map<String, Object?>.from(r))];
    final t = Stopwatch()..start();
    final groups = cluster(arts);
    guessSections(arts, groups);
    print('group ms ${t.elapsedMilliseconds}');
    String key(Iterable ids) => (ids.toList()..sort()).join('|');
    final mine = {for (final g in groups) key(g.map((a) => a.id))}, want = {for (final g in d['groups']) key(g)};
    print('GROUPS ${mine.length}, Windows ${want.length}, only one side ${mine.difference(want).length + want.difference(mine).length}');
    final off = arts.where((a) => a.section != d['sections'][a.id]).toList();
    print('TOPICS different ${off.length} of ${arts.length}: ${off.take(4).map((a) => '${a.title} ${a.section}/${d['sections'][a.id]}')}');
  });
}
