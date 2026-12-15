import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Persistencia local: la URL del servidor (preferencias) y el token (almacenamiento cifrado).
class Almacen {
  static const _claveUrl = 'url_servidor';
  static const _claveToken = 'token_api';
  static const _claveUltimoUsuario = 'ultimo_usuario';
  final _seguro = const FlutterSecureStorage();

  Future<String?> leerUrl() async => (await SharedPreferences.getInstance()).getString(_claveUrl);

  Future<void> guardarUrl(String url) async => (await SharedPreferences.getInstance()).setString(_claveUrl, url);

  Future<String?> leerUltimoUsuario() async => (await SharedPreferences.getInstance()).getString(_claveUltimoUsuario);

  Future<void> guardarUltimoUsuario(String u) async =>
      (await SharedPreferences.getInstance()).setString(_claveUltimoUsuario, u);

  Future<String?> leerToken() async {
    try {
      return await _seguro.read(key: _claveToken);
    } catch (_) {
      return null; // almacenamiento dañado tras reinstalar: se pide login nuevamente
    }
  }

  Future<void> guardarToken(String token) => _seguro.write(key: _claveToken, value: token);

  Future<void> borrarToken() async {
    try {
      await _seguro.delete(key: _claveToken);
    } catch (_) {}
  }
}
