import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import 'state.dart';
import 'store.dart';
import 'ui/home.dart';
import 'ui/sources_page.dart';
import 'ui/widgets.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // where the earlier Python app kept its data, so installing over it keeps what was saved
  final base = await getApplicationSupportDirectory();
  final store = await Store.open(Directory('${base.path}/data/Sablja Vesti Srbija'));
  runApp(VestiApp(AppState(store)));
  // the Python app's unpacked program files, of no use any more (its data is in the folder above)
  final old = Directory('${base.path}/flet');
  if (await old.exists()) await old.delete(recursive: true).catchError((_) => old);
}

class VestiApp extends StatefulWidget {
  const VestiApp(this.state, {super.key});
  final AppState state;

  @override
  State<VestiApp> createState() => _VestiAppState();
}

class _VestiAppState extends State<VestiApp> {
  final _messages = GlobalKey<ScaffoldMessengerState>();
  late bool _welcomed = widget.state.store.meta('welcomed') == true;

  @override
  void initState() {
    super.initState();
    widget.state.toast = (message, {error = false}) => _messages.currentState
      ?..clearSnackBars()
      ..showSnackBar(
        SnackBar(content: Text(message), duration: const Duration(milliseconds: 2200), backgroundColor: error ? Colors.red.shade700 : null),
      );
  }

  @override
  Widget build(BuildContext context) => App(
    state: widget.state,
    child: Builder(
      builder: (context) {
        final dark = App.of(context).store.get<String>('theme') != 'White';
        return AnnotatedRegion<SystemUiOverlayStyle>(
          value: (dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark).copyWith(
            statusBarColor: Colors.transparent,
            systemNavigationBarColor: Colors.transparent,
          ),
          child: MaterialApp(
            title: 'Sablja Vesti',
            debugShowCheckedModeBanner: false,
            scaffoldMessengerKey: _messages,
            theme: theme(dark),
            home: _welcomed ? const Home() : Welcome(() => setState(() => _welcomed = true)),
          ),
        );
      },
    ),
  );
}
