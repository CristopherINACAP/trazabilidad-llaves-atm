import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'app/estado.dart';
import 'app/tema.dart';
import 'pantallas/inicio.dart';
import 'pantallas/login.dart';
import 'pantallas/servidor.dart';
import 'servicios/avisos.dart';
import 'servicios/lector_zebra.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initializeDateFormatting('es');
  SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  final estado = EstadoApp();
  runApp(Estado(estado: estado, child: const TrazabilidadApp()));
  estado.iniciar();
  LectorZebra.iniciar(); // lector integrado Zebra (si existe)
  Avisos.iniciar(); // notificaciones de traspasos programados
}

class TrazabilidadApp extends StatelessWidget {
  const TrazabilidadApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Sistema de Trazabilidad para Llaves ATM',
      debugShowCheckedModeBanner: false,
      theme: construirTema(),
      locale: const Locale('es', 'CL'),
      supportedLocales: const [Locale('es', 'CL'), Locale('es')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      home: const Raiz(),
    );
  }
}

/// Decide la pantalla según la fase de la sesión.
class Raiz extends StatelessWidget {
  const Raiz({super.key});

  @override
  Widget build(BuildContext context) {
    final estado = Estado.de(context);
    final Widget pantalla = switch (estado.fase) {
      Fase.cargando => const _Arranque(),
      Fase.sinServidor => const ServidorPantalla(),
      Fase.sinSesion => const LoginPantalla(),
      Fase.listo => const InicioPantalla(),
    };
    return AnimatedSwitcher(duration: const Duration(milliseconds: 350), child: pantalla);
  }
}

class _Arranque extends StatelessWidget {
  const _Arranque();

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Container(
          decoration: const BoxDecoration(gradient: Paleta.degradadoMarca),
          alignment: Alignment.center,
          child: const Column(mainAxisSize: MainAxisSize.min, children: [
            Icon(Icons.key_rounded, color: Colors.white, size: 64),
            SizedBox(height: 16),
            Text('SISTEMA DE TRAZABILIDAD PARA', style: TextStyle(color: Colors.white70, fontSize: 12, letterSpacing: 1.4)),
            SizedBox(height: 4),
            Text('Llaves ATM', style: TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w800)),
            SizedBox(height: 24),
            SizedBox(width: 28, height: 28, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 3)),
          ]),
        ),
      );
}
