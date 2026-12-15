import 'package:flutter/services.dart';

/// Lector de códigos de barras integrado de los handhelds Zebra (TC26 y similares) vía DataWedge.
///
/// En equipos sin DataWedge (teléfonos comunes, emulador) [disponible] es falso y la app usa la cámara;
/// aun así se escuchan lecturas, lo que permite simularlas con:
///   adb shell am broadcast -a com.custodiaatm.custodia_atm.LECTURA --es com.symbol.datawedge.data_string ATM-CEN-001
class LectorZebra {
  static const _metodos = MethodChannel('llaves_atm/lector');
  static const _eventos = EventChannel('llaves_atm/lector/lecturas');

  static bool disponible = false;
  static Stream<String>? _lecturas;

  /// Detecta DataWedge y crea/actualiza el perfil de la app. Nunca lanza errores.
  static Future<bool> iniciar() async {
    try {
      disponible = await _metodos.invokeMethod<bool>('configurar') ?? false;
    } catch (_) {
      disponible = false;
    }
    return disponible;
  }

  /// Lecturas del gatillo (texto del código leído). Un solo flujo compartido por toda la app.
  static Stream<String> get lecturas => _lecturas ??= _eventos
      .receiveBroadcastStream()
      .handleError((_) {}) // sin canal nativo (pruebas) no hay lecturas
      .map((e) => e.toString().trim())
      .where((s) => s.isNotEmpty)
      .asBroadcastStream();

  /// Un token de traspaso firmado tiene la forma "id:marca:firma"; un código de llavero no contiene ':'.
  static bool esTokenTraspaso(String valor) => RegExp(r'^\d+:[A-Za-z0-9_-]+:[A-Za-z0-9_-]+$').hasMatch(valor);
}
