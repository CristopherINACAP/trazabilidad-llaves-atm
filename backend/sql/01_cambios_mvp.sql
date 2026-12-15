-- =============================================================================
-- 01_cambios_mvp.sql  -  Cambios mínimos aprobados para el MVP.
--
-- Basado en el diagnóstico real de Supabase (2026-11-19). Lo que YA existía y
-- por lo tanto NO se toca: identity en PK, FK, custodia_llavero_activa_unica,
-- turno_vigilante_abierto_unico, llavero_codigo_key, traspaso_llavero_unico,
-- ubicacion_evento_unico, movimiento_traspaso_unico, triggers existentes y
-- atm_interno.confirmar_traspaso.
--
-- * Idempotente: puede ejecutarse más de una vez.
-- * Todo dentro de una transacción: si algo falla, no se aplica nada.
-- * No crea tablas de negocio, no modifica ni elimina datos existentes.
-- =============================================================================
BEGIN;

-- 1. Esquema para las tablas internas de Django (credenciales, sesiones, tokens).
--    No queda expuesto por la API REST de Supabase (solo se expone "public").
CREATE SCHEMA IF NOT EXISTS django;

-- 2. Rol 'administrador' (decisión aprobada). Se conservan 'supervisor' y 'vigilante'.
ALTER TABLE public.usuario DROP CONSTRAINT IF EXISTS usuario_rol_check;
ALTER TABLE public.usuario ADD CONSTRAINT usuario_rol_check
    CHECK (rol = ANY (ARRAY['supervisor'::text, 'vigilante'::text, 'administrador'::text]));

-- 3. Columnas nuevas (nullable: no afectan registros existentes).
ALTER TABLE public.traspaso   ADD COLUMN IF NOT EXISTS distancia_metros numeric(12,2);
ALTER TABLE public.movimiento ADD COLUMN IF NOT EXISTS resultado text;
ALTER TABLE public.movimiento DROP CONSTRAINT IF EXISTS movimiento_resultado_check;
ALTER TABLE public.movimiento ADD CONSTRAINT movimiento_resultado_check
    CHECK (resultado IS NULL OR resultado = ANY (ARRAY['conforme'::text, 'con_observacion'::text]));

-- 4. Índices de consulta para reportes y arqueo.
CREATE INDEX IF NOT EXISTS ix_movimiento_fecha ON public.movimiento (fecha_movimiento);
CREATE INDEX IF NOT EXISTS ix_movimiento_turno ON public.movimiento (id_turno);
CREATE INDEX IF NOT EXISTS ix_custodia_turno   ON public.custodia (id_turno);

-- 5. Historial inmutable: movimiento, ubicacion_traspaso y auditoria no admiten UPDATE ni DELETE.
--    (Verificado: ningún trigger ni función existente actualiza o borra estas tablas.)
CREATE OR REPLACE FUNCTION public.fn_historial_inmutable() RETURNS trigger
LANGUAGE plpgsql SET search_path TO '' AS $$
BEGIN
    RAISE EXCEPTION 'La tabla % es historial inmutable: % no permitido.', TG_TABLE_NAME, TG_OP;
END $$;

DROP TRIGGER IF EXISTS tr_movimiento_inmutable ON public.movimiento;
CREATE TRIGGER tr_movimiento_inmutable BEFORE UPDATE OR DELETE ON public.movimiento
    FOR EACH ROW EXECUTE FUNCTION public.fn_historial_inmutable();

DROP TRIGGER IF EXISTS tr_ubicacion_traspaso_inmutable ON public.ubicacion_traspaso;
CREATE TRIGGER tr_ubicacion_traspaso_inmutable BEFORE UPDATE OR DELETE ON public.ubicacion_traspaso
    FOR EACH ROW EXECUTE FUNCTION public.fn_historial_inmutable();

DROP TRIGGER IF EXISTS tr_auditoria_inmutable ON public.auditoria;
CREATE TRIGGER tr_auditoria_inmutable BEFORE UPDATE OR DELETE ON public.auditoria
    FOR EACH ROW EXECUTE FUNCTION public.fn_historial_inmutable();

COMMIT;
