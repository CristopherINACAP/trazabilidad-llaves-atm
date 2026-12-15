import 'package:flutter/widgets.dart';

import '../modelos.dart';
import '../servicios/almacen.dart';
import '../servicios/api.dart';

enum Fase { cargando, sinServidor, sinSesion, listo }

/// Estado de la sesión: servidor configurado, usuario autenticado y turno activo.
class EstadoApp extends ChangeNotifier {
  final Almacen almacen = Almacen();
  late ApiCliente api;

  Fase fase = Fase.cargando;
  String? url;
  Usuario? usuario;
  Turno? turno;
  ConfigServidor config = const ConfigServidor();
  String? ultimoUsuario;

  /// Servidor de producción incluido en la APK (flutter build apk --dart-define=SERVIDOR_PREDETERMINADO=https://...).
  /// Con él, la app recién instalada va directo al login; la dirección se puede cambiar desde el engranaje.
  static const servidorPredeterminado = String.fromEnvironment('SERVIDOR_PREDETERMINADO');

  Future<void> iniciar() async {
    url = await almacen.leerUrl();
    if ((url == null || url!.isEmpty) && servidorPredeterminado.isNotEmpty) {
      url = ApiCliente.normalizarUrl(servidorPredeterminado);
      await almacen.guardarUrl(url!);
    }
    ultimoUsuario = await almacen.leerUltimoUsuario();
    api = ApiCliente(baseUrl: url ?? '');
    if (url == null || url!.isEmpty) {
      _cambiar(Fase.sinServidor);
      return;
    }
    final token = await almacen.leerToken();
    if (token == null) {
      _cambiar(Fase.sinSesion);
      return;
    }
    api.token = token;
    try {
      await refrescar();
      _cambiar(Fase.listo);
    } on ApiError catch (e) {
      if (e.sesionInvalida) await almacen.borrarToken();
      // sin conexión: se permite volver a intentar desde el login
      _cambiar(Fase.sinSesion);
    }
  }

  Future<void> configurarServidor(String nuevaUrl) async {
    url = ApiCliente.normalizarUrl(nuevaUrl);
    await almacen.guardarUrl(url!);
    api = ApiCliente(baseUrl: url!);
    await almacen.borrarToken();
    usuario = null;
    turno = null;
    _cambiar(Fase.sinSesion);
  }

  void editarServidor() => _cambiar(Fase.sinServidor);

  /// Vuelve al login sin cambiar el servidor ni la sesión.
  void volverDeServidor() => _cambiar(Fase.sinSesion);

  Future<void> ingresar(String nombreUsuario, String clave) async {
    final (token, u, t) = await api.login(nombreUsuario.trim().toLowerCase(), clave);
    if (!u.esVigilante) {
      api.token = token;
      await api.logout();
      api.token = null;
      throw ApiError('rol_no_movil', 'La aplicación móvil es para vigilantes. Supervisores y administradores usan el panel web.');
    }
    api.token = token;
    await almacen.guardarToken(token);
    await almacen.guardarUltimoUsuario(u.nombreUsuario);
    ultimoUsuario = u.nombreUsuario;
    usuario = u;
    turno = t;
    try {
      await refrescar();
    } catch (_) {}
    _cambiar(Fase.listo);
  }

  Future<void> refrescar() async {
    final (u, t, c) = await api.yo();
    usuario = u;
    turno = t;
    config = c;
    notifyListeners();
  }

  void actualizarTurno(Turno? t) {
    turno = t;
    notifyListeners();
  }

  Future<void> salir() async {
    await api.logout();
    api.token = null;
    await almacen.borrarToken();
    usuario = null;
    turno = null;
    _cambiar(Fase.sinSesion);
  }

  /// Si el servidor invalida el token, vuelve al login.
  Future<void> manejarError(Object e) async {
    if (e is ApiError && e.sesionInvalida && fase == Fase.listo) {
      await almacen.borrarToken();
      api.token = null;
      usuario = null;
      _cambiar(Fase.sinSesion);
    }
  }

  void _cambiar(Fase f) {
    fase = f;
    notifyListeners();
  }
}

/// Acceso al estado desde cualquier widget: `Estado.de(context)`.
class Estado extends InheritedNotifier<EstadoApp> {
  const Estado({super.key, required EstadoApp estado, required super.child}) : super(notifier: estado);

  static EstadoApp de(BuildContext context) => context.dependOnInheritedWidgetOfExactType<Estado>()!.notifier!;

  static EstadoApp leer(BuildContext context) => context.getInheritedWidgetOfExactType<Estado>()!.notifier!;
}
