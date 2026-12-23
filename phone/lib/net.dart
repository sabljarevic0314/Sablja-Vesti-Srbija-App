/// Downloads, with the same headers as on Windows.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

final _client = HttpClient()
  ..connectionTimeout = const Duration(seconds: 8)
  ..idleTimeout = const Duration(seconds: 10)
  ..userAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36';

class Reply {
  Reply(this.status, this.headers, this.bytes);
  final int status;
  final HttpHeaders headers;
  final Uint8List bytes;

  /// The text, by the character set the site declares, else UTF-8.
  String get text =>
      headers.contentType?.charset?.toLowerCase() == 'iso-8859-1' ? latin1.decode(bytes) : utf8.decode(bytes, allowMalformed: true);
}

class StatusError implements Exception {
  StatusError(this.status);
  final int status;
}

Future<Reply> fetch(String url, {Map<String, String> headers = const {}, int maxBytes = 30 << 20}) async {
  Future<Reply> go() async {
    final q = await _client.getUrl(Uri.parse(url));
    q.headers.set('Accept-Language', 'sr,sr-Latn;q=0.9,en;q=0.5');
    headers.forEach(q.headers.set);
    final r = await q.close();
    if (r.statusCode != 200 && r.statusCode != 304) {
      unawaited(r.drain<void>().catchError((_) {}));
      throw StatusError(r.statusCode);
    }
    final out = BytesBuilder(copy: false);
    await for (final part in r) {
      out.add(part);
      if (out.length > maxBytes) throw const HttpException('prevelik odgovor');
    }
    return Reply(r.statusCode, r.headers, out.takeBytes());
  }

  return go().timeout(const Duration(seconds: 28));
}

String explain(Object e) => switch (e) {
  StatusError() => 'Sajt je odgovorio greškom ${e.status}',
  TimeoutException() => 'Sajt predugo ne odgovara',
  FormatException() => e.message,
  IOException() => 'Sajt nije dostupan',
  _ => '$e'.length > 90 ? '$e'.substring(0, 90) : '$e',
};

/// Runs [work] over [items], at most [n] at a time.
Future<void> pool<T>(Iterable<T> items, int n, Future<void> Function(T) work) async {
  final it = items.iterator;
  Future<void> worker() async {
    while (it.moveNext()) {
      await work(it.current);
    }
  }

  await Future.wait([for (var i = 0; i < n; i++) worker()]);
}
