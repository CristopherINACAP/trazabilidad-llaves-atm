import 'package:flutter_test/flutter_test.dart';
import 'package:custodia_atm/modelos.dart';

void main() {
  test('El turno informa los retiros y si se alcanzó el máximo', () {
    final base = {'id': 7, 'estado': 'en_curso', 'fecha_inicio': '2026-11-21T08:00:00Z'};
    final t = Turno.json({...base, 'retiros': 3, 'max_retiros': 10});
    expect((t.retiros, t.maxRetiros, t.limiteRetiros), (3, 10, false));
    expect(Turno.json({...base, 'retiros': 10, 'max_retiros': 10}).limiteRetiros, isTrue);
    // Servidor anterior sin estos campos: valores por defecto.
    expect(Turno.json(base).maxRetiros, 10);
  });
}
