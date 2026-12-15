"""Réplica, SOLO PARA PRUEBAS, de los objetos que la base Supabase ejecuta por sí misma.

La base de pruebas (SQLite) se crea desde los modelos y no tiene los triggers ni
la función de Supabase. Aquí se reproducen fielmente para que las pruebas
ejerciten el mismo comportamiento:

- trigger_movimiento_inicio_custodia  -> trigger SQLite equivalente.
- atm_interno.confirmar_traspaso(id)   -> traducción a Python de la función PL/pgSQL.

El código de producción NO usa este módulo.
"""
from django.db import connection
from django.utils import timezone

from core.models import Custodia, Llavero, Movimiento, Traspaso, TraspasoLlavero, Turno, TurnoLlavero

TRIGGER_INICIO_CUSTODIA_SQLITE = """
CREATE TRIGGER IF NOT EXISTS trigger_movimiento_inicio_custodia
AFTER INSERT ON custodia
BEGIN
    INSERT INTO movimiento (id_llavero, id_usuario_actor, id_usuario_responsable, id_turno,
                            tipo, descripcion, fecha_movimiento)
    VALUES (NEW.id_llavero, NULL, NEW.id_usuario, NEW.id_turno,
            'inicio_custodia', 'Inicio de custodia registrado automaticamente', NEW.fecha_inicio);
END;
"""


def instalar(conexion):
    if conexion.vendor == "sqlite":
        with conexion.cursor() as cursor:
            cursor.execute(TRIGGER_INICIO_CUSTODIA_SQLITE)


class ErrorFuncionBD(Exception):
    """Equivale al RAISE EXCEPTION de la función PL/pgSQL."""


def confirmar_traspaso(id_traspaso):
    """Traducción paso a paso de atm_interno.confirmar_traspaso (ver diagnóstico)."""
    from django.db import DatabaseError

    def fallar(msg):
        raise DatabaseError(msg)

    traspaso = Traspaso.objects.select_for_update().filter(pk=id_traspaso).first()
    if traspaso is None:
        fallar("No existe el traspaso solicitado")
    if traspaso.estado != "pendiente":
        fallar("El traspaso no esta pendiente")

    turno_receptor = (Turno.objects.select_for_update()
                      .filter(vigilante_id=traspaso.usuario_recibe_id, estado="en_curso",
                              vigilante__rol="vigilante", vigilante__activo=True)
                      .order_by("-fecha_inicio").first())
    if turno_receptor is None:
        fallar("Receptor sin turno activo")

    ids = list(TraspasoLlavero.objects.filter(traspaso=traspaso).values_list("llavero_id", flat=True))
    if not ids:
        fallar("El traspaso no tiene llaveros")
    list(Llavero.objects.select_for_update().filter(pk__in=ids).order_by("pk"))

    validos = Custodia.objects.filter(llavero_id__in=ids, fecha_fin__isnull=True,
                                      usuario_id=traspaso.usuario_entrega_id,
                                      turno__vigilante_id=traspaso.usuario_entrega_id).count()
    if validos != len(ids):
        fallar("El usuario que entrega no tiene todas las custodias")

    fecha = timezone.now()
    cerrados = Custodia.objects.filter(llavero_id__in=ids, fecha_fin__isnull=True,
                                       usuario_id=traspaso.usuario_entrega_id).update(fecha_fin=fecha)
    if cerrados != len(ids):
        fallar("No se pudieron cerrar todas las custodias")

    for id_llavero in ids:
        TurnoLlavero.objects.get_or_create(turno=turno_receptor, llavero_id=id_llavero,
                                           defaults={"fecha_asignacion": fecha})
    for id_llavero in ids:  # dispara el trigger de inicio_custodia, como en la base real
        Custodia.objects.create(llavero_id=id_llavero, usuario_id=traspaso.usuario_recibe_id, turno=turno_receptor,
                                fecha_inicio=fecha, observacion="Custodia recibida mediante traspaso")
    Traspaso.objects.filter(pk=traspaso.pk).update(estado="confirmado", fecha_confirmacion=fecha)
    for id_llavero in ids:
        Movimiento.objects.create(llavero_id=id_llavero, usuario_actor=None, usuario_responsable_id=traspaso.usuario_recibe_id,
                                  turno=turno_receptor, traspaso=traspaso, tipo="traspaso_confirmado",
                                  descripcion="Traspaso confirmado mediante funcion interna", fecha_movimiento=fecha)
    return "Traspaso confirmado correctamente"


def usando_postgres():
    return connection.vendor == "postgresql"
