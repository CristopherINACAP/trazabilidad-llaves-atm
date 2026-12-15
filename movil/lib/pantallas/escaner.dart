import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../app/tema.dart';
import '../servicios/lector_zebra.dart';

/// Código obtenido en el escáner y cómo se obtuvo (parte de la huella del traspaso).
class LecturaCodigo {
  final String valor;
  /// 'camara', 'manual' (escrito) o 'pegado' (desde el portapapeles).
  final String metodo;

  const LecturaCodigo(this.valor, this.metodo);
}

/// Abre la cámara y devuelve el primer código leído (o el ingresado a mano).
Future<String?> escanear(BuildContext context, {required String titulo, required String ayuda, bool qr = false}) async =>
    (await escanearConMetodo(context, titulo: titulo, ayuda: ayuda, qr: qr))?.valor;

/// Igual que [escanear], pero informa si el código se leyó con la cámara, se escribió o se pegó.
/// Con [permitirManual] en falso solo se acepta la lectura con cámara.
Future<LecturaCodigo?> escanearConMetodo(BuildContext context,
    {required String titulo, required String ayuda, bool qr = false, bool permitirManual = true}) {
  return Navigator.push<LecturaCodigo>(
    context,
    MaterialPageRoute(
        builder: (_) => EscanerPantalla(titulo: titulo, ayuda: ayuda, qr: qr, permitirManual: permitirManual)),
  );
}

class EscanerPantalla extends StatefulWidget {
  final String titulo;
  final String ayuda;
  final bool qr;
  final bool permitirManual;

  const EscanerPantalla(
      {super.key, required this.titulo, required this.ayuda, this.qr = false, this.permitirManual = true});

  @override
  State<EscanerPantalla> createState() => _EscanerPantallaState();
}

class _EscanerPantallaState extends State<EscanerPantalla> with SingleTickerProviderStateMixin {
  late final MobileScannerController _camara = MobileScannerController(
    detectionSpeed: DetectionSpeed.noDuplicates,
    formats: widget.qr ? const [BarcodeFormat.qrCode] : const [],
  );
  late final AnimationController _linea =
      AnimationController(vsync: this, duration: const Duration(milliseconds: 1600))..repeat(reverse: true);
  bool _leido = false;
  bool _linterna = false;
  StreamSubscription<String>? _gatillo;

  @override
  void initState() {
    super.initState();
    // Lector integrado (Zebra): apretar el gatillo equivale a escanear con la cámara.
    _gatillo = LectorZebra.lecturas.listen((valor) {
      if (_leido || !mounted) return;
      _leido = true;
      HapticFeedback.mediumImpact();
      Navigator.pop(context, LecturaCodigo(valor, 'lector'));
    });
  }

  @override
  void dispose() {
    _gatillo?.cancel();
    _linea.dispose();
    _camara.dispose();
    super.dispose();
  }

  void _alDetectar(BarcodeCapture captura) {
    if (_leido) return;
    final valor = captura.barcodes.map((b) => b.rawValue).whereType<String>().where((v) => v.trim().isNotEmpty).firstOrNull;
    if (valor == null) return;
    _leido = true;
    HapticFeedback.mediumImpact();
    Navigator.pop(context, LecturaCodigo(valor.trim(), 'camara'));
  }

  Future<void> _manual() async {
    final ctrl = TextEditingController();
    String? pegado;
    final valor = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(widget.qr ? 'Ingresar código del QR' : 'Ingresar código del llavero'),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          textCapitalization: TextCapitalization.characters,
          decoration: InputDecoration(hintText: widget.qr ? 'Código del traspaso' : 'ej. ATM-CEN-001'),
          onSubmitted: (v) => Navigator.pop(ctx, v),
        ),
        actions: [
          TextButton.icon(
            onPressed: () async {
              final datos = await Clipboard.getData(Clipboard.kTextPlain);
              if (datos?.text != null) {
                pegado = datos!.text!.trim();
                ctrl.text = pegado!;
              }
            },
            icon: const Icon(Icons.content_paste_rounded, size: 18),
            label: const Text('Pegar'),
          ),
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancelar')),
          TextButton(onPressed: () => Navigator.pop(ctx, ctrl.text), child: const Text('Aceptar')),
        ],
      ),
    );
    if (valor != null && valor.trim().isNotEmpty && mounted) {
      final texto = valor.trim();
      Navigator.pop(context, LecturaCodigo(texto, texto == pegado ? 'pegado' : 'manual'));
    }
  }

  @override
  Widget build(BuildContext context) {
    final ancho = MediaQuery.of(context).size.width * .74;
    final alto = widget.qr ? ancho : ancho * .62;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        titleTextStyle: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600, color: Colors.white),
        systemOverlayStyle: SystemUiOverlayStyle.light,
        title: Text(widget.titulo),
        actions: [
          IconButton(
            tooltip: 'Linterna',
            onPressed: () {
              _camara.toggleTorch();
              setState(() => _linterna = !_linterna);
            },
            icon: Icon(_linterna ? Icons.flashlight_on : Icons.flashlight_off),
          ),
        ],
      ),
      body: Stack(fit: StackFit.expand, children: [
        MobileScanner(
          controller: _camara,
          onDetect: _alDetectar,
          errorBuilder: (context, error) => Center(
            child: Padding(
              padding: const EdgeInsets.all(32),
              child: Text(
                error.errorCode == MobileScannerErrorCode.permissionDenied
                    ? 'Se necesita permiso de cámara para escanear. Habilítelo en los ajustes del teléfono o ingrese el código manualmente.'
                    : 'No se pudo abrir la cámara. Ingrese el código manualmente.',
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white),
              ),
            ),
          ),
        ),
        // Oscurece fuera del marco
        ColorFiltered(
          colorFilter: const ColorFilter.mode(Colors.black54, BlendMode.srcOut),
          child: Stack(children: [
            Container(decoration: const BoxDecoration(color: Colors.transparent, backgroundBlendMode: BlendMode.dstOut)),
            Center(
              child: Container(
                width: ancho,
                height: alto,
                decoration: BoxDecoration(color: Colors.black, borderRadius: BorderRadius.circular(22)),
              ),
            ),
          ]),
        ),
        Center(
          child: SizedBox(
            width: ancho,
            height: alto,
            child: Stack(children: [
              Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(22),
                  border: Border.all(color: widget.qr ? Paleta.ambar : Paleta.azulClaro, width: 3),
                ),
              ),
              AnimatedBuilder(
                animation: _linea,
                builder: (_, __) => Positioned(
                  top: 12 + (alto - 24) * _linea.value,
                  left: 14,
                  right: 14,
                  child: Container(
                    height: 3,
                    decoration: BoxDecoration(
                      color: (widget.qr ? Paleta.ambar : Paleta.azulClaro),
                      boxShadow: [BoxShadow(color: (widget.qr ? Paleta.ambar : Paleta.azulClaro).withValues(alpha: .8), blurRadius: 12)],
                    ),
                  ),
                ),
              ),
            ]),
          ),
        ),
        Positioned(
          left: 24,
          right: 24,
          bottom: 40,
          child: Column(children: [
            Text(widget.ayuda,
                textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w500)),
            if (LectorZebra.disponible)
              const Padding(
                padding: EdgeInsets.only(top: 6),
                child: Text('o apriete el gatillo del lector',
                    textAlign: TextAlign.center, style: TextStyle(color: Colors.white70, fontSize: 13)),
              ),
            const SizedBox(height: 18),
            if (widget.permitirManual) ...[
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  foregroundColor: Colors.white,
                  side: const BorderSide(color: Colors.white54),
                  minimumSize: const Size(220, 48),
                ),
                onPressed: _manual,
                icon: const Icon(Icons.keyboard_alt_outlined),
                label: const Text('Ingresar manualmente'),
              ),
              if (widget.qr)
                const Padding(
                  padding: EdgeInsets.only(top: 10),
                  child: Text('Un código escrito o pegado queda marcado para revisión del supervisor.',
                      textAlign: TextAlign.center, style: TextStyle(color: Colors.white70, fontSize: 12.5)),
                ),
            ] else
              const Text('Por seguridad, el QR solo puede leerse con la cámara.',
                  textAlign: TextAlign.center, style: TextStyle(color: Colors.white70, fontSize: 13)),
          ]),
        ),
      ]),
    );
  }
}
