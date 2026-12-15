import 'package:flutter_test/flutter_test.dart';
import 'package:custodia_atm/servicios/lector_zebra.dart';

void main() {
  test('Distingue un QR de traspaso de un código de llavero leído con el gatillo', () {
    expect(LectorZebra.esTokenTraspaso('123:1xVFNs:cvPbV1jhWHDl4CPKvNvtBwPE0Mru1pgRevQ-frUiX48'), isTrue);
    expect(LectorZebra.esTokenTraspaso('ATM-CEN-001'), isFalse);
    expect(LectorZebra.esTokenTraspaso('LLV-1'), isFalse);
    expect(LectorZebra.esTokenTraspaso('12:ab'), isFalse);
  });

  test('Sin lector Zebra (pruebas, teléfonos comunes) la app sigue funcionando', () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    expect(await LectorZebra.iniciar(), isFalse);
    expect(LectorZebra.disponible, isFalse);
  });
}
