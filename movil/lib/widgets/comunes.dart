import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../servicios/api.dart';

final formatoHora = DateFormat('HH:mm', 'es');
final formatoFechaHora = DateFormat("d MMM, HH:mm", 'es');
final formatoFechaLarga = DateFormat("EEEE d 'de' MMMM", 'es');

String haceCuanto(DateTime t) {
  final d = DateTime.now().difference(t);
  if (d.inMinutes < 1) return 'recién';
  if (d.inMinutes < 60) return 'hace ${d.inMinutes} min';
  if (d.inHours < 24) return 'hace ${d.inHours} h ${d.inMinutes % 60} min';
  return 'hace ${d.inDays} d';
}

/// Muestra un mensaje de error (y cierra sesión si el token ya no es válido).
void mostrarError(BuildContext context, Object e) {
  Estado.leer(context).manejarError(e);
  final texto = e is ApiError ? e.mensaje : e.toString();
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      backgroundColor: Paleta.rojo,
      content: Row(children: [
        const Icon(Icons.error_outline, color: Colors.white),
        const SizedBox(width: 10),
        Expanded(child: Text(texto)),
      ]),
    ));
}

void mostrarExito(BuildContext context, String texto) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      backgroundColor: Paleta.verde,
      content: Row(children: [
        const Icon(Icons.check_circle, color: Colors.white),
        const SizedBox(width: 10),
        Expanded(child: Text(texto)),
      ]),
    ));
}

class Avatar extends StatelessWidget {
  final Usuario? usuario;
  final double tam;
  final Color color;

  const Avatar(this.usuario, {super.key, this.tam = 40, this.color = Paleta.azul});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: tam,
      height: tam,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: color.withValues(alpha: .12),
        border: Border.all(color: color.withValues(alpha: .25)),
      ),
      child: usuario == null
          ? Icon(Icons.apartment, size: tam * .5, color: color)
          : Text(usuario!.iniciales,
              style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: tam * .36)),
    );
  }
}

class IconoColor extends StatelessWidget {
  final IconData icono;
  final Color color;
  final double tam;

  const IconoColor(this.icono, this.color, {super.key, this.tam = 44});

  @override
  Widget build(BuildContext context) => Container(
        width: tam,
        height: tam,
        decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(tam * .3)),
        child: Icon(icono, color: color, size: tam * .52),
      );
}

class Etiqueta extends StatelessWidget {
  final String texto;
  final Color color;
  final bool pulso;

  const Etiqueta(this.texto, this.color, {super.key, this.pulso = false});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
          color: color.withValues(alpha: .1),
          borderRadius: BorderRadius.circular(99),
          border: Border.all(color: color.withValues(alpha: .25)),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 6, height: 6, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 6),
          Text(texto, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w600)),
        ]),
      );
}

class CodigoLlavero extends StatelessWidget {
  final String codigo;
  final double tam;
  final Color color;

  const CodigoLlavero(this.codigo, {super.key, this.tam = 16, this.color = Paleta.texto});

  @override
  Widget build(BuildContext context) => Text(codigo,
      style: TextStyle(fontFamily: 'monospace', fontWeight: FontWeight.w700, fontSize: tam, color: color, letterSpacing: .3));
}

/// Encabezado de título grande para las pantallas internas (continúa la barra superior blanca).
class Cabecera extends StatelessWidget {
  final IconData icono;
  final String titulo;
  final String subtitulo;
  final Color color;

  const Cabecera({super.key, required this.icono, required this.titulo, required this.subtitulo, this.color = Paleta.azul});

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(20, 6, 20, 20),
        decoration: const BoxDecoration(
          color: Colors.white,
          border: Border(bottom: BorderSide(color: Paleta.borde)),
        ),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Container(width: 28, height: 3, decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(2))),
              const SizedBox(height: 10),
              Semantics(
                header: true,
                child: Text(titulo,
                    style: const TextStyle(color: Paleta.texto, fontSize: 22, fontWeight: FontWeight.w800, letterSpacing: -.3)),
              ),
              const SizedBox(height: 4),
              Text(subtitulo, style: const TextStyle(color: Paleta.gris, fontSize: 13.5, height: 1.35)),
            ]),
          ),
          const SizedBox(width: 14),
          IconoColor(icono, color, tam: 48),
        ]),
      );
}

/// Título de sección con contador y acción opcional.
class TituloSeccion extends StatelessWidget {
  final String texto;
  final int? contador;
  final String? accion;
  final VoidCallback? onAccion;

  const TituloSeccion(this.texto, {super.key, this.contador, this.accion, this.onAccion});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 22, 12, 10),
        child: Row(children: [
          Text(texto.toUpperCase(),
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.1, color: Paleta.gris)),
          if (contador != null) ...[
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 1),
              decoration: BoxDecoration(color: Paleta.marino, borderRadius: BorderRadius.circular(99)),
              child: Text('$contador', style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.w700)),
            ),
          ],
          const Spacer(),
          if (accion != null) TextButton(onPressed: onAccion, child: Text(accion!)),
        ]),
      );
}

class Vacio extends StatelessWidget {
  final IconData icono;
  final String texto;

  const Vacio(this.icono, this.texto, {super.key});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 48, horizontal: 24),
        child: Column(children: [
          Icon(icono, size: 56, color: const Color(0xFFCBD5E1)),
          const SizedBox(height: 12),
          Text(texto, textAlign: TextAlign.center, style: const TextStyle(color: Paleta.gris, fontSize: 15)),
        ]),
      );
}

/// Diálogo de resultado (éxito / advertencia / error) con ícono animado.
Future<void> dialogoResultado(BuildContext context,
    {required bool exito, required String titulo, required String mensaje, Color? color, IconData? icono}) {
  final c = color ?? (exito ? Paleta.verde : Paleta.rojo);
  return showDialog(
    context: context,
    builder: (ctx) => Dialog(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 28, 24, 20),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          TweenAnimationBuilder<double>(
            tween: Tween(begin: .85, end: 1),
            duration: const Duration(milliseconds: 260),
            curve: Curves.easeOutCubic,
            builder: (_, v, child) => Transform.scale(scale: v, child: child),
            child: Container(
              width: 72,
              height: 72,
              decoration: BoxDecoration(shape: BoxShape.circle, color: c.withValues(alpha: .1)),
              child: Icon(icono ?? (exito ? Icons.check_circle_rounded : Icons.cancel_rounded), color: c, size: 44),
            ),
          ),
          const SizedBox(height: 16),
          Text(titulo, textAlign: TextAlign.center, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          Text(mensaje, textAlign: TextAlign.center, style: const TextStyle(color: Paleta.gris, fontSize: 15)),
          const SizedBox(height: 20),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: c),
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Entendido'),
          ),
        ]),
      ),
    ),
  );
}

/// Ejecuta una acción mostrando un indicador modal de carga.
Future<T?> conCarga<T>(BuildContext context, String texto, Future<T> Function() accion) async {
  showDialog(
    context: context,
    barrierDismissible: false,
    builder: (_) => PopScope(
      canPop: false,
      child: Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Row(children: [
            const SizedBox(width: 28, height: 28, child: CircularProgressIndicator(strokeWidth: 3)),
            const SizedBox(width: 18),
            Expanded(child: Text(texto, style: const TextStyle(fontSize: 15))),
          ]),
        ),
      ),
    ),
  );
  try {
    return await accion();
  } finally {
    if (context.mounted) Navigator.of(context, rootNavigator: true).pop();
  }
}
