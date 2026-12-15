import 'package:flutter_test/flutter_test.dart';
import 'package:custodia_atm/modelos.dart';
import 'package:custodia_atm/servicios/ubicacion.dart';

void main() {
  test('La lectura GPS informa su antigüedad y si es simulada', () {
    final gps = LecturaGps(-33.44, -70.66, 8,
        simulada: true, fecha: DateTime.now().subtract(const Duration(seconds: 12)));
    expect(gps.simulada, isTrue);
    expect(gps.antiguedadSeg, inInclusiveRange(12, 13));
    // Un reloj adelantado no produce antigüedades negativas.
    expect(LecturaGps(0, 0, 5, fecha: DateTime.now().add(const Duration(seconds: 30))).antiguedadSeg, 0);
  });

  test('La configuración del servidor indica si se permite el código manual', () {
    final base = {'geocerca_radio_metros': 100, 'precision_max_metros': 50, 'traspaso_ttl_segundos': 120};
    expect(ConfigServidor.json(base).permitirCodigoManual, isTrue);
    expect(ConfigServidor.json({...base, 'permitir_codigo_manual': false}).permitirCodigoManual, isFalse);
    expect(const ConfigServidor().permitirCodigoManual, isTrue);
  });
}
