// Draws the phone screens with real articles, to look at them:
// flutter test --dart-define=DATA=<copy of a data folder> --dart-define=OUT=<folder> test/screens_test.dart
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sablja_vesti_srbija/main.dart';
import 'package:sablja_vesti_srbija/state.dart';
import 'package:sablja_vesti_srbija/store.dart';
import 'package:sablja_vesti_srbija/text.dart';
import 'package:sablja_vesti_srbija/ui/lists.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

const data = String.fromEnvironment('DATA'), out = String.fromEnvironment('OUT');

void main() {
  testWidgets('screens', (t) async {
    sqfliteFfiInit();
    t.view
      ..physicalSize = const Size(1080, 2280)
      ..devicePixelRatio = 3
      ..padding = const FakeViewPadding(top: 90, bottom: 132)
      ..viewPadding = const FakeViewPadding(top: 90, bottom: 132);
    addTearDown(t.view.reset);
    final key = GlobalKey();
    late AppState app;
    Future<void> wait([int ms = 700]) async {
      for (var i = 0; i < ms ~/ 50; i++) {
        await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 25)));
        await t.pump(const Duration(milliseconds: 50));
      }
    }

    Future<void> shot(String name) async {
      await wait();
      await t.runAsync(() async {
        final im = await (key.currentContext!.findRenderObject()! as RenderRepaintBoundary).toImage(pixelRatio: 1.2);
        File('$out/$name.png').writeAsBytesSync((await im.toByteData(format: ui.ImageByteFormat.png))!.buffer.asUint8List());
      });
    }

    await t.runAsync(() async {
      final fonts = '${File(Platform.resolvedExecutable).parent.parent.parent.path}/material_fonts';
      for (final (family, files) in [
        ('Roboto', ['Roboto-Regular.ttf', 'Roboto-Medium.ttf', 'Roboto-Bold.ttf']),
        ('MaterialIcons', ['MaterialIcons-Regular.otf']),
      ]) {
        final l = FontLoader(family);
        for (final f in files) {
          l.addFont(File('$fonts/$f').readAsBytes().then((b) => ByteData.view(b.buffer)));
        }
        await l.load();
      }
      final s = await Store.open(Directory(data), databaseFactoryFfi);
      await s.setMeta('updated', nowSeconds());
      await s.setMeta('welcomed', false);
      app = AppState(s);
    });
    await t.pumpWidget(RepaintBoundary(key: key, child: VestiApp(app)));
    await shot('0-welcome');
    await t.tap(find.textContaining('Nastavi ('));
    await wait(3000);
    await shot('1-top');
    await t.tap(find.text('Najnovije'));
    await shot('2-latest');
    await t.fling(find.byType(ArticleRow).first, const Offset(0, -900), 3000);
    await wait(3000);
    await shot('3-latest-scrolled');
    final row = find.byType(ArticleRow).hitTestable().at(1);
    final a = t.widget<ArticleRow>(row).a;
    await t.tap(row);
    await wait(1500);
    await shot('4-reader');
    expect(a.read, true);
    await t.tap(find.byTooltip('Sačuvaj za kasnije').hitTestable().first);
    await wait();
    await t.tap(find.byTooltip('Nazad'));
    await shot('5-back');
    await t.tap(find.text('Sačuvano').last);
    await wait(2500);
    await shot('6-saved');
    await t.tap(find.text('Istraživanja'));
    await shot('7-deep');
    await t.tap(find.text('Pretraga'));
    await wait();
    await t.enterText(find.byType(TextField), 'vučić');
    await wait(1500);
    await shot('8-search');
    await t.tap(find.byTooltip('Mediji'));
    await shot('9-sources');
    await t.pageBack();
    await wait();
    await t.tap(find.byTooltip('Podešavanja'));
    await shot('a-settings');
    await t.tap(find.text('Tamna'));
    await wait();
    await t.tap(find.text('Svetla').last);
    await wait();
    await t.pageBack();
    await wait();
    await t.tap(find.text('Glavno'));
    await wait();
    await t.tap(find.byTooltip('Izaberi medij'));
    await shot('b-outlets-light');
    await t.tap(find.text('Danas').last);
    await shot('c-one-outlet-light');
    expect(find.text('Danas'), findsWidgets);
    final list = t.widget<ListView>(find.descendant(of: find.byType(LatestTab), matching: find.byType(ListView)).last);
    expect(list.controller!.offset, 0); // another outlet: from the top
    await t.pumpWidget(const SizedBox());
    await wait(200);
    await t.runAsync(app.store.close);
  }, skip: data.isEmpty);
}
