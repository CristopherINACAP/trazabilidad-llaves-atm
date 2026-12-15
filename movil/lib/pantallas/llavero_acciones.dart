import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../widgets/comunes.dart';

/// Consulta un llavero escaneado y ofrece la acción que corresponde (retirar / devolver).
Future<void> consultarYActuar(BuildContext context, String codigo) async {
  final estado = Estado.leer(context);
  ConsultaLlavero? info;
  try {
    info = await conCarga(context, 'Buscando llavero $codigo…', () => estado.api.consultarLlavero(codigo));
  } catch (e) {
    if (context.mounted) mostrarError(context, e);
    return;
  }
  if (info == null || !context.mounted) return;
  final accion = await showModalBottomSheet<String>(
    context: context,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
    builder: (_) => _HojaLlavero(info!),
  );
  if (!context.mounted) return;
  if (accion == 'retirar') {
    try {
      await conCarga(context, 'Registrando retiro…', () => estado.api.retirar(info!.llavero.codigo));
      if (context.mounted) {
        await dialogoResultado(context,
            exito: true,
            titulo: 'Retiro registrado',
            mensaje: '${info.llavero.codigo} quedó bajo su custodia.',
            color: Paleta.azul,
            icono: Icons.key_rounded);
      }
    } catch (e) {
      if (context.mounted) mostrarError(context, e);
    }
  } else if (accion == 'devolver') {
    await devolverLlavero(context, info.llavero);
  }
}

class _HojaLlavero extends StatelessWidget {
  final ConsultaLlavero info;

  const _HojaLlavero(this.info);

  @override
  Widget build(BuildContext context) {
    final l = info.llavero;
    final (color, icono, titulo, detalle) = info.disponible
        ? (Paleta.verde, Icons.check_circle, 'Disponible', 'Puede retirarlo y quedará bajo su custodia.')
        : info.esMio
            ? (Paleta.azul, Icons.person_pin_circle, 'Está en su custodia', 'Puede devolverlo a tesorería.')
            : l.estado == 'Observado'
                ? (Paleta.gris, Icons.build_circle_outlined, 'Fuera de servicio', 'El llavero está observado y no puede retirarse.')
                : (Paleta.rojo, Icons.block, 'No disponible', 'Lo tiene ${info.custodio?.nombre ?? 'otro vigilante'}.');
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(22, 12, 22, 20),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Center(
            child: Container(width: 44, height: 5, decoration: BoxDecoration(color: Paleta.borde, borderRadius: BorderRadius.circular(9))),
          ),
          const SizedBox(height: 18),
          Row(children: [
            IconoColor(Icons.key_rounded, color, tam: 56),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                CodigoLlavero(l.codigo, tam: 20),
                const SizedBox(height: 2),
                Text(l.descripcion ?? 'Sin descripción', style: const TextStyle(color: Paleta.gris)),
                if (l.zona != null)
                  Row(children: [
                    const Icon(Icons.place_outlined, size: 14, color: Paleta.gris),
                    const SizedBox(width: 3),
                    Text(l.zona!, style: const TextStyle(color: Paleta.gris, fontSize: 13)),
                  ]),
              ]),
            ),
          ]),
          const SizedBox(height: 18),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: color.withValues(alpha: .08), borderRadius: BorderRadius.circular(14)),
            child: Row(children: [
              Icon(icono, color: color),
              const SizedBox(width: 10),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(titulo, style: TextStyle(color: color, fontWeight: FontWeight.w700)),
                  Text(detalle, style: const TextStyle(fontSize: 13)),
                ]),
              ),
            ]),
          ),
          const SizedBox(height: 20),
          if (info.disponible)
            FilledButton.icon(
              onPressed: () => Navigator.pop(context, 'retirar'),
              icon: const Icon(Icons.download_done_rounded),
              label: const Text('Confirmar retiro'),
            )
          else if (info.esMio)
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Paleta.verde),
              onPressed: () => Navigator.pop(context, 'devolver'),
              icon: const Icon(Icons.assignment_return_rounded),
              label: const Text('Devolver a tesorería'),
            ),
          const SizedBox(height: 8),
          OutlinedButton(onPressed: () => Navigator.pop(context), child: const Text('Cerrar')),
        ]),
      ),
    );
  }
}

/// Reporte de extravío: el llavero sale de su custodia y se abre una incidencia crítica.
Future<bool> reportarExtravio(BuildContext context, Llavero llavero) async {
  final estado = Estado.leer(context);
  final descripcion = await showModalBottomSheet<String>(
    context: context,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
    builder: (_) => _HojaExtravio(llavero),
  );
  if (descripcion == null || !context.mounted) return false;
  try {
    final id = await conCarga(context, 'Reportando extravío…', () => estado.api.reportarExtravio(llavero.codigo, descripcion));
    if (context.mounted) {
      await dialogoResultado(context,
          exito: false,
          color: Paleta.rojo,
          icono: Icons.report_rounded,
          titulo: 'Extravío reportado',
          mensaje: 'Se abrió la incidencia #$id por la pérdida de ${llavero.codigo}. El llavero ya no está a su nombre '
              'y podrá cerrar su turno. El supervisor dará seguimiento al caso.');
    }
    return true;
  } catch (e) {
    if (context.mounted) mostrarError(context, e);
    return false;
  }
}

class _HojaExtravio extends StatefulWidget {
  final Llavero llavero;

  const _HojaExtravio(this.llavero);

  @override
  State<_HojaExtravio> createState() => _HojaExtravioState();
}

class _HojaExtravioState extends State<_HojaExtravio> {
  final _relato = TextEditingController();
  bool _confirmo = false;
  String? _error;

  @override
  void dispose() {
    _relato.dispose();
    super.dispose();
  }

  void _enviar() {
    if (_relato.text.trim().length < 10) {
      setState(() => _error = 'Describa cómo y dónde se perdió (mínimo 10 caracteres).');
      return;
    }
    Navigator.pop(context, _relato.text.trim());
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(22, 12, 22, 20),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Center(
              child: Container(width: 44, height: 5, decoration: BoxDecoration(color: Paleta.borde, borderRadius: BorderRadius.circular(9))),
            ),
            const SizedBox(height: 18),
            Row(children: [
              const IconoColor(Icons.report_rounded, Paleta.rojo, tam: 50),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Reportar extravío', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                  CodigoLlavero(widget.llavero.codigo, tam: 15, color: Paleta.gris),
                ]),
              ),
            ]),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: Paleta.rojo.withValues(alpha: .07), borderRadius: BorderRadius.circular(12)),
              child: const Text(
                'Use esta opción solo si no puede devolver el llavero porque se perdió. Se abrirá una incidencia crítica '
                'a su nombre, el llavero quedará bloqueado y el hecho quedará registrado en la bitácora.',
                style: TextStyle(fontSize: 13),
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _relato,
              maxLines: 4,
              maxLength: 500,
              decoration: InputDecoration(
                labelText: '¿Qué ocurrió?',
                hintText: 'Cuándo y dónde lo vio por última vez, qué hizo para buscarlo…',
                errorText: _error,
              ),
              onChanged: (_) => _error == null ? null : setState(() => _error = null),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _confirmo,
              activeColor: Paleta.rojo,
              onChanged: (v) => setState(() => _confirmo = v ?? false),
              title: const Text('Confirmo que no puedo devolver este llavero porque se extravió.', style: TextStyle(fontSize: 14)),
              controlAffinity: ListTileControlAffinity.leading,
            ),
            const SizedBox(height: 8),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Paleta.rojo),
              onPressed: _confirmo ? _enviar : null,
              icon: const Icon(Icons.report_rounded),
              label: const Text('Reportar extravío'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
          ]),
        ),
      ),
    );
  }
}

/// Hoja de devolución: resultado (conforme / con observación) y observación opcional.
Future<bool> devolverLlavero(BuildContext context, Llavero llavero) async {
  final estado = Estado.leer(context);
  final datos = await showModalBottomSheet<(String, String)>(
    context: context,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(26))),
    builder: (_) => _HojaDevolucion(llavero),
  );
  if (datos == null || !context.mounted) return false;
  try {
    await conCarga(context, 'Enviando devolución…', () => estado.api.devolver(llavero.codigo, datos.$1, datos.$2));
    if (context.mounted) {
      await dialogoResultado(context,
          exito: true,
          color: Paleta.ambar,
          icono: Icons.hourglass_top_rounded,
          titulo: 'Entregue el llavero en tesorería',
          mensaje: 'La devolución de ${llavero.codigo} quedó registrada. El llavero seguirá a su nombre '
              'hasta que el tesorero confirme que lo recibió.');
    }
    return true;
  } catch (e) {
    if (context.mounted) mostrarError(context, e);
    return false;
  }
}

class _HojaDevolucion extends StatefulWidget {
  final Llavero llavero;

  const _HojaDevolucion(this.llavero);

  @override
  State<_HojaDevolucion> createState() => _HojaDevolucionState();
}

class _HojaDevolucionState extends State<_HojaDevolucion> {
  String _resultado = 'conforme';
  final _obs = TextEditingController();
  String? _error;

  @override
  void dispose() {
    _obs.dispose();
    super.dispose();
  }

  void _confirmar() {
    if (_resultado == 'con_observacion' && _obs.text.trim().isEmpty) {
      setState(() => _error = 'Describa la observación.');
      return;
    }
    Navigator.pop(context, (_resultado, _obs.text.trim()));
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 12, 22, 20),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Center(
              child: Container(width: 44, height: 5, decoration: BoxDecoration(color: Paleta.borde, borderRadius: BorderRadius.circular(9))),
            ),
            const SizedBox(height: 18),
            Row(children: [
              const IconoColor(Icons.assignment_return_rounded, Paleta.verde, tam: 50),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Text('Devolver llavero', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                  CodigoLlavero(widget.llavero.codigo, tam: 15, color: Paleta.gris),
                ]),
              ),
            ]),
            const SizedBox(height: 20),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'conforme', icon: Icon(Icons.verified_outlined), label: Text('Conforme')),
                ButtonSegment(value: 'con_observacion', icon: Icon(Icons.report_outlined), label: Text('Con observación')),
              ],
              selected: {_resultado},
              onSelectionChanged: (s) => setState(() {
                _resultado = s.first;
                _error = null;
              }),
            ),
            AnimatedSize(
              duration: const Duration(milliseconds: 220),
              child: _resultado == 'con_observacion'
                  ? Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: TextField(
                        controller: _obs,
                        maxLines: 3,
                        maxLength: 500,
                        decoration: InputDecoration(
                          labelText: 'Observación',
                          hintText: 'ej. Argolla dañada, etiqueta ilegible…',
                          errorText: _error,
                        ),
                      ),
                    )
                  : const SizedBox(width: double.infinity),
            ),
            const SizedBox(height: 14),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: Paleta.ambar.withValues(alpha: .08), borderRadius: BorderRadius.circular(12)),
              child: const Row(children: [
                Icon(Icons.info_outline, color: Paleta.ambar, size: 20),
                SizedBox(width: 10),
                Expanded(
                  child: Text('Entregue el llavero en tesorería. Seguirá a su nombre hasta que el tesorero confirme la recepción.',
                      style: TextStyle(fontSize: 13)),
                ),
              ]),
            ),
            const SizedBox(height: 14),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Paleta.verde),
              onPressed: _confirmar,
              icon: const Icon(Icons.check_rounded),
              label: const Text('Enviar devolución'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
          ]),
        ),
      ),
    );
  }
}
