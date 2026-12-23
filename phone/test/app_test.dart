import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:sablja_vesti_srbija/article.dart';
import 'package:sablja_vesti_srbija/feeds.dart';
import 'package:sablja_vesti_srbija/model.dart';
import 'package:sablja_vesti_srbija/pics.dart';
import 'package:sablja_vesti_srbija/state.dart';
import 'package:sablja_vesti_srbija/store.dart';
import 'package:sablja_vesti_srbija/tables.dart';
import 'package:sablja_vesti_srbija/text.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

Article art(String id, String title, {String source = 'n1', double hours = 1, String section = '', String summary = ''}) =>
    Article(id: id, source: source, title: title, summary: summary, link: id, ts: nowSeconds() - (hours * 3600).round(), section: section);

const src = Source('n1', 'N1', critical, 0, []);

void main() {
  sqfliteFfiInit();
  late Directory dir;
  setUp(() => dir = Directory.systemTemp.createTempSync('vesti'));
  tearDown(() {
    try {
      dir.deleteSync(recursive: true);
    } on FileSystemException {
      // Windows still holds the database for a moment
    }
  });

  test('latin, fold, strip, plural', () {
    expect(latin('Његош и ЊЕГОШ, Џеп, љубав'), 'Njegoš i NJEGOŠ, Džep, ljubav');
    expect(fold('Đoković ČAŠA Жижа'), 'djokovic casa zizza'.replaceAll('zizza', 'ziza'));
    expect(strip('<p>A&amp;B&nbsp; <b>c</b></p><script>x</script> &quot;d&quot;'), 'A&B c "d"');
    expect([1, 2, 5, 11, 12, 21, 22].map((n) => plural(n, 'članak', 'članka', 'članaka').split(' ').last), [
      'članak', 'članka', 'članaka', 'članaka', 'članaka', 'članak', 'članka', //
    ]);
  });

  test('addresses keep the form the Windows app stores', () {
    expect(cleanUrl('https://a.rs/x/?utm_source=rss&id=5&fbclid=z#top'), 'https://a.rs/x/?id=5');
    expect(cleanUrl('https://a.rs/Čaša?q=a b'), 'https://a.rs/Čaša?q=a+b');
    expect(join('https://a.rs/feed/', '/vest/1'), 'https://a.rs/vest/1');
  });

  test('dates', () {
    int utc(int h) => DateTime.utc(2026, 7, 1, h).millisecondsSinceEpoch ~/ 1000;
    expect(when('Wed, 01 Jul 2026 12:00:00 +0200'), utc(10));
    expect(when('Sre, 01 jul 2026 12:00:00 GMT'), utc(12));
    expect(when('2026-07-01T12:00:00Z'), utc(12));
    expect(when('nonsense'), closeTo(nowSeconds(), 2));
  });

  test('a feed with a bare & and an unclosed tag still gives its articles', () {
    const xml =
        '<?xml version="1.0"?><rss xmlns:content="x"><channel><title>T</title><item><title>Prva & druga</title><br>'
        '<link>https://n1info.rs/sport/a?utm_source=x</link><description><![CDATA[<img src="https://n1info.rs/p.jpg"> Opis &nbsp;vesti.]]></description>'
        '</item><item><title>Đ &#268;</title><link>https://n1info.rs/b/</link><category>Kultura</category></item></channel></rss>';
    final got = parseFeed(src, 'https://n1info.rs/feed/', null, xml, 0);
    expect(got.map((a) => a.title), ['Prva & druga', 'Đ Č']);
    expect(
      (got[0].id, got[0].section, got[0].image, got[0].summary),
      ('https://n1info.rs/sport/a', 'Sport', 'https://n1info.rs/p.jpg', 'Opis vesti.'),
    );
    expect(got[1].section, 'Culture');
  });

  test('an article keeps its pictures, videos and order, and survives being saved', () {
    final long = 'Ovo je dovoljno dugačak pasus običnog teksta u članku. ' * 3;
    final page =
        '<html><body><nav><p>$long</p></nav><article><h2>Naslov</h2><p>$long</p><figure><img src="/a-1200x800.jpg"><figcaption>Opis</figcaption></figure>'
        '<p>Drugi. $long</p><iframe src="https://www.youtube.com/embed/abcdefghijk"></iframe><div class="related"><p>Povezano</p></div></article></body></html>';
    final got = fromPage(page, 'https://a.rs/x');
    expect(got.map((b) => b.kind), ['h', 'p', 'img', 'p', 'video']);
    expect((got[2].url, got[2].caption), ('https://a.rs/a-1200x800.jpg', 'Opis'));
    expect(got[4].url, 'https://www.youtube.com/watch?v=abcdefghijk');
    expect(fromHtml(toHtml(got), 'https://a.rs/x'), got);
  });

  test('the same story is one group, topics are filled in', () {
    final arts = [
      art('1', 'Požar u fabrici municije u Bariču', source: 'n1', section: 'Crime'),
      art('2', 'Veliki požar u fabrici municije Barič', source: 'nova', hours: 2),
      art('3', 'Đoković pobedio u finalu turnira u Beogradu', source: 'danas'),
      for (var i = 0; i < 20; i++) art('x$i', 'Neka sasvim druga tema broj$i reč$i', source: 'beta', hours: 3),
    ];
    final groups = cluster(arts);
    expect(groups.firstWhere((g) => g.length > 1).map((a) => a.id), ['1', '2']);
    guessSections(arts, groups);
    expect((arts[1].section, arts[2].section), ('Crime', 'Sport'));
  });

  test('opens the earlier Python app\'s database: saved, read and settings stay', () async {
    final db = await databaseFactoryFfi.openDatabase('${dir.path}/vesti.db');
    for (final q in [
      'CREATE TABLE articles(id TEXT PRIMARY KEY, source TEXT, title TEXT, summary TEXT, content TEXT, image TEXT, link TEXT, ts INTEGER, '
          'section TEXT, promo INTEGER DEFAULT 0, read INTEGER DEFAULT 0, saved INTEGER DEFAULT 0)',
      'CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)',
      "INSERT INTO meta VALUES('settings', '{\"theme\": \"White\", \"on\": {\"n1\": false}, \"keep\": \"2\"}'), ('welcomed', 'true')",
      "INSERT INTO articles VALUES('s', 'n1', 'Sačuvana', '', '<p>tekst</p>', 'https://a.rs/p.jpg', 's', 1000, '', 0, 1, 1), "
          "('o', 'n1', 'Stara', '', '', '', 'o', 1000, '', 0, 0, 0)",
    ]) {
      await db.execute(q);
    }
    await db.close();
    Directory('${dir.path}/images').createSync();
    final old = File('${dir.path}/images/${Pics.hash('https://a.rs/p.jpg')}.340.jpg')..writeAsBytesSync([1]);
    old.setLastModifiedSync(DateTime(2020));
    final other = File('${dir.path}/images/${Pics.hash('https://a.rs/q.jpg')}.340.jpg')..writeAsBytesSync([1]);
    other.setLastModifiedSync(DateTime(2020));

    final s = await Store.open(dir, databaseFactoryFfi), app = AppState(s);
    expect((s.get<String>('theme'), s.keepDays, s.meta('welcomed'), s.isOn(builtin.first)), ('White', 2, true, false));
    expect(app.pics.ready('https://a.rs/p.jpg'), isNotNull);
    await s.prune();
    await app.trimPics();
    expect((await s.everything()).map((a) => (a.id, a.saved, a.read)), [('s', true, true)]);
    expect((old.existsSync(), other.existsSync()), (true, false)); // a saved article's picture is never cleaned up
    await s.add([art('s', 'Novi naslov')..content = 'nov']);
    expect(await s.content('s'), '<p>tekst</p>');
    await s.close();
  });

  test('refresh: fetches once, keeps the list still while reading, saves for offline', () async {
    var asked = 0, titles = ['Prva vest o vladi', 'Druga vest o sportu'];
    final server = await HttpServer.bind('127.0.0.1', 0), base = 'http://127.0.0.1:${server.port}';
    final text = 'Dugačak tekst članka koji se čita bez interneta. ' * 30;
    server.listen((q) async {
      final r = q.response;
      if (q.uri.path == '/feed') {
        asked++;
        final tag = '"${titles.length}"';
        r.headers.set('ETag', tag);
        if (q.headers.value('if-none-match') == tag) {
          r.statusCode = 304;
        } else {
          r.headers.contentType = ContentType('text', 'xml', charset: 'utf-8');
          r.write(
            '<rss><channel>${titles.map((t) => '<item><title>$t</title><link>$base/${slug(t)}</link></item>').join()}</channel></rss>',
          );
        }
      } else if (q.uri.path.endsWith('.jpg')) {
        r.add(List.filled(200, 7));
      } else {
        r.headers.contentType = ContentType.html;
        r.add(
          utf8.encode(
            '<html><head><meta property="og:image" content="$base/p.jpg"></head><body><article><p>$text</p></article></body></html>',
          ),
        );
      }
      await r.close();
    });
    final s = await Store.open(dir, databaseFactoryFfi);
    await s.turn({for (final x in builtin) x.id: false});
    await s.set('custom', [
      {'id': 'my-1', 'name': 'Moj', 'url': '$base/feed'},
    ]);
    final app = AppState(s);
    await app.refresh();
    expect((app.news.arts.length, app.errors.length, asked), (2, 0, 1));
    expect(app.news.arts.every((a) => a.image == '$base/p.jpg'), true); // looked up on the page
    titles = [...titles, 'Treća vest iz sveta'];
    await app.refresh(quiet: true);
    expect((app.news.arts.length, app.waitingCount), (2, 1));
    app.takeWaiting();
    expect((app.news.arts.length, app.waitingCount), (3, 0));
    await app.refresh();
    expect((asked, app.news.arts.length), (3, 3));

    final a = app.news.arts.first;
    app.markRead(a);
    await app.toggleSaved(a);
    for (var i = 0; i < 100 && (app.pics.ready(a.image) == null || await s.content(a.id) == ''); i++) {
      await Future<void>.delayed(const Duration(milliseconds: 20));
    }
    await server.close(force: true);
    final (blocks, full) = await app.readArticle(a);
    expect((full, blocks.first.text), (true, text.trim()));
    expect(app.savedOnes.single.id, a.id);
    await app.reload();
    expect(app.news.arts.firstWhere((x) => x.id == a.id).read, true);
    expect((await app.search('vladi')).length, 1);
    await app.refresh();
    expect(app.errors.keys, ['my-1']);
    await s.close();
  });
}
