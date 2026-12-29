/// New versions, from this project's GitHub releases: the browser downloads the APK, Android installs it.
library;

import 'dart:convert';

import 'net.dart';
import 'store.dart';

const version = '1.1.0'; // as in pubspec.yaml
const _repo = 'https://github.com/sabljarevic0314/Sablja-Vesti-Srbija-App';
const _api = 'https://api.github.com/repos/sabljarevic0314/Sablja-Vesti-Srbija-App/releases/latest';

class Release {
  const Release(this.version, this.notes, this.apk);
  final String version, notes, apk;
}

List<int> _key(String v) => [for (final m in RegExp(r'\d+').allMatches(v).take(3)) int.parse(m[0]!)];

bool isNewer(String tag, [String than = version]) {
  final a = _key(tag), b = _key(than);
  for (var i = 0; i < 3; i++) {
    final x = i < a.length ? a[i] : 0, y = i < b.length ? b[i] : 0;
    if (x != y) return x > y;
  }
  return false;
}

/// The release in GitHub's answer when it is newer than this app and has an APK, else null.
Release? newerIn(String json) {
  final j = jsonDecode(json) as Map;
  final tag = '${j['tag_name'] ?? ''}';
  final links = [for (final a in (j['assets'] ?? []) as List) '${a['browser_download_url']}'];
  final apk = links.where((l) => l.startsWith('$_repo/releases/download/') && l.endsWith('.apk')).firstOrNull;
  if (apk == null || !isNewer(tag)) return null;
  final notes = '${j['body'] ?? ''}'.replaceAll(RegExp(r'^#+ *', multiLine: true), '').replaceAll('**', '').replaceAll('`', '').trim();
  return Release(tag.replaceFirst('v', ''), notes, apk);
}

/// Ask GitHub. Throws when it can't be reached.
Future<Release?> findUpdate(Store store) async {
  final r = await fetch(_api, headers: {'Accept': 'application/vnd.github+json'});
  await store.setMeta('update_checked', nowMs());
  return newerIn(r.text);
}

int nowMs() => DateTime.now().millisecondsSinceEpoch;

/// By itself: at most once a day, and only while that is switched on.
bool due(Store store) => store.get<bool>('update_auto') && nowMs() - (store.meta('update_checked') as int? ?? 0) > 86400000;
