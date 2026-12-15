import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../app/estado.dart';
import '../app/tema.dart';
import '../servicios/api.dart';

class LoginPantalla extends StatefulWidget {
  const LoginPantalla({super.key});

  @override
  State<LoginPantalla> createState() => _LoginPantallaState();
}

class _LoginPantallaState extends State<LoginPantalla> {
  final _usuario = TextEditingController();
  final _clave = TextEditingController();
  bool _verClave = false;
  bool _enviando = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _usuario.text = Estado.leer(context).ultimoUsuario ?? '';
  }

  @override
  void dispose() {
    _usuario.dispose();
    _clave.dispose();
    super.dispose();
  }

  Future<void> _ingresar() async {
    if (_usuario.text.trim().isEmpty || _clave.text.isEmpty) {
      setState(() => _error = 'Ingrese usuario y contraseña.');
      return;
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _enviando = true;
      _error = null;
    });
    try {
      await Estado.leer(context).ingresar(_usuario.text, _clave.text);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.mensaje);
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }


  @override
  Widget build(BuildContext context) {
    final estado = Estado.de(context);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Scaffold(
        backgroundColor: Paleta.marino,
        body: LayoutBuilder(
          builder: (context, caja) => SingleChildScrollView(
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: caja.maxHeight),
              child: IntrinsicHeight(
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  // Marca
                  SafeArea(
                    bottom: false,
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(24, 8, 8, 0),
                      child: Row(children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(99),
                            border: Border.all(color: Colors.white.withValues(alpha: .18)),
                          ),
                          child: Row(mainAxisSize: MainAxisSize.min, children: [
                            Icon(Icons.shield_outlined, size: 14, color: Colors.white.withValues(alpha: .7)),
                            const SizedBox(width: 6),
                            Text('Acceso de vigilantes',
                                style: TextStyle(color: Colors.white.withValues(alpha: .7), fontSize: 12)),
                          ]),
                        ),
                        const Spacer(),
                        IconButton(
                          tooltip: 'Configurar servidor',
                          onPressed: estado.editarServidor,
                          icon: Icon(Icons.settings_outlined, color: Colors.white.withValues(alpha: .8)),
                        ),
                      ]),
                    ),
                  ),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(28, 24, 28, 28),
                      child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.center, children: [
                        Container(
                          width: 72,
                          height: 72,
                          decoration: BoxDecoration(
                            color: Paleta.azul, boxShadow: [BoxShadow(color: Paleta.azul.withValues(alpha: .35), blurRadius: 28, offset: const Offset(0, 10))],
                            borderRadius: BorderRadius.circular(20),
                          ),
                          child: const Icon(Icons.key_rounded, color: Colors.white, size: 38),
                        ),
                        const SizedBox(height: 22),
                        Text('SISTEMA DE TRAZABILIDAD PARA', textAlign: TextAlign.center,
                            style: TextStyle(color: Colors.white.withValues(alpha: .6), fontSize: 12, letterSpacing: 1.4)),
                        const SizedBox(height: 4),
                        const Text('Llaves ATM', textAlign: TextAlign.center,
                            style: TextStyle(color: Colors.white, fontSize: 34, fontWeight: FontWeight.w800, letterSpacing: -.6)),
                        const SizedBox(height: 10),
                        Text('Cada llavero, siempre con un responsable.', textAlign: TextAlign.center,
                            style: TextStyle(color: Colors.white.withValues(alpha: .7), fontSize: 15)),
                      ]),
                    ),
                  ),
                  // Formulario
                  Container(
                    decoration: const BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
                    ),
                    padding: EdgeInsets.fromLTRB(24, 28, 24, 20 + MediaQuery.of(context).padding.bottom),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      const Text('Iniciar sesión', textAlign: TextAlign.center, style: TextStyle(fontSize: 21, fontWeight: FontWeight.w800, letterSpacing: -.2)),
                      const SizedBox(height: 4),
                      const Text('Use las credenciales entregadas por su supervisor.', textAlign: TextAlign.center, style: TextStyle(color: Paleta.gris)),
                      const SizedBox(height: 22),
                      TextField(
                        controller: _usuario,
                        autocorrect: false,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(labelText: 'Usuario', prefixIcon: Icon(Icons.person_outline_rounded)),
                      ),
                      const SizedBox(height: 14),
                      TextField(
                        controller: _clave,
                        obscureText: !_verClave,
                        onSubmitted: (_) => _ingresar(),
                        decoration: InputDecoration(
                          labelText: 'Contraseña',
                          prefixIcon: const Icon(Icons.lock_outline_rounded),
                          suffixIcon: IconButton(
                            tooltip: _verClave ? 'Ocultar contraseña' : 'Mostrar contraseña',
                            onPressed: () => setState(() => _verClave = !_verClave),
                            icon: Icon(_verClave ? Icons.visibility_off_outlined : Icons.visibility_outlined),
                          ),
                        ),
                      ),
                      AnimatedSize(
                        duration: const Duration(milliseconds: 200),
                        child: _error == null
                            ? const SizedBox.shrink()
                            : Container(
                                margin: const EdgeInsets.only(top: 14),
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: Paleta.rojo.withValues(alpha: .07),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: Paleta.rojo.withValues(alpha: .25)),
                                ),
                                child: Row(children: [
                                  const Icon(Icons.error_outline_rounded, color: Paleta.rojo, size: 20),
                                  const SizedBox(width: 8),
                                  Expanded(child: Text(_error!, style: const TextStyle(color: Paleta.rojo))),
                                ]),
                              ),
                      ),
                      const SizedBox(height: 22),
                      FilledButton(
                        style: FilledButton.styleFrom(backgroundColor: Paleta.marino),
                        onPressed: _enviando ? null : _ingresar,
                        child: _enviando
                            ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
                            : const Text('Ingresar'),
                      ),
                      const SizedBox(height: 16),
                      Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                        const Icon(Icons.dns_outlined, size: 14, color: Paleta.gris),
                        const SizedBox(width: 6),
                        Flexible(
                          child: Text(estado.url ?? '',
                              overflow: TextOverflow.ellipsis, style: const TextStyle(color: Paleta.gris, fontSize: 12)),
                        ),
                      ]),
                    ]),
                  ),
                ]),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
