import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../modelos.dart';
import 'ubicacion.dart';

/// Error de la API con el formato {"error": {"codigo", "mensaje"}} del backend.
class ApiError implements Exception {
  final String codigo;
  final String mensaje;
  final int status;

  ApiError(this.codigo, this.mensaje, [this.status = 0]);

  bool get sesionInvalida => status == 401;

  @override
  String toString() => mensaje;
}

/// Cliente de la API REST de Django. Toda regla de negocio vive en el servidor.
class ApiCliente {
  String baseUrl;
  String? token;
  final http.Client _http = http.Client();
  static const _limite = Duration(seconds: 20);

  ApiCliente({required this.baseUrl, this.token});

  /// Completa la dirección del servidor. Sin protocolo: http para la red local (servidor de desarrollo,
  /// sin certificado) y https para internet (PythonAnywhere). Un "https://" vacío no cuenta como dirección.
  static String normalizarUrl(String url) {
    var u = url.trim().replaceAll(' ', '');
    if (u.isEmpty || u == 'https://' || u == 'http://') return '';
    if (!u.startsWith('http://') && !u.startsWith('https://')) {
      u = '${esRedLocal(u) ? 'http' : 'https'}://$u';
    }
    while (u.endsWith('/')) {
      u = u.substring(0, u.length - 1);
    }
    return u;
  }

  /// Verdadero si la dirección apunta a la red local (IP privada, localhost o el PC visto desde el emulador).
  static bool esRedLocal(String url) {
    final sinProtocolo = url.replaceFirst(RegExp(r'^https?://'), '');
    final host = sinProtocolo.split(RegExp(r'[:/]')).first.toLowerCase();
    if (host == 'localhost' || host == '10.0.2.2') return true;
    final p = host.split('.').map(int.tryParse).toList();
    if (p.length != 4 || p.any((x) => x == null)) return false;
    final a = p[0]!, b = p[1]!;
    return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31);
  }

  /// En la red local el servidor de desarrollo solo habla http: si se escribió https, se corrige.
  static String alternativaHttp(String url) =>
      url.startsWith('https://') && esRedLocal(url) ? url.replaceFirst('https://', 'http://') : url;

  Map<String, String> get _cabeceras => {
        'Content-Type': 'application/json; charset=utf-8',
        'Accept': 'application/json',
        if (token != null) 'Authorization': 'Token $token',
      };

  static final _controlInvisible = RegExp(r'[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F​-‍﻿]');

  /// Quita caracteres de control invisibles que algunos teclados (p. ej. el del emulador) agregan al texto.
  static dynamic limpiar(dynamic v) {
    if (v is String) return v.replaceAll(_controlInvisible, '');
    if (v is Map) return v.map((k, e) => MapEntry(k, limpiar(e)));
    if (v is List) return v.map(limpiar).toList();
    return v;
  }

  Future<(int, dynamic)> _crudo(String metodo, String ruta, [Map<String, dynamic>? cuerpo]) async {
    cuerpo = cuerpo == null ? null : Map<String, dynamic>.from(limpiar(cuerpo) as Map);
    final uri = Uri.parse('$baseUrl/api/$ruta');
    try {
      final http.Response r;
      switch (metodo) {
        case 'GET':
          r = await _http.get(uri, headers: _cabeceras).timeout(_limite);
        default:
          r = await _http.post(uri, headers: _cabeceras, body: jsonEncode(cuerpo ?? {})).timeout(_limite);
      }
      final texto = utf8.decode(r.bodyBytes);
      final datos = texto.isEmpty ? null : jsonDecode(texto);
      return (r.statusCode, datos);
    } on TimeoutException {
      throw ApiError('tiempo_agotado', esRedLocal(baseUrl)
          ? 'El PC no respondió. Verifique que el teléfono esté en la misma red Wi-Fi que el PC y que la IP sea la correcta.'
          : 'El servidor no respondió a tiempo. Revise la conexión a internet.');
    } on SocketException {
      throw ApiError('sin_conexion', esRedLocal(baseUrl)
          ? 'No se pudo conectar con el PC. Verifique la IP, que el servidor esté iniciado con '
              '"runserver 0.0.0.0:8000" y que el teléfono esté en el mismo Wi-Fi (no en una red de invitados).'
          : 'No se pudo conectar con el servidor. Revise la conexión y la dirección configurada.');
    } on HandshakeException {
      throw ApiError('ssl', 'No se pudo establecer una conexión segura con el servidor.');
    } on http.ClientException {
      throw ApiError('sin_conexion', 'No se pudo conectar con el servidor.');
    } on FormatException {
      throw ApiError('respuesta_invalida', 'La dirección configurada no corresponde al servidor del Sistema de Trazabilidad para Llaves ATM.');
    }
  }

  Future<dynamic> _pedir(String metodo, String ruta, [Map<String, dynamic>? cuerpo]) async {
    final (status, datos) = await _crudo(metodo, ruta, cuerpo);
    if (status >= 200 && status < 300) return datos;
    if (datos is Map && datos['error'] is Map) {
      final e = datos['error'] as Map;
      throw ApiError((e['codigo'] ?? 'error').toString(), (e['mensaje'] ?? 'Error del servidor.').toString(), status);
    }
    if (status == 401) throw ApiError('no_autenticado', 'La sesión expiró. Ingrese nuevamente.', status);
    throw ApiError('error_$status', 'Error inesperado del servidor ($status).', status);
  }

  // --- Conexión y sesión --------------------------------------------------
  Future<void> probarConexion() async {
    final datos = await _pedir('GET', 'salud');
    if (datos is! Map || datos['servicio'] != 'trazabilidad-llaves-atm') {
      throw ApiError('respuesta_invalida', 'La dirección no corresponde al servidor del Sistema de Trazabilidad para Llaves ATM.');
    }
  }

  Future<(String, Usuario, Turno?)> login(String usuario, String clave) async {
    final d = await _pedir('POST', 'auth/login', {'usuario': usuario, 'password': clave}) as Map<String, dynamic>;
    return (
      d['token'] as String,
      Usuario.json(d['usuario']),
      d['turno_activo'] == null ? null : Turno.json(d['turno_activo']),
    );
  }

  Future<void> logout() async {
    try {
      await _pedir('POST', 'auth/logout');
    } catch (_) {}
  }

  Future<(Usuario, Turno?, ConfigServidor)> yo() async {
    final d = await _pedir('GET', 'auth/me') as Map<String, dynamic>;
    return (
      Usuario.json(d['usuario']),
      d['turno_activo'] == null ? null : Turno.json(d['turno_activo']),
      ConfigServidor.json(d['configuracion'] as Map<String, dynamic>?),
    );
  }

  // --- Turnos ---------------------------------------------------------------
  Future<List<Usuario>> supervisores() async =>
      (await _pedir('GET', 'supervisores') as List).map((e) => Usuario.json(e)).toList();

  Future<Turno> iniciarTurno(int idSupervisor, String placa) async {
    final d = await _pedir('POST', 'turnos/iniciar', {'id_supervisor': idSupervisor, 'placa': placa});
    return Turno.json(d['turno_activo']);
  }

  Future<Turno> finalizarTurno() async => Turno.json((await _pedir('POST', 'turnos/finalizar'))['turno']);

  // --- Llaveros -----------------------------------------------------------
  Future<ConsultaLlavero> consultarLlavero(String codigo) async =>
      ConsultaLlavero.json(await _pedir('GET', 'llaveros/${Uri.encodeComponent((limpiar(codigo) as String).trim())}'));

  Future<List<Custodia>> misLlaveros() async =>
      (await _pedir('GET', 'llaveros/mios') as List).map((e) => Custodia.json(e)).toList();

  Future<Custodia> retirar(String codigo) async =>
      Custodia.json((await _pedir('POST', 'llaveros/retirar', {'codigo': codigo}))['custodia']);

  /// Solicita la devolución: queda esperando la recepción del tesorero (el llavero sigue a su nombre).
  Future<Custodia> devolver(String codigo, String resultado, String? observacion) async =>
      Custodia.json((await _pedir('POST', 'llaveros/devolver', {
        'codigo': codigo,
        'resultado': resultado,
        if (observacion != null && observacion.trim().isNotEmpty) 'observacion': observacion.trim(),
      }))['custodia']);

  /// Reporta la pérdida de un llavero de su custodia. Devuelve el número de incidencia creada.
  Future<int> reportarExtravio(String codigo, String descripcion) async =>
      ((await _pedir('POST', 'llaveros/extravio', {'codigo': codigo, 'descripcion': descripcion})) as Map)['id_incidencia'] as int;

  Future<Custodia> cancelarDevolucion(String codigo) async =>
      Custodia.json((await _pedir('POST', 'llaveros/devolver/cancelar', {'codigo': codigo}))['custodia']);

  // --- Traspasos ----------------------------------------------------------
  Future<List<Usuario>> vigilantesEnTurno() async =>
      (await _pedir('GET', 'vigilantes/en-turno') as List).map((e) => Usuario.json(e)).toList();

  /// Huella GPS que acompaña a la entrega y a la recepción.
  static Map<String, dynamic> _huella(LecturaGps gps) => {
        'latitud': gps.latitud,
        'longitud': gps.longitud,
        'precision': gps.precision,
        'ubicacion_simulada': gps.simulada,
        'antiguedad_gps_seg': gps.antiguedadSeg,
      };

  Future<Traspaso> crearTraspaso(List<String> codigos, int idReceptor, LecturaGps gps, {int? idOrden}) async =>
      Traspaso.json(await _pedir('POST', 'traspasos', {
        'codigos': codigos,
        'id_receptor': idReceptor,
        if (idOrden != null) 'id_orden': idOrden,
        ..._huella(gps),
      }));

  /// Traspasos programados por tesorería donde participo (entregar o recibir).
  Future<List<OrdenTraspaso>> ordenesTraspaso() async =>
      (await _pedir('GET', 'traspasos/ordenes') as List).map((e) => OrdenTraspaso.json(e)).toList();

  Future<Traspaso> estadoTraspaso(int id) async => Traspaso.json(await _pedir('GET', 'traspasos/$id'));

  Future<Traspaso> cancelarTraspaso(int id) async => Traspaso.json(await _pedir('POST', 'traspasos/$id/cancelar'));

  Future<Traspaso> consultarTraspaso(String token) async =>
      Traspaso.json(await _pedir('POST', 'traspasos/consultar', {'token': token}));

  /// Si la geocerca rechaza, el servidor responde 409 con el resultado (no es un error de formato).
  /// [metodoLectura]: 'camara', 'manual' o 'pegado' (cómo se obtuvo el código del QR).
  Future<ResultadoConfirmacion> confirmarTraspaso(String token, LecturaGps gps, String metodoLectura) async {
    final (status, datos) = await _crudo('POST', 'traspasos/confirmar', {
      'token': token,
      ..._huella(gps),
      'metodo_lectura': metodoLectura,
    });
    if (datos is Map<String, dynamic> && datos.containsKey('aceptado')) return ResultadoConfirmacion.json(datos);
    if (datos is Map && datos['error'] is Map) {
      final e = datos['error'] as Map;
      throw ApiError((e['codigo'] ?? 'error').toString(), (e['mensaje'] ?? 'Error.').toString(), status);
    }
    throw ApiError('error_$status', 'Error inesperado del servidor ($status).', status);
  }

  // --- Historial ----------------------------------------------------------
  Future<List<Movimiento>> movimientos() async =>
      (await _pedir('GET', 'movimientos') as List).map((e) => Movimiento.json(e)).toList();
}
