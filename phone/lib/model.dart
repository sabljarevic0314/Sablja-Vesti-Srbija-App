/// One article as the lists use it. Its full text stays in the database.
class Article {
  Article({
    required this.id,
    required this.source,
    required this.title,
    required this.summary,
    required this.link,
    required this.ts,
    this.image = '',
    this.section = '',
    this.promo = false,
    this.read = false,
    this.saved = false,
    this.content = '',
  });

  Article.row(Map<String, Object?> r)
    : this(
        id: r['id'] as String,
        source: r['source'] as String? ?? '',
        title: r['title'] as String? ?? '',
        summary: r['summary'] as String? ?? '',
        link: r['link'] as String? ?? '',
        ts: r['ts'] as int? ?? 0,
        image: r['image'] as String? ?? '',
        section: r['section'] as String? ?? '',
        promo: r['promo'] == 1,
        read: r['read'] == 1,
        saved: r['saved'] == 1,
      );

  final String id, source, link;
  final int ts; // seconds
  String title, summary, image, section;
  String content; // only filled on the way from a feed to the database
  bool promo, read, saved;
  bool guessed = false; // the topic is our guess, not the outlet's
}

/// A piece of an article: p, h, li and quote hold text; img and video an address.
class Block {
  const Block(this.kind, this.text) : url = '', caption = '', poster = '';
  const Block.media(this.kind, this.url, [this.caption = '', this.poster = '']) : text = '';

  final String kind, text;
  final String url; // the picture, or the page or file that plays the video
  final String caption;
  final String poster; // a video's thumbnail

  bool get isMedia => kind == 'img' || kind == 'video';

  @override
  bool operator ==(Object other) =>
      other is Block && other.kind == kind && other.text == text && other.url == url && other.caption == caption && other.poster == poster;
  @override
  int get hashCode => Object.hash(kind, text, url, caption, poster);
}
