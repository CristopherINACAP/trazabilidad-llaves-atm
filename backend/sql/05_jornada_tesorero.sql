-- =============================================================================
-- 05_jornada_tesorero.sql
--
-- Jornada del tesorero (supervisor): el tesorero la inicia y la termina desde el
-- panel web. Un vigilante solo puede iniciar su turno con un tesorero que tenga
-- su jornada abierta, porque es quien le entrega físicamente los llaveros.
--
-- * Idempotente y en una transacción. No modifica datos existentes.
-- * Una sola jornada abierta por tesorero (índice único parcial).
-- * RLS activado y sin políticas (Django accede con el rol postgres).
-- =============================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS public.jornada_tesorero (
    id_jornada   bigserial PRIMARY KEY,
    id_usuario   bigint NOT NULL REFERENCES public.usuario (id_usuario),
    fecha_inicio timestamptz NOT NULL DEFAULT now(),
    fecha_fin    timestamptz,
    CONSTRAINT jornada_tesorero_fin_valido CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio)
);

CREATE UNIQUE INDEX IF NOT EXISTS jornada_tesorero_abierta_unica
    ON public.jornada_tesorero (id_usuario) WHERE fecha_fin IS NULL;

CREATE INDEX IF NOT EXISTS ix_jornada_tesorero_inicio ON public.jornada_tesorero (fecha_inicio);

ALTER TABLE public.jornada_tesorero ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.jornada_tesorero IS 'Jornadas de trabajo de los tesoreros (inicio y término desde el panel web).';

COMMIT;
