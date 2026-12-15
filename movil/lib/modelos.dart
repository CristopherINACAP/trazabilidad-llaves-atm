/// Modelos de datos tal como los entrega la API REST de Django.
library;

DateTime? _fecha(dynamic v) => v == null ? null : DateTime.parse(v as String).toLocal();

class Usuario {
  final int id;
  final String nombre;
  final String nombreUsuario;
  final String rol;

  Usuario({required this.id, required this.nombre, required this.nombreUsuario, required this.rol});

  factory Usuario.json(Map<String, dynamic> j) => Usuario(
        id: j['id'] as int,
        nombre: j['nombre'] as String,
        nombreUsuario: (j['nombre_usuario'] ?? '') as String,
        rol: (j['rol'] ?? '') as String,
      );

  String get primerNombre => nombre.split(' ').first;

  String get iniciales {
    final partes = nombre.split(' ').where((p) => p.isNotEmpty).toList();
    if (partes.isEmpty) return '?';
    return (partes.first[0] + (partes.length > 1 ? partes[1][0] : '')).toUpperCase();
  }

  bool get esVigilante => rol == 'vigilante';
}

class Turno {
  final int id;
  final String estado;
  final String? placa;
  final DateTime fechaInicio;
  final DateTime? fechaFin;
  final Usuario? supervisor;
  /// Llaveros retirados desde tesorería en este turno y máximo permitido (los recibidos por traspaso no cuentan).
  final int retiros;
  final int maxRetiros;

  Turno({
    required this.id,
    required this.estado,
    this.placa,
    required this.fechaInicio,
    this.fechaFin,
    this.supervisor,
    this.retiros = 0,
    this.maxRetiros = 10,
  });

  bool get limiteRetiros => retiros >= maxRetiros;

  factory Turno.json(Map<String, dynamic> j) => Turno(
        id: j['id'] as int,
        estado: j['estado'] as String,
        placa: j['placa'] as String?,
        fechaInicio: _fecha(j['fecha_inicio'])!,
        fechaFin: _fecha(j['fecha_fin']),
        supervisor: j['supervisor'] == null ? null : Usuario.json(j['supervisor']),
        retiros: (j['retiros'] ?? 0) as int,
        maxRetiros: (j['max_retiros'] ?? 10) as int,
      );
}

class Llavero {
  final int id;
  final String codigo;
  final String? descripcion;
  final String? zona;
  final String estado;

  Llavero({required this.id, required this.codigo, this.descripcion, this.zona, required this.estado});

  factory Llavero.json(Map<String, dynamic> j) => Llavero(
        id: j['id'] as int,
        codigo: j['codigo'] as String,
        descripcion: j['descripcion'] as String?,
        zona: j['zona'] as String?,
        estado: j['estado'] as String,
      );
}

class ConsultaLlavero {
  final Llavero llavero;
  final Usuario? custodio;
  final bool esMio;
  final bool disponible;

  ConsultaLlavero({required this.llavero, this.custodio, required this.esMio, required this.disponible});

  factory ConsultaLlavero.json(Map<String, dynamic> j) => ConsultaLlavero(
        llavero: Llavero.json(j['llavero']),
        custodio: j['custodio'] == null ? null : Usuario.json(j['custodio']),
        esMio: j['es_mio'] as bool,
        disponible: j['disponible'] as bool,
      );
}

class Custodia {
  final int id;
  final Llavero llavero;
  final DateTime desde;
  final int? idTraspasoPendiente;
  /// Devolución solicitada que espera la recepción del tesorero en la web.
  final bool devolucionPendiente;
  final DateTime? devolucionSolicitadaEn;

  Custodia({
    required this.id,
    required this.llavero,
    required this.desde,
    this.idTraspasoPendiente,
    this.devolucionPendiente = false,
    this.devolucionSolicitadaEn,
  });

  factory Custodia.json(Map<String, dynamic> j) => Custodia(
        id: j['id'] as int,
        llavero: Llavero.json(j['llavero']),
        desde: _fecha(j['desde'])!,
        idTraspasoPendiente: j['id_traspaso_pendiente'] as int?,
        devolucionPendiente: (j['devolucion_pendiente'] ?? false) as bool,
        devolucionSolicitadaEn: _fecha(j['devolucion_solicitada_en']),
      );

  /// Disponible para operar (traspasar o devolver): sin traspaso ni devolución en curso.
  bool get libre => idTraspasoPendiente == null && !devolucionPendiente;
}

class Traspaso {
  final int id;
  final String estado;
  final Usuario emisor;
  final Usuario receptor;
  final DateTime fechaSolicitud;
  final DateTime? fechaConfirmacion;
  final DateTime expiraEn;
  final double? distanciaMetros;
  final String? observacion;
  final List<Llavero> llaveros;
  final String? token;

  Traspaso({
    required this.id,
    required this.estado,
    required this.emisor,
    required this.receptor,
    required this.fechaSolicitud,
    this.fechaConfirmacion,
    required this.expiraEn,
    this.distanciaMetros,
    this.observacion,
    required this.llaveros,
    this.token,
  });

  factory Traspaso.json(Map<String, dynamic> j) => Traspaso(
        id: j['id'] as int,
        estado: j['estado'] as String,
        emisor: Usuario.json(j['emisor']),
        receptor: Usuario.json(j['receptor']),
        fechaSolicitud: _fecha(j['fecha_solicitud'])!,
        fechaConfirmacion: _fecha(j['fecha_confirmacion']),
        expiraEn: _fecha(j['expira_en'])!,
        distanciaMetros: (j['distancia_metros'] as num?)?.toDouble(),
        observacion: j['observacion'] as String?,
        llaveros: (j['llaveros'] as List).map((e) => Llavero.json(e)).toList(),
        token: j['token'] as String?,
      );
}

/// Traspaso programado por el tesorero en el panel web. Sin una orden vigente no se habilita el traspaso por QR.
class OrdenTraspaso {
  final int id;
  /// 'entregar' (soy el vigilante de origen) o 'recibir' (soy el de destino).
  final String rol;
  final Usuario origen;
  final Usuario destino;
  final Usuario? tesorero;
  final List<Llavero> llaveros;
  final DateTime creadaEn;
  final DateTime venceEn;
  final String? observacion;

  OrdenTraspaso({
    required this.id,
    required this.rol,
    required this.origen,
    required this.destino,
    this.tesorero,
    required this.llaveros,
    required this.creadaEn,
    required this.venceEn,
    this.observacion,
  });

  bool get entrego => rol == 'entregar';

  factory OrdenTraspaso.json(Map<String, dynamic> j) => OrdenTraspaso(
        id: j['id'] as int,
        rol: (j['rol'] ?? '') as String,
        origen: Usuario.json(j['origen']),
        destino: Usuario.json(j['destino']),
        tesorero: j['tesorero'] == null ? null : Usuario.json(j['tesorero']),
        llaveros: (j['llaveros'] as List).map((e) => Llavero.json(e)).toList(),
        creadaEn: _fecha(j['creada_en'])!,
        venceEn: _fecha(j['vence_en'])!,
        observacion: j['observacion'] as String?,
      );
}

class ResultadoConfirmacion {
  final bool aceptado;
  final String mensaje;
  final double distancia;
  final Traspaso traspaso;

  ResultadoConfirmacion({required this.aceptado, required this.mensaje, required this.distancia, required this.traspaso});

  factory ResultadoConfirmacion.json(Map<String, dynamic> j) => ResultadoConfirmacion(
        aceptado: j['aceptado'] as bool,
        mensaje: j['mensaje'] as String,
        distancia: (j['distancia_metros'] as num).toDouble(),
        traspaso: Traspaso.json(j['traspaso']),
      );
}

class Movimiento {
  final int id;
  final DateTime fecha;
  final String tipo;
  final String tipoEtiqueta;
  final Llavero llavero;
  final Usuario? origen;
  final Usuario? destino;
  final String? resultado;
  final int? idTurno;

  Movimiento({
    required this.id,
    required this.fecha,
    required this.tipo,
    required this.tipoEtiqueta,
    required this.llavero,
    this.origen,
    this.destino,
    this.resultado,
    this.idTurno,
  });

  factory Movimiento.json(Map<String, dynamic> j) => Movimiento(
        id: j['id'] as int,
        fecha: _fecha(j['fecha'])!,
        tipo: j['tipo'] as String,
        tipoEtiqueta: (j['tipo_etiqueta'] ?? j['tipo']) as String,
        llavero: Llavero.json(j['llavero']),
        origen: j['origen'] == null ? null : Usuario.json(j['origen']),
        destino: j['destino'] == null ? null : Usuario.json(j['destino']),
        resultado: j['resultado'] as String?,
        idTurno: j['id_turno'] as int?,
      );
}

class ConfigServidor {
  final double radioGeocerca;
  final double precisionMaxima;
  final int ttlTraspaso;
  /// Si el servidor acepta el código del QR escrito o pegado (queda con alerta). En producción: falso.
  final bool permitirCodigoManual;
  /// El traspaso exige una orden previa del tesorero (siempre en operación).
  final bool traspasoRequiereOrden;

  const ConfigServidor(
      {this.radioGeocerca = 100, this.precisionMaxima = 50, this.ttlTraspaso = 120, this.permitirCodigoManual = true, this.traspasoRequiereOrden = true});

  factory ConfigServidor.json(Map<String, dynamic>? j) => j == null
      ? const ConfigServidor()
      : ConfigServidor(
          radioGeocerca: (j['geocerca_radio_metros'] as num).toDouble(),
          precisionMaxima: (j['precision_max_metros'] as num).toDouble(),
          ttlTraspaso: (j['traspaso_ttl_segundos'] as num).toInt(),
          permitirCodigoManual: (j['permitir_codigo_manual'] ?? true) as bool,
          traspasoRequiereOrden: (j['traspaso_requiere_orden'] ?? true) as bool,
        );
}
