/// Pictures: downloaded a few at a time, kept as files. The screen decodes them at the size it shows them.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';

import 'net.dart';

class _Job {
  _Job(this.url);
  final String url;
  final done = Completer<File?>();
  int wanted = 0;
}

class Pics {
  Pics(this.dir) {
    try {
      dir.createSync(recursive: true);
      for (final f in dir.listSync().whereType<File>()) {
        _note(f.uri.pathSegments.last);
      }
    } on FileSystemException {
      // no cache: pictures are downloaded again
    }
  }

  final Directory dir;
  final _have = <String, String>{}; // address's hash -> file name
  final _queue = <String, _Job>{};
  final _failed = <String, DateTime>{};
  int _running = 0;

  /// The earlier Python app kept shrunk copies (hash.340.jpg, hash.1120.jpg, hash.1120w.jpg): use the best one there is.
  static int _rank(String name) => name.endsWith('.pic')
      ? 9
      : name.contains('.1120w.')
      ? 4
      : name.contains('.112')
      ? 3
      : name.contains('.570.')
      ? 2
      : 1;

  void _note(String name) {
    if (name.endsWith('.tmp')) return;
    final h = name.split('.').first, old = _have[h];
    if (old == null || _rank(name) > _rank(old)) _have[h] = name;
  }

  static String hash(String url) => sha1.convert(utf8.encode(url)).toString();

  /// The file, if it takes no waiting.
  File? ready(String url) {
    final name = _have[hash(url)];
    return name == null ? null : File('${dir.path}/$name');
  }

  /// The file once it is here, null when it can't be had. Whatever was asked for last comes first: it is on screen.
  /// Call [release] when it is no longer needed.
  Future<File?> get(String url) {
    if (ready(url) case final File f) return Future.value(f);
    final failed = _failed[url];
    if (failed != null && DateTime.now().difference(failed).inMinutes < 5) return Future.value();
    final job = _queue.remove(url) ?? _active[url] ?? _Job(url);
    if (!_active.containsKey(url)) _queue[url] = job;
    job.wanted++;
    _next();
    return job.done.future;
  }

  final _active = <String, _Job>{};

  /// A row scrolled away before its turn came: don't download for it.
  void release(String url) {
    final job = _queue[url];
    if (job != null && --job.wanted <= 0) {
      _queue.remove(url);
      job.done.complete(null);
    }
  }

  void _next() {
    while (_running < 6 && _queue.isNotEmpty) {
      final job = _queue.remove(_queue.keys.last)!;
      _active[job.url] = job;
      _running++;
      unawaited(_load(job));
    }
  }

  Future<void> _load(_Job job) async {
    File? out;
    try {
      final r = await fetch(job.url, maxBytes: 20 << 20);
      if (r.bytes.length > 100) {
        final h = hash(job.url), tmp = File('${dir.path}/$h.tmp');
        await dir.create(recursive: true);
        await tmp.writeAsBytes(r.bytes);
        out = await tmp.rename('${dir.path}/$h.pic');
        _note('$h.pic');
      }
    } catch (_) {
      _failed[job.url] = DateTime.now(); // the outlet's name stays in its place
    }
    _running--;
    _active.remove(job.url);
    job.done.complete(out);
    _next();
  }

  /// Delete pictures older than [days] (all of them when null), except those of saved articles.
  Future<void> trim(int? days, Iterable<String> keep) async {
    final safe = keep.map(hash).toSet();
    try {
      await for (final f in dir.list()) {
        if (f is! File) continue;
        final name = f.uri.pathSegments.last, h = name.split('.').first;
        if (safe.contains(h) || name.endsWith('.tmp')) continue;
        if (days != null && DateTime.now().difference(await f.lastModified()).inHours < days * 24) continue;
        await f.delete();
        _have.remove(h);
      }
    } on FileSystemException {
      // next time
    }
  }
}
