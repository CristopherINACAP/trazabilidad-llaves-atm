import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../widgets/comunes.dart';

class HistorialPantalla extends StatefulWidget {
  const HistorialPantalla({super.key});

  @override
  State<HistorialPantalla> createState() => _HistorialPantallaState();
}

class _HistorialPantallaState extends State<HistorialPantalla> {
  List<Movimiento>? _movs;

  @override
  void initState() {
    super.initState();
    _cargar();
  }

  Future<void> _cargar() async {
    try {
      final m = await Estado.leer(context).api.movimientos();
      if (mounted) setState(() => _movs = m);
    } catch (e) {
      if (mounted) {
        setState(() => _movs = []);
        mostrarError(context, e);
      }
    }
  }

  (IconData, Color) _estilo(String tipo) => switch (tipo) {
        'inicio_custodia' => (Icons.download_rounded, Paleta.azul),
        'traspaso_confirmado' => (Icons.swap_horiz_rounded, Paleta.turquesa),
        'devolucion' => (Icons.assignment_return_rounded, Paleta.verde),
        'incidencia' => (Icons.report_rounded, Paleta.rojo),
        _ => (Icons.circle_outlined, Paleta.gris),
      };

  @override
  Widget build(BuildContext context) {
    final movs = _movs;
    return Scaffold(
      appBar: AppBar(title: const Text('Historial')),
      body: RefreshIndicator(
        onRefresh: _cargar,
        child: ListView(padding: EdgeInsets.zero, children: [
          const Cabecera(
            icono: Icons.history_rounded,
            titulo: 'Mis movimientos',
            subtitulo: 'Últimos 100 registros. El historial no se puede modificar.',
            color: Paleta.violeta,
          ),
          if (movs == null)
            const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
          else if (movs.isEmpty)
            const Vacio(Icons.inbox_outlined, 'Aún no tiene movimientos registrados.')
          else
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                for (var i = 0; i < movs.length; i++) ...[
                  if (i == 0 || !_mismoDia(movs[i].fecha, movs[i - 1].fecha)) _dia(movs[i].fecha, i == 0),
                  _fila(movs[i], i == movs.length - 1 || !_mismoDia(movs[i].fecha, movs[i + 1].fecha)),
                ],
              ]),
            ),
        ]),
      ),
    );
  }

  static bool _mismoDia(DateTime a, DateTime b) => a.year == b.year && a.month == b.month && a.day == b.day;

  Widget _dia(DateTime f, bool primero) {
    final hoy = DateTime.now();
    final ayer = hoy.subtract(const Duration(days: 1));
    final texto = _mismoDia(f, hoy)
        ? 'Hoy'
        : _mismoDia(f, ayer)
            ? 'Ayer'
            : formatoFechaLarga.format(f);
    return Padding(
      padding: EdgeInsets.only(top: primero ? 0 : 8, bottom: 12),
      child: Text(texto.toUpperCase(),
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.1, color: Paleta.gris)),
    );
  }

  Widget _fila(Movimiento m, bool ultimo) {
    final (icono, color) = _estilo(m.tipo);
    final desde = m.origen?.nombre ?? 'Tesorería';
    final hacia = m.destino?.nombre ?? (m.tipo == 'incidencia' ? 'Extraviado' : 'Tesorería');
    return IntrinsicHeight(
      child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Column(children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: color.withValues(alpha: .1),
              shape: BoxShape.circle,
              border: Border.all(color: color.withValues(alpha: .35)),
            ),
            child: Icon(icono, color: color, size: 18),
          ),
          if (!ultimo) Expanded(child: Container(width: 2, color: Paleta.borde)),
        ]),
        const SizedBox(width: 12),
        Expanded(
          child: Padding(
            padding: const EdgeInsets.only(bottom: 14),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Text(m.tipoEtiqueta, style: TextStyle(fontWeight: FontWeight.w700, color: color)),
                    const Spacer(),
                    Text(formatoHora.format(m.fecha),
                        style: const TextStyle(fontSize: 12.5, color: Paleta.gris, fontFeatures: [FontFeature.tabularFigures()])),
                  ]),
                  const SizedBox(height: 4),
                  CodigoLlavero(m.llavero.codigo, tam: 15),
                  const SizedBox(height: 4),
                  Text('$desde  →  $hacia', style: const TextStyle(fontSize: 13, color: Paleta.gris)),
                  if (m.resultado == 'con_observacion')
                    const Padding(padding: EdgeInsets.only(top: 6), child: Etiqueta('Con observación', Paleta.ambar)),
                ]),
              ),
            ),
          ),
        ),
      ]),
    );
  }
}
