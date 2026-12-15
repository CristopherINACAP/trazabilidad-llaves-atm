import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../servicios/api.dart';
import '../servicios/ubicacion.dart';
import '../widgets/comunes.dart';
import 'escaner.dart';

/// Receptor: escanea el QR, revisa el traspaso y confirma con su ubicación GPS.
class TraspasoRecibirPantalla extends StatefulWidget {
  /// Código del QR ya leído (p. ej. con el gatillo del lector Zebra desde el inicio): no se abre la cámara.
  final LecturaCodigo? lecturaInicial;

  const TraspasoRecibirPantalla({super.key, this.lecturaInicial});

  @override
  State<TraspasoRecibirPantalla> createState() => _TraspasoRecibirPantallaState();
}

class _TraspasoRecibirPantallaState extends State<TraspasoRecibirPantalla> {
  String? _token;
  /// Cómo se obtuvo el código: 'camara', 'manual' o 'pegado' (se envía como parte de la huella).
  String _metodo = 'camara';
  Traspaso? _traspaso;
  String? _error;
  bool _cargando = false;
  ResultadoConfirmacion? _resultado;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _escanear(widget.lecturaInicial));
  }

  Future<void> _escanear([LecturaCodigo? yaLeida]) async {
    final lectura = yaLeida ?? await escanearConMetodo(context,
        titulo: 'Recibir llaveros',
        ayuda: 'Escanee el QR que muestra el otro vigilante',
        qr: true,
        permitirManual: Estado.leer(context).config.permitirCodigoManual);
    if (!mounted) return;
    if (lectura == null) {
      if (_traspaso == null) Navigator.pop(context);
      return;
    }
    final token = lectura.valor;
    setState(() {
      _token = token;
      _metodo = lectura.metodo;
      _cargando = true;
      _error = null;
      _traspaso = null;
    });
    final estado = Estado.leer(context);
    try {
      final t = await estado.api.consultarTraspaso(token);
      if (mounted) setState(() => _traspaso = t);
    } on ApiError catch (e) {
      estado.manejarError(e);
      if (mounted) setState(() => _error = e.mensaje);
    } finally {
      if (mounted) setState(() => _cargando = false);
    }
  }

  Future<void> _confirmar() async {
    final estado = Estado.leer(context);
    final texto = ValueNotifier<String>('Buscando señal GPS…');
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => PopScope(
        canPop: false,
        child: Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          child: Padding(
            padding: const EdgeInsets.all(26),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const SizedBox(width: 56, height: 56, child: CircularProgressIndicator(strokeWidth: 4, color: Paleta.ambar)),
              const SizedBox(height: 18),
              const Text('Validando geocerca', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              ValueListenableBuilder(
                valueListenable: texto,
                builder: (_, v, __) => Text(v, textAlign: TextAlign.center, style: const TextStyle(color: Paleta.gris)),
              ),
            ]),
          ),
        ),
      ),
    );
    try {
      final gps = await Ubicacion.leer(
        precisionObjetivo: estado.config.precisionMaxima * .6,
        alProgresar: (p) => texto.value = 'Precisión actual: ±${p.toStringAsFixed(0)} m',
      );
      texto.value = 'Confirmando con el servidor…';
      final r = await estado.api.confirmarTraspaso(_token!, gps, _metodo);
      if (!mounted) return;
      Navigator.of(context, rootNavigator: true).pop();
      setState(() => _resultado = r);
    } on UbicacionError catch (e) {
      if (!mounted) return;
      Navigator.of(context, rootNavigator: true).pop();
      mostrarError(context, e.mensaje);
      if (e.abrirAjustes) Ubicacion.abrirAjustes();
    } catch (e) {
      if (!mounted) return;
      Navigator.of(context, rootNavigator: true).pop();
      mostrarError(context, e);
    } finally {
      texto.dispose();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Recibir llaveros')),
      body: AnimatedSwitcher(
        duration: const Duration(milliseconds: 350),
        child: _resultado != null
            ? _vistaResultado(_resultado!)
            : _cargando
                ? const Center(key: ValueKey('c'), child: CircularProgressIndicator())
                : _error != null
                    ? _vistaError()
                    : _traspaso != null
                        ? _vistaTraspaso(_traspaso!)
                        : const SizedBox.shrink(),
      ),
    );
  }

  Widget _vistaError() => Padding(
        key: const ValueKey('e'),
        padding: const EdgeInsets.all(28),
        child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Icon(Icons.qr_code_2, size: 90, color: Paleta.rojo),
          const SizedBox(height: 16),
          const Text('No se pudo leer el traspaso', textAlign: TextAlign.center, style: TextStyle(fontSize: 21, fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: Paleta.gris, fontSize: 15)),
          const SizedBox(height: 28),
          FilledButton.icon(onPressed: _escanear, icon: const Icon(Icons.qr_code_scanner), label: const Text('Escanear de nuevo')),
          const SizedBox(height: 8),
          OutlinedButton(onPressed: () => Navigator.pop(context), child: const Text('Volver')),
        ]),
      );

  Widget _vistaTraspaso(Traspaso t) => ListView(key: const ValueKey('t'), padding: EdgeInsets.zero, children: [
        const Cabecera(
          icono: Icons.move_down_rounded,
          titulo: 'Recepción de llaveros',
          subtitulo: 'Revise los llaveros antes de confirmar.',
          color: Paleta.ambar,
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Card(
              child: ListTile(
                contentPadding: const EdgeInsets.all(14),
                leading: Avatar(t.emisor, color: Paleta.turquesa, tam: 46),
                title: const Text('Entrega', style: TextStyle(color: Paleta.gris, fontSize: 13)),
                subtitle: Text(t.emisor.nombre, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: Paleta.texto)),
              ),
            ),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Llaveros (${t.llaveros.length})', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                  const SizedBox(height: 10),
                  for (final l in t.llaveros)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Row(children: [
                        const IconoColor(Icons.key_rounded, Paleta.violeta, tam: 38),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            CodigoLlavero(l.codigo, tam: 15),
                            Text(l.descripcion ?? '', style: const TextStyle(color: Paleta.gris, fontSize: 13)),
                          ]),
                        ),
                      ]),
                    ),
                ]),
              ),
            ),
            const SizedBox(height: 14),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(color: Paleta.azul.withValues(alpha: .07), borderRadius: BorderRadius.circular(14)),
              child: Row(children: [
                const Icon(Icons.my_location, color: Paleta.azul),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'Al confirmar se registra su ubicación. Debe estar a menos de '
                    '${Estado.de(context).config.radioGeocerca.toStringAsFixed(0)} m de quien entrega.',
                    style: const TextStyle(fontSize: 13),
                  ),
                ),
              ]),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Paleta.ambar),
              onPressed: _confirmar,
              icon: const Icon(Icons.how_to_reg_rounded),
              label: const Text('Confirmar recepción'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
          ]),
        ),
      ]);

  Widget _vistaResultado(ResultadoConfirmacion r) {
    final color = r.aceptado ? Paleta.verde : Paleta.rojo;
    return Padding(
      key: const ValueKey('r'),
      padding: const EdgeInsets.all(28),
      child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        TweenAnimationBuilder<double>(
          tween: Tween(begin: .8, end: 1),
          duration: const Duration(milliseconds: 320),
          curve: Curves.easeOutCubic,
          builder: (_, v, child) => Transform.scale(scale: v, child: child),
          child: Center(
            child: Container(
              width: 130,
              height: 130,
              decoration: BoxDecoration(shape: BoxShape.circle, color: color.withValues(alpha: .12)),
              child: Icon(r.aceptado ? Icons.verified_rounded : Icons.wrong_location_rounded, color: color, size: 80),
            ),
          ),
        ),
        const SizedBox(height: 24),
        Text(r.aceptado ? 'Llaveros recibidos' : 'Traspaso rechazado',
            textAlign: TextAlign.center, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
        const SizedBox(height: 10),
        Text(
          r.aceptado
              ? 'Ahora es responsable de ${r.traspaso.llaveros.length} llavero(s). Distancia validada: ${r.distancia.toStringAsFixed(0)} m.'
              : '${r.mensaje} Acérquese a quien entrega y pídale generar un nuevo QR.',
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 16, color: Paleta.gris),
        ),
        const SizedBox(height: 34),
        FilledButton(
          style: FilledButton.styleFrom(backgroundColor: color),
          onPressed: () => Navigator.pop(context),
          child: const Text('Volver al inicio'),
        ),
      ]),
    );
  }
}
