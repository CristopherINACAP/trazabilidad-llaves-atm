import 'package:geolocator/geolocator.dart';

class LecturaGps {
  final double latitud;
  final double longitud;
  final double precision;
  /// Android informa si la posición viene de una app de ubicación simulada ("mock location").
  final bool simulada;
  /// Momento en que el GPS tomó la lectura (para informar su antigüedad al servidor).
  final DateTime fecha;

  LecturaGps(this.latitud, this.longitud, this.precision, {this.simulada = false, DateTime? fecha})
      : fecha = fecha ?? DateTime.now();

  /// Segundos transcurridos desde la lectura hasta ahora.
  int get antiguedadSeg {
    final s = DateTime.now().difference(fecha).inSeconds;
    return s < 0 ? 0 : s;
  }
}

class UbicacionError implements Exception {
  final String mensaje;
  final bool abrirAjustes;

  UbicacionError(this.mensaje, {this.abrirAjustes = false});

  @override
  String toString() => mensaje;
}

/// Obtiene la ubicación del teléfono. La geocerca la valida el servidor;
/// aquí solo se busca la lectura más precisa posible.
class Ubicacion {
  static Future<void> _exigirPermisos() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw UbicacionError('El GPS está apagado. Actívelo para continuar.', abrirAjustes: true);
    }
    var permiso = await Geolocator.checkPermission();
    if (permiso == LocationPermission.denied) {
      permiso = await Geolocator.requestPermission();
    }
    if (permiso == LocationPermission.denied) {
      throw UbicacionError('Se necesita permiso de ubicación para validar el traspaso.');
    }
    if (permiso == LocationPermission.deniedForever) {
      throw UbicacionError('El permiso de ubicación está bloqueado. Habilítelo en los ajustes de la aplicación.',
          abrirAjustes: true);
    }
  }

  /// Toma hasta [intentos] lecturas y devuelve la más precisa; se detiene antes si ya cumple [precisionObjetivo].
  static Future<LecturaGps> leer({
    double precisionObjetivo = 30,
    int intentos = 3,
    void Function(double precision)? alProgresar,
  }) async {
    await _exigirPermisos();
    Position? mejor;
    for (var i = 0; i < intentos; i++) {
      try {
        final p = await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(accuracy: LocationAccuracy.best, timeLimit: Duration(seconds: 15)),
        );
        if (mejor == null || p.accuracy < mejor.accuracy) mejor = p;
        alProgresar?.call(mejor.accuracy);
        if (mejor.accuracy <= precisionObjetivo) break;
      } catch (_) {
        // reintenta; si todas fallan se informa abajo
      }
    }
    if (mejor == null) {
      throw UbicacionError('No se pudo obtener la ubicación. Salga a un lugar más abierto e intente nuevamente.');
    }
    return LecturaGps(mejor.latitude, mejor.longitude, mejor.accuracy,
        simulada: mejor.isMocked, fecha: mejor.timestamp.toLocal());
  }

  static Future<void> abrirAjustes() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      await Geolocator.openLocationSettings();
    } else {
      await Geolocator.openAppSettings();
    }
  }
}
