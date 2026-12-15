import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../modelos.dart';
import '../widgets/comunes.dart';
import '../servicios/avisos.dart';
import '../servicios/lector_zebra.dart';
import 'escaner.dart';
import 'historial.dart';
import 'iniciar_turno.dart';
import 'llavero_acciones.dart';
import 'mis_llaveros.dart';
import 'traspaso_emitir.dart';
import 'traspaso_recibir.dart';

class InicioPantalla extends StatefulWidget {
  const InicioPantalla({super.key});

  @override
  State<InicioPantalla> createState() => _InicioPantallaState();
}

class _InicioPantallaState extends State<InicioPantalla> with WidgetsBindingObserver {
  List<Custodia> _mios = [];
  bool _cargando = true;
  Timer? _sondeo;
  Timer? _reloj;
  StreamSubscription<String>? _gatillo;
  bool _procesandoLectura = false;
  // Traspasos programados por tesorería (se consultan cada 15 s mientras hay turno).
  List<OrdenTraspaso> _ordenes = [];
  final Set<int> _ordenesConocidas = {};
  bool _ordenesCargadas = false;
  Timer? _sondeoOrdenes;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _refrescar());
    // Actualiza el "tiempo en turno" cada 30 s.
    _reloj = Timer.periodic(const Duration(seconds: 30), (_) {
      if (mounted) setState(() {});
    });
    // Lector integrado (Zebra): con el gatillo desde el inicio se retira un llavero o se recibe un traspaso.
    _gatillo = LectorZebra.lecturas.listen(_alLeerConGatillo);
    // Aviso de traspasos programados: también funciona con la app minimizada mientras siga en memoria.
    _sondeoOrdenes = Timer.periodic(const Duration(seconds: 15), (_) {
      if (mounted && Estado.leer(context).turno != null) _cargarOrdenes();
    });
  }

  /// Consulta los traspasos programados por tesorería y avisa de los nuevos (notificación del teléfono).
  Future<void> _cargarOrdenes() async {
    final estado = Estado.leer(context);
    if (estado.turno == null) {
      if (_ordenes.isNotEmpty && mounted) setState(() => _ordenes = []);
      return;
    }
    try {
      final lista = await estado.api.ordenesTraspaso();
      if (!mounted) return;
      final nuevas = lista.where((o) => !_ordenesConocidas.contains(o.id)).toList();
      final vencidas = _ordenes.where((o) => !lista.any((n) => n.id == o.id)).toList();
      setState(() => _ordenes = lista);
      _ordenesConocidas.addAll(lista.map((o) => o.id));
      if (_ordenesCargadas) {
        for (final o in nuevas) {
          await Avisos.nuevaOrden(o);
        }
        if (!mounted) return;
        if (nuevas.isNotEmpty && (ModalRoute.of(context)?.isCurrent ?? false)) {
          final o = nuevas.first;
          mostrarExito(context, o.entrego
              ? 'Tesorería programó un traspaso: entregue ${o.llaveros.length} llavero(s) a ${o.destino.nombre}.'
              : 'Tesorería programó un traspaso: reciba ${o.llaveros.length} llavero(s) de ${o.origen.nombre}.');
        } else if (vencidas.isNotEmpty && nuevas.isEmpty && (ModalRoute.of(context)?.isCurrent ?? false)) {
          // Se completó, venció o tesorería la canceló: la custodia puede haber cambiado.
          _refrescar(silencioso: true);
        }
      }
      _ordenesCargadas = true;
    } catch (_) {
      // sin conexión: se reintenta en la próxima consulta
    }
  }

  OrdenTraspaso? get _ordenEntregar => _ordenes.where((o) => o.entrego).firstOrNull;
  OrdenTraspaso? get _ordenRecibir => _ordenes.where((o) => !o.entrego).firstOrNull;

  Future<void> _alLeerConGatillo(String valor) async {
    // Solo si el inicio está a la vista (en otras pantallas la lectura la usa el escáner).
    if (!mounted || _procesandoLectura || !(ModalRoute.of(context)?.isCurrent ?? false)) return;
    final estado = Estado.leer(context);
    if (estado.turno == null) {
      mostrarError(context, 'Inicie su turno para operar llaveros.');
      return;
    }
    _procesandoLectura = true;
    try {
      if (LectorZebra.esTokenTraspaso(valor)) {
        if (_ordenRecibir == null && estado.config.traspasoRequiereOrden) {
          mostrarError(context, 'No tiene un traspaso programado por tesorería para recibir.');
          return;
        }
        await _ir(TraspasoRecibirPantalla(lecturaInicial: LecturaCodigo(valor, 'lector')));
      } else {
        await consultarYActuar(context, valor);
        if (mounted) _refrescar();
      }
    } finally {
      _procesandoLectura = false;
    }
  }

  @override
  void dispose() {
    _sondeo?.cancel();
    _reloj?.cancel();
    _gatillo?.cancel();
    _sondeoOrdenes?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Mientras haya devoluciones esperando al tesorero, se consulta cada 10 s para reflejar la aprobación.
  void _ajustarSondeo() {
    final esperar = _mios.any((c) => c.devolucionPendiente);
    if (esperar && _sondeo == null) {
      _sondeo = Timer.periodic(const Duration(seconds: 10), (_) {
        if (mounted && (ModalRoute.of(context)?.isCurrent ?? false)) _refrescar(silencioso: true);
      });
    } else if (!esperar) {
      _sondeo?.cancel();
      _sondeo = null;
    }
  }

  /// Al volver a la app (por ejemplo, tras usar otra) se recarga la custodia desde el servidor.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted && (ModalRoute.of(context)?.isCurrent ?? false)) _refrescar();
  }

  Future<void> _refrescar({bool silencioso = false}) async {
    final estado = Estado.leer(context);
    try {
      await estado.refrescar();
      final mios = await estado.api.misLlaveros();
      if (!mounted) return;
      final antes = _mios.where((c) => c.devolucionPendiente).map((c) => c.llavero.codigo).toSet();
      final ahora = {for (final c in mios) c.llavero.codigo: c};
      final recibidos = antes.where((codigo) => !ahora.containsKey(codigo)).toList();
      final noLlegaron = antes.where((codigo) => ahora[codigo]?.devolucionPendiente == false).toList();
      setState(() => _mios = mios);
      _ajustarSondeo();
      _cargarOrdenes();
      if (recibidos.isNotEmpty) {
        mostrarExito(context, 'Tesorería recibió: ${recibidos.join(', ')}. Ya no está a su nombre.');
      } else if (noLlegaron.isNotEmpty) {
        mostrarError(context, 'Tesorería indicó que ${noLlegaron.join(', ')} no llegó. Sigue a su nombre.');
      }
    } catch (e) {
      if (mounted && !silencioso) mostrarError(context, e);
    } finally {
      if (mounted) setState(() => _cargando = false);
    }
  }

  Future<void> _ir(Widget pantalla) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => pantalla));
    if (mounted) _refrescar();
  }

  Future<void> _retirar() async {
    final codigo = await escanear(context, titulo: 'Escanear llavero', ayuda: 'Apunte al código de barras del llavero');
    if (codigo == null || !mounted) return;
    await consultarYActuar(context, codigo);
    if (mounted) _refrescar();
  }

  Future<void> _finalizarTurno() async {
    final estado = Estado.leer(context);
    // Se consulta la custodia real en el servidor (no la lista en pantalla, que podría estar desactualizada).
    List<Custodia> mios;
    try {
      mios = await conCarga(context, 'Verificando sus llaveros…', () => estado.api.misLlaveros()) ?? [];
    } catch (e) {
      if (mounted) mostrarError(context, e);
      return;
    }
    if (!mounted) return;
    setState(() => _mios = mios);
    if (mios.isNotEmpty) {
      await _bloqueoPorLlaveros(mios);
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        icon: const Icon(Icons.logout, color: Paleta.ambar, size: 36),
        title: const Text('Finalizar turno'),
        content: const Text('No tiene llaveros en custodia. Se registrará la entrega del turno para el arqueo del supervisor.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(120, 44)),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Finalizar'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    try {
      await conCarga(context, 'Finalizando turno…', () => estado.api.finalizarTurno());
      estado.actualizarTurno(null);
      if (mounted) {
        await dialogoResultado(context,
            exito: true, titulo: 'Turno entregado', mensaje: 'El supervisor realizará el arqueo de su turno.');
      }
    } catch (e) {
      if (mounted) mostrarError(context, e);
    }
  }

  /// No se permite cerrar el turno con llaveros a su nombre: se listan y se ofrece devolverlos.
  Future<void> _bloqueoPorLlaveros(List<Custodia> mios) async {
    final enTraspaso = mios.where((c) => c.idTraspasoPendiente != null).length;
    final porRecibir = mios.where((c) => c.devolucionPendiente).length;
    final sinDevolver = mios.where((c) => c.libre).length;
    final irADevolver = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        icon: const Icon(Icons.key_rounded, color: Paleta.rojo, size: 38),
        title: const Text('No puede finalizar el turno'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Tiene ${mios.length} llavero${mios.length == 1 ? '' : 's'} a su nombre. '
              'Todos deben ser devueltos y recibidos por tesorería antes de cerrar el turno.'),
          const SizedBox(height: 14),
          for (final c in mios)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(children: [
                const Icon(Icons.key_rounded, size: 18, color: Paleta.violeta),
                const SizedBox(width: 8),
                CodigoLlavero(c.llavero.codigo, tam: 14),
                if (c.idTraspasoPendiente != null) ...[
                  const SizedBox(width: 8),
                  const Etiqueta('En traspaso', Paleta.ambar),
                ],
                if (c.devolucionPendiente) ...[
                  const SizedBox(width: 8),
                  const Etiqueta('Esperando tesorero', Paleta.verde),
                ],
              ]),
            ),
          const SizedBox(height: 10),
          const Text('¿Perdió un llavero? Repórtelo en "Mis llaveros" → "Reportar extravío" para poder cerrar el turno.',
              style: TextStyle(fontSize: 13, color: Paleta.rojo)),
          if (porRecibir > 0) ...[
            const SizedBox(height: 10),
            const Text('Los llaveros "Esperando tesorero" ya fueron devueltos en la app, pero el tesorero aún no confirma '
                'su recepción. Entréguelos en tesorería.',
                style: TextStyle(fontSize: 13, color: Paleta.gris)),
          ],
          if (enTraspaso > 0) ...[
            const SizedBox(height: 10),
            const Text('Los llaveros "En traspaso" siguen siendo suyos hasta que el receptor confirme. '
                'Espere la confirmación o cancele el traspaso.',
                style: TextStyle(fontSize: 13, color: Paleta.gris)),
          ],
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(sinDevolver > 0 ? 'Cerrar' : 'Entendido')),
          if (sinDevolver > 0)
            FilledButton.icon(
              style: FilledButton.styleFrom(minimumSize: const Size(0, 44), backgroundColor: Paleta.verde),
              onPressed: () => Navigator.pop(ctx, true),
              icon: const Icon(Icons.assignment_return_rounded),
              label: const Text('Devolver a tesorería'),
            ),
        ],
      ),
    );
    if (irADevolver == true && mounted) await _ir(const MisLlaverosPantalla(modoDevolver: true));
  }

  Future<void> _salir() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Cerrar sesión'),
        content: const Text('¿Desea cerrar la sesión en este teléfono?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Cerrar sesión')),
        ],
      ),
    );
    if (ok == true && mounted) await Estado.leer(context).salir();
  }


  String get _saludo {
    final h = DateTime.now().hour;
    if (h < 12) return 'Buenos días';
    if (h < 20) return 'Buenas tardes';
    return 'Buenas noches';
  }

  @override
  Widget build(BuildContext context) {
    final estado = Estado.de(context);
    final usuario = estado.usuario!;
    final turno = estado.turno;
    final enTurno = turno != null;
    final pendientes = _mios.where((c) => c.idTraspasoPendiente != null).length;
    final porRecibir = _mios.where((c) => c.devolucionPendiente).length;
    final libres = _mios.where((c) => c.libre).length;
    final arriba = MediaQuery.of(context).padding.top;

    String? motivo({bool requiereLibres = false}) {
      if (!enTurno) return 'Requiere turno activo';
      if (requiereLibres && libres == 0) return 'Sin llaveros disponibles';
      return null;
    }

    // El traspaso por QR solo se habilita con una orden vigente de tesorería.
    final entregar = _ordenEntregar, recibir = _ordenRecibir;
    final motivoEntregar = motivo() ?? (entregar == null ? 'Sin traspaso programado' : null);
    final motivoRecibir = motivo() ?? (recibir == null ? 'Sin traspaso programado' : null);

    final operaciones = <_Accion>[
      _Accion('Entregar', entregar != null ? 'A ${entregar.destino.primerNombre} · QR' : 'Traspaso con QR',
          Icons.qr_code_2_rounded, Paleta.turquesa,
          motivoEntregar == null ? () => _ir(TraspasoEmitirPantalla(orden: entregar!)) : null, motivoEntregar),
      _Accion('Recibir', recibir != null ? 'De ${recibir.origen.primerNombre} · QR' : 'Escanear QR',
          Icons.move_down_rounded, Paleta.ambar,
          motivoRecibir == null ? () => _ir(const TraspasoRecibirPantalla()) : null, motivoRecibir),
      _Accion('Devolver', 'A tesorería', Icons.assignment_return_rounded, Paleta.verde,
          motivo(requiereLibres: true) == null ? () => _ir(const MisLlaverosPantalla(modoDevolver: true)) : null,
          motivo(requiereLibres: true)),
      _Accion('Historial', 'Mis movimientos', Icons.history_rounded, Paleta.violeta, () => _ir(const HistorialPantalla()), null),
    ];

    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Scaffold(
        body: RefreshIndicator(
          onRefresh: _refrescar,
          edgeOffset: arriba,
          child: ListView(padding: EdgeInsets.zero, children: [
            // Encabezado azul marino con la tarjeta de turno superpuesta.
            Stack(children: [
              Container(
                height: arriba + 150,
                decoration: const BoxDecoration(
                  gradient: Paleta.degradadoMarca,
                  borderRadius: BorderRadius.vertical(bottom: Radius.circular(28)),
                ),
              ),
              Padding(
                padding: EdgeInsets.fromLTRB(20, arriba + 12, 20, 0),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    Container(
                      width: 44,
                      height: 44,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: .1),
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: Colors.white.withValues(alpha: .18)),
                      ),
                      child: Text(usuario.iniciales,
                          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 15)),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text('$_saludo, ${usuario.primerNombre}',
                            style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700)),
                        Text(_capitalizar(formatoFechaLarga.format(DateTime.now())),
                            style: TextStyle(color: Colors.white.withValues(alpha: .65), fontSize: 13)),
                      ]),
                    ),
                    if (_cargando)
                      const Padding(
                        padding: EdgeInsets.only(right: 8),
                        child: SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white70)),
                      ),
                    IconButton(
                      tooltip: 'Cerrar sesión',
                      onPressed: _salir,
                      icon: const Icon(Icons.logout_rounded, color: Colors.white),
                    ),
                  ]),
                  const SizedBox(height: 22),
                  _TarjetaTurno(
                    turno: turno,
                    enCustodia: _mios.length,
                    onIniciar: () => _ir(const IniciarTurnoPantalla()),
                    onFinalizar: _finalizarTurno,
                  ),
                ]),
              ),
            ]),

            if (porRecibir > 0)
              _Aviso(
                color: Paleta.verde,
                icono: Icons.hourglass_top_rounded,
                titulo: '$porRecibir devolución${porRecibir == 1 ? '' : 'es'} esperando al tesorero',
                texto: 'Entregue el llavero en tesorería. Se actualiza solo al confirmarse.',
                onTap: () => _ir(const MisLlaverosPantalla()),
              ),
            if (pendientes > 0)
              _Aviso(
                color: Paleta.ambar,
                icono: Icons.qr_code_2_rounded,
                titulo: '$pendientes llavero${pendientes == 1 ? '' : 's'} con traspaso pendiente',
                texto: 'Esperando que el receptor escanee el QR.',
                onTap: () => _ir(const MisLlaverosPantalla()),
              ),

            if (enTurno)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 18, 16, 0),
                child: _BotonPrincipal(onTap: _retirar, retiros: turno.retiros, maximo: turno.maxRetiros),
              ),

            if (enTurno || _mios.isNotEmpty) ...[
              TituloSeccion('Mi custodia',
                  contador: _mios.length, accion: 'Ver todos', onAccion: () => _ir(const MisLlaverosPantalla())),
              SizedBox(
                height: 128,
                child: _mios.isEmpty
                    ? const Padding(padding: EdgeInsets.symmetric(horizontal: 16), child: _CustodiaVacia())
                    : ListView.separated(
                        scrollDirection: Axis.horizontal,
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        itemCount: _mios.length,
                        separatorBuilder: (_, __) => const SizedBox(width: 12),
                        itemBuilder: (_, i) => _LlaveroMini(_mios[i], onTap: () => _ir(const MisLlaverosPantalla())),
                      ),
              ),
            ],

            if (enTurno && _ordenes.isNotEmpty) ...[
              TituloSeccion('Traspasos programados', contador: _ordenes.length),
              for (final o in _ordenes)
                _TarjetaOrden(
                  orden: o,
                  onTap: () => o.entrego
                      ? _ir(TraspasoEmitirPantalla(orden: o))
                      : _ir(const TraspasoRecibirPantalla()),
                ),
            ],

            const TituloSeccion('Operaciones'),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 28),
              child: Column(children: [
                Row(children: [
                  Expanded(child: _TarjetaAccion(operaciones[0])),
                  const SizedBox(width: 12),
                  Expanded(child: _TarjetaAccion(operaciones[1])),
                ]),
                const SizedBox(height: 12),
                Row(children: [
                  Expanded(child: _TarjetaAccion(operaciones[2])),
                  const SizedBox(width: 12),
                  Expanded(child: _TarjetaAccion(operaciones[3])),
                ]),
              ]),
            ),
          ]),
        ),
      ),
    );
  }

  static String _capitalizar(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);
}

class _Accion {
  final String titulo;
  final String subtitulo;
  final IconData icono;
  final Color color;
  final VoidCallback? onTap;
  /// Por qué la acción no está disponible (se muestra en lugar del subtítulo).
  final String? motivo;

  _Accion(this.titulo, this.subtitulo, this.icono, this.color, this.onTap, this.motivo);
}

class _TarjetaAccion extends StatelessWidget {
  final _Accion a;

  const _TarjetaAccion(this.a);

  @override
  Widget build(BuildContext context) {
    final activo = a.onTap != null;
    return Semantics(
      button: true,
      enabled: activo,
      label: '${a.titulo}. ${a.motivo ?? a.subtitulo}',
      excludeSemantics: true,
      child: Material(
        color: activo ? Color.alphaBlend(a.color.withValues(alpha: .09), Colors.white) : Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: activo ? a.color.withValues(alpha: .28) : Paleta.borde),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: a.onTap,
          splashColor: a.color.withValues(alpha: .12),
          child: Stack(children: [
            if (activo)
              Positioned(
                right: -14,
                bottom: -16,
                child: Icon(a.icono, size: 78, color: a.color.withValues(alpha: .07)),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 14, 14, 14),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Container(
                    width: 42,
                    height: 42,
                    decoration: BoxDecoration(
                      color: activo ? a.color : a.color.withValues(alpha: .1),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(a.icono, color: activo ? Colors.white : a.color.withValues(alpha: .55), size: 22),
                  ),
                  const Spacer(),
                  Icon(activo ? Icons.arrow_forward_rounded : Icons.lock_outline_rounded,
                      size: 18, color: activo ? a.color : const Color(0xFFB6C0CE)),
                ]),
                const SizedBox(height: 14),
                Text(a.titulo,
                    style: TextStyle(
                        color: activo ? Paleta.texto : Paleta.gris, fontSize: 15.5, fontWeight: FontWeight.w700)),
                const SizedBox(height: 2),
                Text(a.motivo ?? a.subtitulo,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                        color: activo ? Color.lerp(a.color, Paleta.texto, .25) : const Color(0xFF94A3B8),
                        fontSize: 12.5,
                        fontWeight: activo ? FontWeight.w500 : FontWeight.w400)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

/// Acción más frecuente del vigilante: retirar un llavero escaneando su código.
class _BotonPrincipal extends StatelessWidget {
  final VoidCallback? onTap;
  final int retiros;
  final int maximo;

  const _BotonPrincipal({required this.onTap, required this.retiros, required this.maximo});

  @override
  Widget build(BuildContext context) {
    final bloqueado = retiros >= maximo;
    final quedan = maximo - retiros;
    final detalle = bloqueado
        ? 'Alcanzó el máximo de $maximo retiros de este turno'
        : '${LectorZebra.disponible ? 'Apriete el gatillo o toque aquí' : 'Escanee el código de barras'} · le quedan $quedan de $maximo';
    return Semantics(
      button: true,
      enabled: !bloqueado,
      label: 'Retirar llavero. $detalle',
      excludeSemantics: true,
      child: Material(
        color: bloqueado ? const Color(0xFFE2E7EF) : Paleta.azul,
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: bloqueado ? null : onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 18, 16),
            child: Row(children: [
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                    color: bloqueado ? Colors.white : Colors.white.withValues(alpha: .16),
                    borderRadius: BorderRadius.circular(14)),
                child: Icon(bloqueado ? Icons.block_rounded : Icons.qr_code_scanner_rounded,
                    color: bloqueado ? Paleta.gris : Colors.white, size: 26),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Retirar llavero',
                      style: TextStyle(
                          color: bloqueado ? Paleta.gris : Colors.white, fontSize: 17, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text(detalle,
                      style: TextStyle(color: bloqueado ? Paleta.gris : const Color(0xD9FFFFFF), fontSize: 13)),
                ]),
              ),
              if (!bloqueado) const Icon(Icons.arrow_forward_rounded, color: Colors.white),
            ]),
          ),
        ),
      ),
    );
  }
}

/// Tarjeta compacta tipo credencial para el carrusel "Mi custodia".
class _LlaveroMini extends StatelessWidget {
  final Custodia c;
  final VoidCallback onTap;

  const _LlaveroMini(this.c, {required this.onTap});

  @override
  Widget build(BuildContext context) {
    final (color, estado) = c.devolucionPendiente
        ? (Paleta.verde, 'Esperando tesorero')
        : c.idTraspasoPendiente != null
            ? (Paleta.ambar, 'En traspaso')
            : (Paleta.azulClaro, 'En custodia');
    return SizedBox(
      width: 232,
      child: Material(
        color: Paleta.marino,
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Stack(children: [
            Positioned(
              right: -18,
              bottom: -22,
              child: Icon(Icons.key_rounded, size: 96, color: Colors.white.withValues(alpha: .05)),
            ),
            Padding(
              padding: const EdgeInsets.all(14),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
                  const SizedBox(width: 6),
                  Text(estado.toUpperCase(),
                      style: TextStyle(color: color, fontSize: 10.5, fontWeight: FontWeight.w700, letterSpacing: .8)),
                ]),
                const SizedBox(height: 10),
                CodigoLlavero(c.llavero.codigo, tam: 17, color: Colors.white),
                const SizedBox(height: 2),
                Text(c.llavero.descripcion ?? 'Sin descripción',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: Colors.white.withValues(alpha: .7), fontSize: 12.5)),
                const Spacer(),
                Row(children: [
                  Icon(Icons.schedule_rounded, size: 13, color: Colors.white.withValues(alpha: .55)),
                  const SizedBox(width: 4),
                  Expanded(
                    child: Text(haceCuanto(c.desde),
                        style: TextStyle(color: Colors.white.withValues(alpha: .55), fontSize: 12)),
                  ),
                  if (c.llavero.zona != null)
                    Flexible(
                      child: Text(c.llavero.zona!,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: Colors.white.withValues(alpha: .55), fontSize: 12)),
                    ),
                ]),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _CustodiaVacia extends StatelessWidget {
  const _CustodiaVacia();

  @override
  Widget build(BuildContext context) => Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFFCBD5E1), width: 1.2),
        ),
        alignment: Alignment.center,
        padding: const EdgeInsets.symmetric(horizontal: 20),
        child: const Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          Icon(Icons.key_off_rounded, color: Color(0xFF94A3B8)),
          SizedBox(width: 10),
          Flexible(
            child: Text('Sin llaveros a su nombre. Use "Retirar llavero" para comenzar.',
                style: TextStyle(color: Paleta.gris, fontSize: 13.5)),
          ),
        ]),
      );
}

class _Aviso extends StatelessWidget {
  final Color color;
  final IconData icono;
  final String titulo;
  final String texto;
  final VoidCallback onTap;

  const _Aviso({required this.color, required this.icono, required this.titulo, required this.texto, required this.onTap});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
        child: Material(
          color: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: BorderSide(color: color.withValues(alpha: .35))),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onTap,
            child: IntrinsicHeight(
              child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Container(width: 4, color: color),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(12, 12, 8, 12),
                    child: Row(children: [
                      Icon(icono, color: color),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(titulo, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                          const SizedBox(height: 2),
                          Text(texto, style: const TextStyle(color: Paleta.gris, fontSize: 12.5)),
                        ]),
                      ),
                      const Icon(Icons.chevron_right_rounded, color: Paleta.gris),
                    ]),
                  ),
                ),
              ]),
            ),
          ),
        ),
      );
}

class _TarjetaTurno extends StatelessWidget {
  final Turno? turno;
  final int enCustodia;
  final VoidCallback onIniciar;
  final VoidCallback onFinalizar;

  const _TarjetaTurno({required this.turno, required this.enCustodia, required this.onIniciar, required this.onFinalizar});

  static String _duracion(DateTime desde) {
    final d = DateTime.now().difference(desde);
    final h = d.inHours;
    final m = d.inMinutes % 60;
    return '${h.toString().padLeft(2, '0')}:${m.toString().padLeft(2, '0')}';
  }

  @override
  Widget build(BuildContext context) {
    final t = turno;
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Paleta.borde),
        boxShadow: const [BoxShadow(color: Color(0x140F1B2D), blurRadius: 24, offset: Offset(0, 8))],
      ),
      padding: const EdgeInsets.all(18),
      child: t == null
          ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const IconoColor(Icons.schedule_rounded, Paleta.gris, tam: 44),
                const SizedBox(width: 12),
                const Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Sin turno activo', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 17)),
                    SizedBox(height: 2),
                    Text('Inicie su turno para retirar, entregar o recibir llaveros.',
                        style: TextStyle(color: Paleta.gris, fontSize: 13)),
                  ]),
                ),
              ]),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: onIniciar,
                icon: const Icon(Icons.play_arrow_rounded),
                label: const Text('Iniciar turno'),
              ),
            ])
          : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(color: Paleta.verde.withValues(alpha: .1), borderRadius: BorderRadius.circular(6)),
                      child: const Row(mainAxisSize: MainAxisSize.min, children: [
                        _Pulso(),
                        SizedBox(width: 6),
                        Text('EN CURSO',
                            style: TextStyle(color: Paleta.verde, fontSize: 11, fontWeight: FontWeight.w800, letterSpacing: .8)),
                      ]),
                    ),
                    const SizedBox(height: 8),
                    Text('Turno #${t.id}', style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800, letterSpacing: -.2)),
                  ]),
                ),
                Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                  const Text('Tiempo en turno', style: TextStyle(color: Paleta.gris, fontSize: 12)),
                  Text(_duracion(t.fechaInicio),
                      style: const TextStyle(
                          fontSize: 28,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -.5,
                          fontFeatures: [FontFeature.tabularFigures()])),
                ]),
              ]),
              const SizedBox(height: 14),
              const Divider(),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(child: _Metrica('Inicio', formatoHora.format(t.fechaInicio))),
                Expanded(child: _Metrica('Vehículo', t.placa ?? '—')),
                Expanded(child: _Metrica('Retirados', '${t.retiros} de ${t.maxRetiros}')),
              ]),
              if (t.supervisor != null) ...[
                const SizedBox(height: 12),
                Row(children: [
                  const Icon(Icons.badge_outlined, size: 16, color: Paleta.gris),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text('Supervisor: ${t.supervisor!.nombre}',
                        maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Paleta.gris, fontSize: 13)),
                  ),
                ]),
              ],
              const SizedBox(height: 14),
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size.fromHeight(46),
                  foregroundColor: Paleta.rojo,
                  side: BorderSide(color: Paleta.rojo.withValues(alpha: .35)),
                ),
                onPressed: onFinalizar,
                icon: const Icon(Icons.stop_circle_outlined, size: 20),
                label: const Text('Finalizar turno'),
              ),
            ]),
    );
  }
}

class _Metrica extends StatelessWidget {
  final String etiqueta;
  final String valor;

  const _Metrica(this.etiqueta, this.valor);

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(etiqueta, style: const TextStyle(color: Paleta.gris, fontSize: 12)),
        const SizedBox(height: 2),
        Text(valor,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15, fontFeatures: [FontFeature.tabularFigures()])),
      ]);
}

/// Punto verde que late suavemente para indicar "en vivo".
class _Pulso extends StatefulWidget {
  const _Pulso();

  @override
  State<_Pulso> createState() => _PulsoState();
}

class _PulsoState extends State<_Pulso> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400));

  @override
  void initState() {
    super.initState();
    final reducir = WidgetsBinding.instance.platformDispatcher.accessibilityFeatures.disableAnimations;
    if (!reducir) _c.repeat(reverse: true);
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FadeTransition(
        opacity: Tween(begin: 1.0, end: .35).animate(_c),
        child: Container(width: 7, height: 7, decoration: const BoxDecoration(color: Paleta.verde, shape: BoxShape.circle)),
      );
}


/// Traspaso programado por tesorería: detalle y acceso directo a generar o escanear el QR.
class _TarjetaOrden extends StatelessWidget {
  final OrdenTraspaso orden;
  final VoidCallback onTap;

  const _TarjetaOrden({required this.orden, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final o = orden;
    final color = o.entrego ? Paleta.turquesa : Paleta.ambar;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      child: Material(
        color: Color.alphaBlend(color.withValues(alpha: .07), Colors.white),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16), side: BorderSide(color: color.withValues(alpha: .4))),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(12)),
                  child: Icon(o.entrego ? Icons.qr_code_2_rounded : Icons.qr_code_scanner_rounded, color: Colors.white),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(o.entrego ? 'Entregar a ${o.destino.nombre}' : 'Recibir de ${o.origen.nombre}',
                        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                    Text('Programado por ${o.tesorero?.nombre ?? 'tesorería'} · vence ${formatoHora.format(o.venceEn)}',
                        style: const TextStyle(color: Paleta.gris, fontSize: 12.5)),
                  ]),
                ),
              ]),
              const SizedBox(height: 10),
              Wrap(spacing: 6, runSpacing: 6, children: [
                for (final l in o.llaveros)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(8), border: Border.all(color: Paleta.borde)),
                    child: CodigoLlavero(l.codigo, tam: 12.5),
                  ),
              ]),
              if ((o.observacion ?? '').isNotEmpty) ...[
                const SizedBox(height: 8),
                Text(o.observacion!, style: const TextStyle(fontSize: 12.5, color: Paleta.texto)),
              ],
              const SizedBox(height: 10),
              Row(children: [
                Icon(Icons.arrow_forward_rounded, size: 16, color: color),
                const SizedBox(width: 6),
                Text(o.entrego ? 'Generar QR cuando se encuentren' : 'Escanear el QR del otro vigilante',
                    style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 13)),
              ]),
            ]),
          ),
        ),
      ),
    );
  }
}
