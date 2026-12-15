import 'package:flutter_test/flutter_test.dart';
import 'package:custodia_atm/modelos.dart';

void main() {
  test('Lee la orden de traspaso programada por tesorería', () {
    final o = OrdenTraspaso.json({
      'id': 5,
      'estado': 'pendiente',
      'rol': 'entregar',
      'origen': {'id': 1, 'nombre': 'Juan Soto'},
      'destino': {'id': 2, 'nombre': 'Miguel Contreras'},
      'tesorero': {'id': 9, 'nombre': 'Patricia Fuentes'},
      'llaveros': [
        {'id': 10, 'codigo': 'ATM-CEN-001', 'estado': 'Asignado'},
        {'id': 11, 'codigo': 'ATM-CEN-002', 'estado': 'Asignado'},
      ],
      'creada_en': '2026-12-14T15:00:00Z',
      'vence_en': '2026-12-14T17:00:00Z',
      'observacion': 'Encontrarse en Providencia',
    });
    expect(o.entrego, isTrue);
    expect(o.destino.nombre, 'Miguel Contreras');
    expect(o.llaveros.map((l) => l.codigo), ['ATM-CEN-001', 'ATM-CEN-002']);
    expect(o.venceEn.isAfter(o.creadaEn), isTrue);
  });

  test('El servidor exige orden por defecto', () {
    expect(const ConfigServidor().traspasoRequiereOrden, isTrue);
    expect(ConfigServidor.json({'geocerca_radio_metros': 100, 'precision_max_metros': 50, 'traspaso_ttl_segundos': 120})
        .traspasoRequiereOrden, isTrue);
  });
}
