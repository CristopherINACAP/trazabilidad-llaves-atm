import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../modelos.dart';

/// Notificaciones del teléfono para los traspasos programados por tesorería.
/// Se muestran cuando la app (abierta o minimizada) detecta una orden nueva al consultar al servidor.
class Avisos {
  static final _plugin = FlutterLocalNotificationsPlugin();
  static bool _listo = false;

  static const _canal = AndroidNotificationDetails(
    'traspasos_programados',
    'Traspasos programados',
    channelDescription: 'Avisos de traspasos de llaveros programados por tesorería',
    importance: Importance.high,
    priority: Priority.high,
    category: AndroidNotificationCategory.message,
  );

  /// Prepara el canal y pide permiso de notificaciones (Android 13 o superior). Nunca lanza errores.
  static Future<void> iniciar() async {
    try {
      await _plugin.initialize(
        settings: const InitializationSettings(android: AndroidInitializationSettings('@mipmap/ic_launcher')),
      );
      await _plugin
          .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
          ?.requestNotificationsPermission();
      _listo = true;
    } catch (_) {
      _listo = false;
    }
  }

  static String _codigos(OrdenTraspaso o) => o.llaveros.map((l) => l.codigo).join(', ');

  /// Aviso de una orden nueva, con el detalle: llaveros, quién entrega y quién recibe.
  static Future<void> nuevaOrden(OrdenTraspaso o) async {
    if (!_listo) return;
    final titulo = o.entrego ? 'Entregue llaveros a ${o.destino.nombre}' : 'Reciba llaveros de ${o.origen.nombre}';
    final cuerpo = '${o.llaveros.length == 1 ? 'Llavero' : 'Llaveros'}: ${_codigos(o)}. '
        '${o.origen.primerNombre} → ${o.destino.primerNombre}. Programado por tesorería.';
    try {
      await _plugin.show(
        id: o.id,
        title: titulo,
        body: cuerpo,
        notificationDetails: const NotificationDetails(android: _canal),
        payload: 'orden:${o.id}',
      );
    } catch (_) {
      // sin permiso de notificaciones: el aviso igual aparece dentro de la app
    }
  }
}
