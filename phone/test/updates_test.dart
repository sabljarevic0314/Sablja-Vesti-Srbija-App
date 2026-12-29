import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:sablja_vesti_srbija/updates.dart';

void main() {
  const base = 'https://github.com/sabljarevic0314/Sablja-Vesti-Srbija-App/releases/download/v9.0.0';
  String release(String tag, String url) => jsonEncode({
    'tag_name': tag,
    'body': '## Novo\n**Ikona**',
    'assets': [
      {'browser_download_url': '$base/x.exe'},
      {'browser_download_url': url},
    ],
  });

  test('versions', () {
    expect(isNewer('v1.10.0', '1.9.9'), true);
    expect(isNewer('v1.1', '1.0.9'), true);
    expect(isNewer('v$version'), false);
    expect(isNewer(''), false);
  });
  test('a newer release with an APK of this project', () {
    final r = newerIn(release('v9.0.0', '$base/a.apk'))!;
    expect((r.version, r.notes, r.apk), ('9.0.0', 'Novo\nIkona', '$base/a.apk'));
    expect(newerIn(release('v0.9.0', '$base/a.apk')), null);
    expect(newerIn(release('v9.0.0', 'https://example.com/a.apk')), null);
    expect(newerIn('{}'), null);
  });
}
