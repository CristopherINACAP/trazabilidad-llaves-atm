import 'dart:async';

import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../widgets/comunes.dart';
import 'llavero_acciones.dart';

class MisLlaverosPantalla extends StatefulWidget {
  /// Si es verdadero, la pantalla se presenta orientada a devolver.
  final bool modoDevolver;

  const MisLlaverosPantalla({super.key, this.modoDevolver = false});

  @override
  State<MisLlaverosPantalla> createState() => _MisLlaverosPantallaState();
}

/// Llavero que el tesorero recibió mientras esta pantalla estaba abierta.
class _Devuelto {
  final Llavero llavero;
  final DateTime hora;

  _Devuelto(this.llavero, this.hora);
}

class _MisLlaverosPantallaState extends State<MisLlaverosPantalla> with WidgetsBindingObserver {
  List<Custodia>? _lista;
  final List<_Devuelto> _devueltos = [];
  Timer? _sondeo;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _cargar();
  }

  @override
  void dispose() {
    _sondeo?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Al volver a la app se consulta de inmediato (el tesorero pudo aprobar mientras tanto).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted) _cargar(silencioso: true);
  }

  /// Mientras haya devoluciones esperando al tesorero, se consulta cada 8 s.
  void _ajustarSondeo() {
    final esperar = _lista?.any((c) => c.devolucionPendiente) ?? false;
    if (esperar && _sondeo == null) {
      _sondeo = Timer.periodic(const Duration(seconds: 8), (_) {
        if (mounted && (ModalRoute.of(context)?.isCurrent ?? false)) _cargar(silencioso: true);
      });
    } else if (!esperar) {
      _sondeo?.cancel();
      _sondeo = null;
    }
  }

  Future<void> _cargar({bool silencioso = false}) async {
    try {
      final nueva = await Estado.leer(context).api.misLlaveros();
      if (!mounted) return;
      final anteriores = {for (final c in _lista ?? <Custodia>[]) c.llavero.codigo: c};
      final actuales = {for (final c in nueva) c.llavero.codigo: c};
      // Esperaban al tesorero y ya no están a su nombre: el tesorero los recibió.
      final recibidos = anteriores.values
          .where((c) => c.devolucionPendiente && !actuales.containsKey(c.llavero.codigo))
          .map((c) => c.llavero)
          .toList();
      // Esperaban al tesorero y siguen a su nombre sin solicitud: el tesorero indicó que no llegó.
      final noLlegaron = anteriores.values
          .where((c) => c.devolucionPendiente && (actuales[c.llavero.codigo]?.devolucionPendiente == false))
          .map((c) => c.llavero.codigo)
          .toList();
      setState(() {
        _lista = nueva;
        final ahora = DateTime.now();
        _devueltos.insertAll(0, recibidos.map((l) => _Devuelto(l, ahora)));
      });
      _ajustarSondeo();
      if (recibidos.isNotEmpty) {
        final codigos = recibidos.map((l) => l.codigo).join(', ');
        mostrarExito(context, 'Tesorería recibió $codigos. Ya no está a su nombre.');
      } else if (noLlegaron.isNotEmpty) {
        mostrarError(context,
            'Tesorería indicó que ${noLlegaron.join(', ')} no llegó. Sigue a su nombre: entréguelo o repórtelo.');
      }
    } catch (e) {
      if (!mounted) return;
      if (!silencioso) {
        setState(() => _lista ??= []);
        mostrarError(context, e);
      }
    }
  }

  Future<void> _cancelarDevolucion(Custodia c) async {
    try {
      await conCarga(context, 'Cancelando devolución…', () => Estado.leer(context).api.cancelarDevolucion(c.llavero.codigo));
      if (mounted) mostrarExito(context, 'Devolución cancelada. ${c.llavero.codigo} sigue en su custodia.');
    } catch (e) {
      if (mounted) mostrarError(context, e);
    }
    _cargar(silencioso: true);
  }

  Future<void> _cancelarTraspaso(Custodia c) async {
    try {
      await conCarga(context, 'Cancelando traspaso…', () => Estado.leer(context).api.cancelarTraspaso(c.idTraspasoPendiente!));
      if (mounted) mostrarExito(context, 'Traspaso cancelado. El llavero sigue en su custodia.');
    } catch (e) {
      if (mounted) mostrarError(context, e);
    }
    _cargar(silencioso: true);
  }

  @override
  Widget build(BuildContext context) {
    final lista = _lista;
    final esperando = lista?.where((c) => c.devolucionPendiente).length ?? 0;
    return Scaffold(
      appBar: AppBar(title: Text(widget.modoDevolver ? 'Devolver llaveros' : 'Mis llaveros')),
      body: RefreshIndicator(
        onRefresh: _cargar,
        child: ListView(padding: EdgeInsets.zero, children: [
          Cabecera(
            icono: widget.modoDevolver ? Icons.assignment_return_rounded : Icons.key_rounded,
            titulo: lista == null ? 'Cargando…' : '${lista.length} llavero${lista.length == 1 ? '' : 's'} en custodia',
            subtitulo: widget.modoDevolver
                ? 'Toque un llavero para devolverlo a tesorería.'
                : 'Usted es responsable de estos llaveros.',
            color: widget.modoDevolver ? Paleta.verde : Paleta.azul,
          ),
          if (esperando > 0) _AvisoEspera(esperando),
          if (_devueltos.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
              child: Column(children: [
                for (final d in _devueltos)
                  Padding(padding: const EdgeInsets.only(bottom: 10), child: _TarjetaDevuelto(d)),
              ]),
            ),
          if (lista == null)
            const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
          else if (lista.isEmpty)
            Vacio(Icons.key_off_outlined,
                _devueltos.isEmpty ? 'No tiene llaveros en custodia.' : 'Ya no tiene llaveros a su nombre.')
          else
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
              child: Column(children: [
                for (final c in lista)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: _TarjetaCustodia(
                      custodia: c,
                      modoDevolver: widget.modoDevolver,
                      onDevolver: () async {
                        if (await devolverLlavero(context, c.llavero)) _cargar(silencioso: true);
                      },
                      onCancelarTraspaso: () => _cancelarTraspaso(c),
                      onCancelarDevolucion: () => _cancelarDevolucion(c),
                      onExtravio: () async {
                        if (await reportarExtravio(context, c.llavero)) _cargar(silencioso: true);
                      },
                    ),
                  ),
              ]),
            ),
        ]),
      ),
    );
  }
}

/// Indica que la pantalla se actualiza sola mientras el tesorero no confirma.
class _AvisoEspera extends StatelessWidget {
  final int cantidad;

  const _AvisoEspera(this.cantidad);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 0),
        child: Container(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
          decoration: BoxDecoration(
            color: Paleta.verde.withValues(alpha: .07),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: Paleta.verde.withValues(alpha: .25)),
          ),
          child: Row(children: [
            const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2.2, color: Paleta.verde)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                '$cantidad devolución${cantidad == 1 ? '' : 'es'} esperando al tesorero. '
                'Esta pantalla se actualiza sola cuando confirme la recepción.',
                style: const TextStyle(fontSize: 13),
              ),
            ),
          ]),
        ),
      );
}

/// Llavero ya recibido por tesorería (deja constancia visible en la pantalla).
class _TarjetaDevuelto extends StatelessWidget {
  final _Devuelto d;

  const _TarjetaDevuelto(this.d);

  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: const Duration(milliseconds: 300),
        curve: Curves.easeOutCubic,
        builder: (_, v, child) => Opacity(opacity: v, child: child),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: Color.alphaBlend(Paleta.verde.withValues(alpha: .08), Colors.white),
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: Paleta.verde.withValues(alpha: .35)),
          ),
          child: Row(children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(color: Paleta.verde, borderRadius: BorderRadius.circular(12)),
              child: const Icon(Icons.check_rounded, color: Colors.white),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: CodigoLlavero(d.llavero.codigo, tam: 16)),
                  const Etiqueta('Devuelto', Paleta.verde),
                ]),
                const SizedBox(height: 3),
                Text('Tesorería confirmó la recepción a las ${formatoHora.format(d.hora)}. Ya no está a su nombre.',
                    style: const TextStyle(color: Paleta.gris, fontSize: 13)),
              ]),
            ),
          ]),
        ),
      );
}


class _TarjetaCustodia extends StatelessWidget {
  final Custodia custodia;
  final bool modoDevolver;
  final VoidCallback onDevolver;
  final VoidCallback onCancelarTraspaso;
  final VoidCallback onCancelarDevolucion;
  final VoidCallback onExtravio;

  const _TarjetaCustodia({
    required this.custodia,
    required this.modoDevolver,
    required this.onDevolver,
    required this.onCancelarTraspaso,
    required this.onCancelarDevolucion,
    required this.onExtravio,
  });

  @override
  Widget build(BuildContext context) {
    final l = custodia.llavero;
    final pendiente = custodia.idTraspasoPendiente != null;
    final porRecibir = custodia.devolucionPendiente;
    final (color, etiqueta, icono) = porRecibir
        ? (Paleta.verde, 'Esperando tesorero', Icons.hourglass_top_rounded)
        : pendiente
            ? (Paleta.ambar, 'En traspaso', Icons.qr_code_2_rounded)
            : (Paleta.azul, 'En custodia', Icons.key_rounded);
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: custodia.libre ? onDevolver : null,
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 14),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              IconoColor(icono, color, tam: 44),
              const SizedBox(width: 14),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Expanded(child: CodigoLlavero(l.codigo, tam: 16.5)),
                    Etiqueta(etiqueta, color),
                  ]),
                  const SizedBox(height: 3),
                  Text(l.descripcion ?? 'Sin descripción',
                      maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Paleta.gris, fontSize: 13.5)),
                  const SizedBox(height: 10),
                  Wrap(spacing: 16, runSpacing: 4, children: [
                    if (l.zona != null) _Meta(Icons.place_outlined, l.zona!),
                    _Meta(Icons.schedule_rounded, 'Desde ${formatoHora.format(custodia.desde)} · ${haceCuanto(custodia.desde)}'),
                  ]),
                ]),
              ),
            ]),
          ),
          if (porRecibir || pendiente)
            Container(
              margin: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              padding: const EdgeInsets.fromLTRB(12, 4, 4, 4),
              decoration: BoxDecoration(color: color.withValues(alpha: .07), borderRadius: BorderRadius.circular(10)),
              child: Row(children: [
                Expanded(
                  child: Text(
                    porRecibir
                        ? 'Devolución enviada. Entregue el llavero en tesorería para que el tesorero confirme.'
                        : 'Hay un QR de traspaso activo para este llavero.',
                    style: const TextStyle(fontSize: 12.5, color: Paleta.texto),
                  ),
                ),
                TextButton(
                  onPressed: porRecibir ? onCancelarDevolucion : onCancelarTraspaso,
                  child: Text(porRecibir ? 'Cancelar' : 'Cancelar traspaso'),
                ),
              ]),
            ),
          if (!pendiente) ...[
            const Divider(),
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 6, 12, 6),
              child: Row(children: [
                TextButton.icon(
                  style: TextButton.styleFrom(foregroundColor: Paleta.rojo),
                  onPressed: onExtravio,
                  icon: const Icon(Icons.report_outlined, size: 18),
                  label: const Text('Reportar extravío'),
                ),
                const Spacer(),
                if (custodia.libre)
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(0, 42),
                      padding: const EdgeInsets.symmetric(horizontal: 16),
                      backgroundColor: modoDevolver ? Paleta.verde : Paleta.marino,
                    ),
                    onPressed: onDevolver,
                    icon: const Icon(Icons.assignment_return_rounded, size: 18),
                    label: const Text('Devolver'),
                  ),
              ]),
            ),
          ],
        ]),
      ),
    );
  }
}

class _Meta extends StatelessWidget {
  final IconData icono;
  final String texto;

  const _Meta(this.icono, this.texto);

  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icono, size: 14, color: Paleta.gris),
        const SizedBox(width: 4),
        Text(texto, style: const TextStyle(fontSize: 12.5, color: Paleta.gris)),
      ]);
}
