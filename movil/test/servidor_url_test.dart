import 'package:flutter_test/flutter_test.dart';
import 'package:custodia_atm/servicios/api.dart';

void main() {
  test('Una IP de la red local sin protocolo usa http', () {
    expect(ApiCliente.normalizarUrl('192.168.1.15:8000'), 'http://192.168.1.15:8000');
    expect(ApiCliente.normalizarUrl(' 10.0.2.2:8000/ '), 'http://10.0.2.2:8000');
    expect(ApiCliente.normalizarUrl('172.20.1.5:8000'), 'http://172.20.1.5:8000');
  });

  test('Un dominio de internet sin protocolo usa https', () {
    expect(ApiCliente.normalizarUrl('demo.pythonanywhere.com'), 'https://demo.pythonanywhere.com');
    expect(ApiCliente.normalizarUrl('172.40.1.5'), 'https://172.40.1.5');
  });

  test('https escrito para una IP local se corrige a http', () {
    expect(ApiCliente.alternativaHttp('https://192.168.1.15:8000'), 'http://192.168.1.15:8000');
    expect(ApiCliente.alternativaHttp('https://demo.pythonanywhere.com'), 'https://demo.pythonanywhere.com');
  });

  test('El prefijo vacío no cuenta como dirección', () {
    expect(ApiCliente.normalizarUrl('https://'), '');
  });
}
