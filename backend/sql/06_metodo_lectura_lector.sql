-- =============================================================================
-- 06_metodo_lectura_lector.sql
--
-- Agrega el método de lectura 'lector' (lector de códigos de barras integrado de
-- los handhelds Zebra, vía DataWedge) a la huella del traspaso.
--
-- * Idempotente y en una transacción. No modifica datos existentes.
-- =============================================================================
BEGIN;

ALTER TABLE public.ubicacion_traspaso DROP CONSTRAINT IF EXISTS ubicacion_traspaso_metodo_lectura_check;
ALTER TABLE public.ubicacion_traspaso ADD CONSTRAINT ubicacion_traspaso_metodo_lectura_check
    CHECK (metodo_lectura IS NULL OR metodo_lectura = ANY (ARRAY['camara'::text, 'lector'::text, 'manual'::text, 'pegado'::text]));

COMMENT ON COLUMN public.ubicacion_traspaso.metodo_lectura IS
    'Cómo leyó el receptor el código: camara, lector (Zebra), manual (escrito) o pegado. NULL en la solicitud.';

COMMIT;
