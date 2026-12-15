import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Paleta del Sistema de Trazabilidad para Llaves ATM.
/// Base azul marino institucional con colores de estado bien diferenciados.
class Paleta {
  static const marino = Color(0xFF0F1B2D);
  static const marino2 = Color(0xFF182A44);
  static const azul = Color(0xFF2563EB);
  static const azulClaro = Color(0xFF60A5FA);
  static const turquesa = Color(0xFF0E9384);
  static const violeta = Color(0xFF5B5BD6);
  static const verde = Color(0xFF16955A);
  static const ambar = Color(0xFFC2760C);
  static const rojo = Color(0xFFD13A3A);
  static const gris = Color(0xFF64748B);
  static const fondo = Color(0xFFF3F5F9);
  static const borde = Color(0xFFE2E7EF);
  static const texto = Color(0xFF0F172A);

  static const degradadoMarca = LinearGradient(
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
    colors: [marino, marino2],
  );

  /// Degradado casi plano: solo da profundidad, sin brillo.
  static LinearGradient degradado(Color c) => LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [c, Color.lerp(c, marino, .18)!],
      );
}

ThemeData construirTema() {
  final esquema = ColorScheme.fromSeed(
    seedColor: Paleta.azul,
    primary: Paleta.azul,
    secondary: Paleta.turquesa,
    surface: Colors.white,
    error: Paleta.rojo,
  );
  final redondeado = RoundedRectangleBorder(borderRadius: BorderRadius.circular(12));
  final bordeCampo = OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Paleta.borde));
  return ThemeData(
    useMaterial3: true,
    colorScheme: esquema,
    scaffoldBackgroundColor: Paleta.fondo,
    splashFactory: InkSparkle.splashFactory,
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: Paleta.texto,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: .5,
      shadowColor: Paleta.borde,
      centerTitle: false,
      systemOverlayStyle: SystemUiOverlayStyle.dark,
      titleTextStyle: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: Paleta.texto),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: Paleta.borde),
      ),
    ),
    dividerTheme: const DividerThemeData(color: Paleta.borde, space: 1, thickness: 1),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size.fromHeight(52),
        shape: redondeado,
        textStyle: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w600, letterSpacing: .1),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(50),
        shape: redondeado,
        foregroundColor: Paleta.texto,
        side: const BorderSide(color: Paleta.borde),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 44),
        textStyle: const TextStyle(fontWeight: FontWeight.w600),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: const Color(0xFFF8FAFC),
      border: bordeCampo,
      enabledBorder: bordeCampo,
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: Paleta.azul, width: 1.6)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
    ),
    bottomSheetTheme: const BottomSheetThemeData(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      showDragHandle: true,
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
    }),
  );
}
