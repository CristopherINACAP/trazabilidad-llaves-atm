import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../servicios/ubicacion.dart';
import '../widgets/comunes.dart';

/// Paso 1 del emisor: el traspaso programado por tesorería (llaveros y receptor fijos), ubicación y QR.
class TraspasoEmitirPantalla extends StatefulWidget {
  final OrdenTraspaso orden;

  const TraspasoEmitirPantalla({super.key, required this.orden});

  @override
  State<TraspasoEmitirPantalla> createState() => _TraspasoEmitirPantallaState();
}

class _TraspasoEmitirPantallaState extends State<TraspasoEmitirPantalla> {
  Future<void> _generar() async {
    final estado = Estado.leer(context);
    final orden = widget.orden;
    final precisionLabel = ValueNotifier<String>('Buscando señal GPS…');
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (_) => _DialogoGps(precisionLabel),
    );
    try {
      final gps = await Ubicacion.leer(
        precisionObjetivo: estado.config.precisionMaxima * .6,
        alProgresar: (p) => precisionLabel.value = 'Precisión actual: ±${p.toStringAsFixed(0)} m',
      );
      precisionLabel.value = 'Generando código QR…';
      final traspaso = await estado.api.crearTraspaso(
          orden.llaveros.map((l) => l.codigo).toList(), orden.destino.id, gps, idOrden: orden.id);
      if (!mounted) return;
      Navigator.of(context, rootNavigator: true).pop();
      // Se espera a que termine todo el traspaso (confirmado, rechazado, expirado o cancelado)
      // antes de volver: así la pantalla anterior recarga la custodia ya actualizada.
      await Navigator.push(context, MaterialPageRoute(builder: (_) => TraspasoQrPantalla(traspaso: traspaso)));
      if (mounted) Navigator.pop(context);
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
      precisionLabel.dispose();
    }
  }

  @override
  Widget build(BuildContext context) {
    final orden = widget.orden;
    return Scaffold(
      appBar: AppBar(title: const Text('Entregar llaveros')),
      body: ListView(padding: EdgeInsets.zero, children: [
        const Cabecera(
          icono: Icons.qr_code_2,
          titulo: 'Traspaso programado',
          subtitulo: 'Tesorería indicó qué entregar y a quién. El receptor debe estar a su lado para escanear el QR.',
          color: Paleta.turquesa,
        ),
        _Paso(numero: 1, titulo: 'Llaveros a entregar (${orden.llaveros.length})', listo: true),
        ...orden.llaveros.map((l) => Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Card(
                child: ListTile(
                  leading: const IconoColor(Icons.key_rounded, Paleta.turquesa, tam: 38),
                  title: CodigoLlavero(l.codigo, tam: 15),
                  subtitle: Text(l.descripcion ?? '', maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
              ),
            )),
        _Paso(numero: 2, titulo: 'Vigilante que recibe', listo: true),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Card(
            child: ListTile(
              leading: Avatar(orden.destino, color: Paleta.turquesa),
              title: Text(orden.destino.nombre, style: const TextStyle(fontWeight: FontWeight.w600)),
              subtitle: Text('Programado por ${orden.tesorero?.nombre ?? 'tesorería'} · vence ${formatoHora.format(orden.venceEn)}'),
            ),
          ),
        ),
        if ((orden.observacion ?? '').isNotEmpty)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 0),
            child: Row(children: [
              const Icon(Icons.info_outline, size: 16, color: Paleta.gris),
              const SizedBox(width: 6),
              Expanded(child: Text(orden.observacion!, style: const TextStyle(color: Paleta.gris, fontSize: 13))),
            ]),
          ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
          child: Column(children: [
            Row(children: [
              const Icon(Icons.my_location, size: 16, color: Paleta.gris),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  'Se registrará su ubicación GPS. Ambos deben estar a menos de '
                  '${Estado.de(context).config.radioGeocerca.toStringAsFixed(0)} m.',
                  style: const TextStyle(color: Paleta.gris, fontSize: 12.5),
                ),
              ),
            ]),
            const SizedBox(height: 14),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Paleta.turquesa),
              onPressed: _generar,
              icon: const Icon(Icons.qr_code_2),
              label: Text(orden.llaveros.length > 1 ? 'Generar QR (${orden.llaveros.length} llaveros)' : 'Generar QR'),
            ),
          ]),
        ),
      ]),
    );
  }
}

class _Paso extends StatelessWidget {
  final int numero;
  final String titulo;
  final bool listo;

  const _Paso({required this.numero, required this.titulo, required this.listo});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 18, 16, 10),
        child: Row(children: [
          AnimatedContainer(
            duration: const Duration(milliseconds: 250),
            width: 28,
            height: 28,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: listo ? Paleta.turquesa : Paleta.borde, shape: BoxShape.circle),
            child: listo
                ? const Icon(Icons.check, color: Colors.white, size: 17)
                : Text('$numero', style: const TextStyle(fontWeight: FontWeight.w700, color: Paleta.gris)),
          ),
          const SizedBox(width: 10),
          Text(titulo, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
        ]),
      );
}

class _DialogoGps extends StatelessWidget {
  final ValueNotifier<String> texto;

  const _DialogoGps(this.texto);

  @override
  Widget build(BuildContext context) => PopScope(
        canPop: false,
        child: Dialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          child: Padding(
            padding: const EdgeInsets.all(26),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const SizedBox(width: 56, height: 56, child: CircularProgressIndicator(strokeWidth: 4, color: Paleta.turquesa)),
              const SizedBox(height: 18),
              const Text('Obteniendo ubicación', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              ValueListenableBuilder(
                valueListenable: texto,
                builder: (_, v, __) => Text(v, textAlign: TextAlign.center, style: const TextStyle(color: Paleta.gris)),
              ),
            ]),
          ),
        ),
      );
}

/// Paso 2 del emisor: muestra el QR, la cuenta regresiva y espera la confirmación del receptor.
class TraspasoQrPantalla extends StatefulWidget {
  final Traspaso traspaso;

  const TraspasoQrPantalla({super.key, required this.traspaso});

  @override
  State<TraspasoQrPantalla> createState() => _TraspasoQrPantallaState();
}

class _TraspasoQrPantallaState extends State<TraspasoQrPantalla> {
  late Traspaso _t = widget.traspaso;
  Timer? _reloj;
  Timer? _sondeo;
  Duration _resta = Duration.zero;

  @override
  void initState() {
    super.initState();
    _tic();
    _reloj = Timer.periodic(const Duration(seconds: 1), (_) => _tic());
    _sondeo = Timer.periodic(const Duration(seconds: 3), (_) => _consultar());
  }

  @override
  void dispose() {
    _reloj?.cancel();
    _sondeo?.cancel();
    super.dispose();
  }

  void _tic() {
    final r = _t.expiraEn.difference(DateTime.now());
    setState(() => _resta = r.isNegative ? Duration.zero : r);
    if (r.isNegative && _t.estado == 'pendiente') _consultar();
  }

  Future<void> _consultar() async {
    if (_t.estado != 'pendiente') return;
    try {
      final nuevo = await Estado.leer(context).api.estadoTraspaso(_t.id);
      if (!mounted) return;
      setState(() => _t = Traspaso(
            id: nuevo.id,
            estado: nuevo.estado,
            emisor: nuevo.emisor,
            receptor: nuevo.receptor,
            fechaSolicitud: nuevo.fechaSolicitud,
            fechaConfirmacion: nuevo.fechaConfirmacion,
            expiraEn: nuevo.expiraEn,
            distanciaMetros: nuevo.distanciaMetros,
            observacion: nuevo.observacion,
            llaveros: nuevo.llaveros,
            token: widget.traspaso.token,
          ));
      if (nuevo.estado != 'pendiente') {
        _reloj?.cancel();
        _sondeo?.cancel();
      }
    } catch (_) {
      // se reintenta en el próximo ciclo
    }
  }

  Future<void> _cancelar() async {
    try {
      await conCarga(context, 'Cancelando…', () => Estado.leer(context).api.cancelarTraspaso(_t.id));
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) mostrarError(context, e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pendiente = _t.estado == 'pendiente';
    return PopScope(
      canPop: !pendiente,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) mostrarError(context, 'Cancele el traspaso o espere la confirmación antes de salir.');
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('Código de traspaso'), automaticallyImplyLeading: !pendiente),
        body: AnimatedSwitcher(
          duration: const Duration(milliseconds: 400),
          child: pendiente ? _vistaQr() : _vistaResultado(),
        ),
      ),
    );
  }

  Widget _vistaQr() {
    final total = _t.expiraEn.difference(_t.fechaSolicitud).inSeconds.clamp(1, 3600);
    final fraccion = _resta.inSeconds / total;
    final urgente = _resta.inSeconds <= 30;
    return ListView(key: const ValueKey('qr'), padding: const EdgeInsets.all(20), children: [
      Row(children: [
        Avatar(_t.receptor, color: Paleta.turquesa, tam: 44),
        const SizedBox(width: 12),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('Entregar a', style: TextStyle(color: Paleta.gris, fontSize: 13)),
            Text(_t.receptor.nombre, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
          ]),
        ),
        const Etiqueta('Esperando', Paleta.ambar, pulso: true),
      ]),
      const SizedBox(height: 22),
      Center(
        child: Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(26),
            border: Border.all(color: Paleta.borde, width: 1.5),
          ),
          child: QrImageView(
            data: _t.token ?? '',
            size: MediaQuery.of(context).size.width * .62,
            eyeStyle: const QrEyeStyle(eyeShape: QrEyeShape.square, color: Paleta.marino),
            dataModuleStyle: const QrDataModuleStyle(dataModuleShape: QrDataModuleShape.square, color: Paleta.marino),
          ),
        ),
      ),
      const SizedBox(height: 10),
      Center(
        child: TextButton.icon(
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: _t.token ?? ''));
            if (mounted) mostrarExito(context, 'Código copiado. El receptor puede pegarlo en "Ingresar manualmente".');
          },
          icon: const Icon(Icons.copy_rounded, size: 18),
          label: const Text('Copiar código (si no se puede escanear)'),
        ),
      ),
      const SizedBox(height: 12),
      Row(children: [
        Icon(Icons.timer_outlined, color: urgente ? Paleta.rojo : Paleta.gris),
        const SizedBox(width: 6),
        Text('Vence en ${_resta.inMinutes}:${(_resta.inSeconds % 60).toString().padLeft(2, '0')}',
            style: TextStyle(fontWeight: FontWeight.w700, color: urgente ? Paleta.rojo : Paleta.texto)),
      ]),
      const SizedBox(height: 8),
      ClipRRect(
        borderRadius: BorderRadius.circular(9),
        child: LinearProgressIndicator(
          value: fraccion,
          minHeight: 8,
          backgroundColor: Paleta.borde,
          color: urgente ? Paleta.rojo : Paleta.turquesa,
        ),
      ),
      const SizedBox(height: 18),
      Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${_t.llaveros.length} llavero(s)', style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            for (final l in _t.llaveros)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(children: [
                  const Icon(Icons.key_rounded, size: 16, color: Paleta.violeta),
                  const SizedBox(width: 8),
                  CodigoLlavero(l.codigo, tam: 14),
                ]),
              ),
          ]),
        ),
      ),
      const SizedBox(height: 10),
      const Text('Pida al receptor que abra "Recibir" en su app y escanee este código.',
          textAlign: TextAlign.center, style: TextStyle(color: Paleta.gris)),
      const SizedBox(height: 18),
      OutlinedButton.icon(
        style: OutlinedButton.styleFrom(foregroundColor: Paleta.rojo),
        onPressed: _cancelar,
        icon: const Icon(Icons.close),
        label: const Text('Cancelar traspaso'),
      ),
    ]);
  }

  Widget _vistaResultado() {
    final (color, icono, titulo, texto) = switch (_t.estado) {
      'confirmado' => (
          Paleta.verde,
          Icons.verified_rounded,
          'Traspaso confirmado',
          '${_t.receptor.nombre} recibió ${_t.llaveros.length} llavero(s)'
              '${_t.distanciaMetros != null ? ' a ${_t.distanciaMetros!.toStringAsFixed(0)} m' : ''}.'
        ),
      'rechazado' => (Paleta.rojo, Icons.wrong_location_rounded, 'Traspaso rechazado',
          _t.observacion ?? 'El receptor estaba fuera de la geocerca.'),
      _ => (Paleta.gris, Icons.timer_off_outlined, 'Traspaso no realizado',
          _t.observacion ?? 'El código expiró o fue cancelado.'),
    };
    return Padding(
      key: const ValueKey('resultado'),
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
              child: Icon(icono, color: color, size: 80),
            ),
          ),
        ),
        const SizedBox(height: 24),
        Text(titulo, textAlign: TextAlign.center, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800)),
        const SizedBox(height: 10),
        Text(texto, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16, color: Paleta.gris)),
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
