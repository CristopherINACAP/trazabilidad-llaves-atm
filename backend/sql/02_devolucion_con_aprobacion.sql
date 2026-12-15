-- =============================================================================
-- 02_devolucion_con_aprobacion.sql
--
-- La devolución de un llavero pasa a requerir la recepción del tesorero
-- (supervisor). Mientras está pendiente, la custodia sigue abierta (fecha_fin
-- NULL) y estas columnas guardan la solicitud del vigilante.
--
-- * Idempotente y en una transacción. No modifica datos existentes.
-- =============================================================================
BEGIN;

ALTER TABLE public.custodia ADD COLUMN IF NOT EXISTS devolucion_solicitada_en timestamptz;
ALTER TABLE public.custodia ADD COLUMN IF NOT EXISTS devolucion_resultado     text;
ALTER TABLE public.custodia ADD COLUMN IF NOT EXISTS devolucion_observacion   text;

ALTER TABLE public.custodia DROP CONSTRAINT IF EXISTS custodia_devolucion_resultado_check;
ALTER TABLE public.custodia ADD CONSTRAINT custodia_devolucion_resultado_check
    CHECK (devolucion_resultado IS NULL OR devolucion_resultado = ANY (ARRAY['conforme'::text, 'con_observacion'::text]));

ALTER TABLE public.custodia DROP CONSTRAINT IF EXISTS custodia_devolucion_solicitud_valida;
ALTER TABLE public.custodia ADD CONSTRAINT custodia_devolucion_solicitud_valida
    CHECK (devolucion_solicitada_en IS NULL OR devolucion_solicitada_en >= fecha_inicio);

-- Bandeja de "devoluciones por recibir" del tesorero.
CREATE INDEX IF NOT EXISTS ix_custodia_devolucion_pendiente
    ON public.custodia (devolucion_solicitada_en)
    WHERE fecha_fin IS NULL AND devolucion_solicitada_en IS NOT NULL;

COMMIT;
