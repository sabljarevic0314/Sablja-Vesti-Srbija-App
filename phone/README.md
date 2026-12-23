# Sablja Vesti for Android

The phone app, in Flutter. The Windows app (Python, `../vesti`) is separate; both follow the same rules.

- `lib/tables.dart` outlets, topics and word lists; `lib/text.dart` Latin script, topics, grouping; `lib/feeds.dart` and
  `lib/article.dart` parsing. These are ports of `vesti/sources.py`, `text.py`, `feeds.py` and `article.py`: change both.
- `lib/store.dart` SQLite, the same file and tables as the earlier Python phone app, so an update keeps what was saved.
- `lib/state.dart` shared data and refreshing (heavy work runs in isolates); `lib/pics.dart` pictures; `lib/ui/` screens.
- Never set a height on the `NavigationBar`: it already adds the room Android's own buttons need.

Test: `flutter test test/app_test.dart`. To look at the screens or compare with the Windows app's results, see the first
lines of `test/screens_test.dart` and `test/compare_test.dart`. Build: `build.ps1`.
