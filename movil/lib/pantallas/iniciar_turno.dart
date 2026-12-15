import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../servicios/api.dart';
import '../widgets/comunes.dart';

class IniciarTurnoPantalla extends StatefulWidget {
  const IniciarTurnoPantalla({super.key});

  @override
  State<IniciarTurnoPantalla> createState() => _IniciarTurnoPantallaState();
}

class _IniciarTurnoPantallaState extends State<IniciarTurnoPantalla> {
  final _placa = TextEditingController();
  List<Usuario>? _supervisores;
  Usuario? _elegido;

  @override
  void initState() {
    super.initState();
    _cargar();
  }

  @override
  void dispose() {
    _placa.dispose();
    super.dispose();
  }

  Future<void> _cargar() async {
    setState(() => _supervisores = null);
    try {
      final lista = await Estado.leer(context).api.supervisores();
      if (!mounted) return;
      setState(() {
        _supervisores = lista;
        if (_elegido != null && !lista.any((s) => s.id == _elegido!.id)) _elegido = null;
        if (lista.length == 1) _elegido = lista.first;
      });
    } catch (e) {
      if (mounted) {
        setState(() => _supervisores = []);
        mostrarError(context, e);
      }
    }
  }

  Future<void> _iniciar() async {
    final estado = Estado.leer(context);
    if (_elegido == null) {
      mostrarError(context, 'Seleccione el supervisor del turno.');
      return;
    }
    try {
      final turno = await conCarga(context, 'Iniciando turno…', () => estado.api.iniciarTurno(_elegido!.id, _placa.text));
      estado.actualizarTurno(turno);
      if (!mounted) return;
      Navigator.pop(context);
      mostrarExito(context, 'Turno #${turno!.id} iniciado. ¡Buen servicio!');
    } catch (e) {
      if (!mounted) return;
      mostrarError(context, e);
      // El tesorero pudo terminar su jornada mientras tanto: se actualiza la lista.
      if (e is ApiError && e.codigo == 'supervisor_sin_jornada') _cargar();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Iniciar turno')),
      body: ListView(padding: EdgeInsets.zero, children: [
        const Cabecera(
          icono: Icons.play_circle_outline,
          titulo: 'Nuevo turno',
          subtitulo: 'Elija al tesorero que le entregará los llaveros y el vehículo asignado.',
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              const Expanded(
                child: Text('Tesoreros en jornada', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
              ),
              TextButton.icon(
                onPressed: _supervisores == null ? null : _cargar,
                icon: const Icon(Icons.refresh_rounded, size: 18),
                label: const Text('Actualizar'),
              ),
            ]),
            const Text('Solo aparecen los tesoreros que iniciaron su jornada en el panel web.',
                style: TextStyle(color: Paleta.gris, fontSize: 12.5)),
            const SizedBox(height: 10),
            if (_supervisores == null)
              const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
            else if (_supervisores!.isEmpty)
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Paleta.ambar.withValues(alpha: .07),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: Paleta.ambar.withValues(alpha: .3)),
                ),
                child: const Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Icon(Icons.person_off_outlined, color: Paleta.ambar),
                  SizedBox(width: 12),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Ningún tesorero está en jornada', style: TextStyle(fontWeight: FontWeight.w700)),
                      SizedBox(height: 4),
                      Text('Pida al tesorero que inicie su jornada en el panel web y pulse "Actualizar". '
                          'No puede iniciar turno sin un tesorero que le entregue los llaveros.',
                          style: TextStyle(fontSize: 13, color: Paleta.texto)),
                    ]),
                  ),
                ]),
              )
            else
              ..._supervisores!.map((s) => Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Card(
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(16),
                        side: BorderSide(color: _elegido?.id == s.id ? Paleta.azul : Paleta.borde, width: _elegido?.id == s.id ? 2 : 1),
                      ),
                      child: ListTile(
                        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                        leading: Avatar(s, color: Paleta.violeta),
                        title: Text(s.nombre, style: const TextStyle(fontWeight: FontWeight.w600)),
                        subtitle: const Text('Tesorero en jornada'),
                        trailing: Icon(_elegido?.id == s.id ? Icons.radio_button_checked : Icons.radio_button_off,
                            color: _elegido?.id == s.id ? Paleta.azul : Paleta.gris),
                        onTap: () => setState(() => _elegido = s),
                      ),
                    ),
                  )),
            const SizedBox(height: 16),
            TextField(
              controller: _placa,
              textCapitalization: TextCapitalization.characters,
              decoration: const InputDecoration(
                labelText: 'Placa del vehículo (opcional)',
                hintText: 'ej. KJTR-21',
                prefixIcon: Icon(Icons.directions_car_outlined),
              ),
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: (_supervisores?.isEmpty ?? true) ? null : _iniciar,
              icon: const Icon(Icons.play_arrow_rounded),
              label: const Text('Iniciar turno'),
            ),
          ]),
        ),
      ]),
    );
  }
}
