import 'package:flutter/material.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../servicios/api.dart';
import '../widgets/comunes.dart';

/// Configuración de la dirección del servidor (se puede cambiar sin recompilar la app).
class ServidorPantalla extends StatefulWidget {
  const ServidorPantalla({super.key});

  @override
  State<ServidorPantalla> createState() => _ServidorPantallaState();
}

class _ServidorPantallaState extends State<ServidorPantalla> {
  final _url = TextEditingController();
  bool _probando = false;
  bool? _ok;
  String? _mensaje;

  @override
  void initState() {
    super.initState();
    _url.text = Estado.leer(context).url ?? '';
  }

  @override
  void dispose() {
    _url.dispose();
    super.dispose();
  }

  Future<void> _probar({bool guardar = false}) async {
    var url = ApiCliente.normalizarUrl(_url.text);
    // Servidor en la red local (PC de desarrollo): siempre http, aunque se haya escrito https.
    final corregida = ApiCliente.alternativaHttp(url);
    if (corregida != url) {
      url = corregida;
      _url.text = url;
    }
    if (url.length < 10) {
      setState(() {
        _ok = false;
        _mensaje = 'Ingrese la dirección completa del servidor.';
      });
      return;
    }
    setState(() {
      _probando = true;
      _ok = null;
      _mensaje = null;
    });
    try {
      await ApiCliente(baseUrl: url).probarConexion();
      setState(() {
        _ok = true;
        _mensaje = 'Conexión exitosa con el Sistema de Trazabilidad para Llaves ATM.';
      });
      if (guardar && mounted) await Estado.leer(context).configurarServidor(url);
    } on ApiError catch (e) {
      setState(() {
        _ok = false;
        _mensaje = e.mensaje;
      });
    } finally {
      if (mounted) setState(() => _probando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final estado = Estado.de(context);
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(gradient: Paleta.degradadoMarca),
        child: SafeArea(
          child: ListView(padding: const EdgeInsets.all(24), children: [
            if (estado.url != null)
              Align(
                alignment: Alignment.centerLeft,
                child: IconButton(
                  onPressed: estado.volverDeServidor,
                  icon: const Icon(Icons.arrow_back, color: Colors.white),
                ),
              ),
            const SizedBox(height: 24),
            const Icon(Icons.dns_rounded, color: Colors.white, size: 56),
            const SizedBox(height: 16),
            const Text('Conexión al servidor',
                textAlign: TextAlign.center, style: TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Text('Ingrese la dirección entregada por el administrador del sistema.',
                textAlign: TextAlign.center, style: TextStyle(color: Colors.white.withValues(alpha: .8))),
            const SizedBox(height: 28),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  TextField(
                    controller: _url,
                    keyboardType: TextInputType.url,
                    autocorrect: false,
                    decoration: const InputDecoration(
                      labelText: 'Dirección del servidor',
                      hintText: '192.168.1.15:8000  o  usuario.pythonanywhere.com',
                      prefixIcon: Icon(Icons.link),
                    ),
                  ),
                  if (_mensaje != null) ...[
                    const SizedBox(height: 14),
                    Row(children: [
                      Icon(_ok == true ? Icons.check_circle : Icons.error_outline,
                          color: _ok == true ? Paleta.verde : Paleta.rojo, size: 20),
                      const SizedBox(width: 8),
                      Expanded(
                          child: Text(_mensaje!,
                              style: TextStyle(color: _ok == true ? Paleta.verde : Paleta.rojo, fontSize: 13))),
                    ]),
                  ],
                  const SizedBox(height: 18),
                  OutlinedButton.icon(
                    onPressed: _probando ? null : () => _probar(),
                    icon: const Icon(Icons.wifi_tethering),
                    label: const Text('Probar conexión'),
                  ),
                  const SizedBox(height: 10),
                  FilledButton.icon(
                    onPressed: _probando ? null : () => _probar(guardar: true),
                    icon: _probando
                        ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                        : const Icon(Icons.save_outlined),
                    label: const Text('Guardar y continuar'),
                  ),
                ]),
              ),
            ),
            const SizedBox(height: 16),
            Text('Red local: http://IP-del-PC:8000 (mismo Wi-Fi y servidor iniciado con 0.0.0.0:8000).\n'
                'Internet: https://usuario.pythonanywhere.com',
                textAlign: TextAlign.center, style: TextStyle(color: Colors.white.withValues(alpha: .6), fontSize: 12)),
          ]),
        ),
      ),
    );
  }
}

/// Atajo para mostrar errores breves desde esta pantalla.
void avisar(BuildContext context, String texto) => mostrarError(context, ApiError('aviso', texto));
