-- =============================================================================
-- 03_huella_gps_traspaso.sql
--
-- Huella GPS del traspaso: además de la coordenada y su precisión, cada
-- registro de ubicacion_traspaso guarda cómo se leyó el código QR (solo en la
-- confirmación), si Android marcó la ubicación como simulada y la antigüedad
-- de la lectura GPS al momento de enviarla.
--
-- * Idempotente y en una transacción. No modifica datos existentes (las filas
--   anteriores quedan con metodo_lectura NULL y ubicacion_simulada = false).
-- * La tabla sigue siendo inmutable (trigger de 01_cambios_mvp.sql).
-- =============================================================================
BEGIN;

ALTER TABLE public.ubicacion_traspaso ADD COLUMN IF NOT EXISTS metodo_lectura     text;
ALTER TABLE public.ubicacion_traspaso ADD COLUMN IF NOT EXISTS ubicacion_simulada boolean NOT NULL DEFAULT false;
ALTER TABLE public.ubicacion_traspaso ADD COLUMN IF NOT EXISTS antiguedad_gps_seg integer;

ALTER TABLE public.ubicacion_traspaso DROP CONSTRAINT IF EXISTS ubicacion_traspaso_metodo_lectura_check;
ALTER TABLE public.ubicacion_traspaso ADD CONSTRAINT ubicacion_traspaso_metodo_lectura_check
    CHECK (metodo_lectura IS NULL OR metodo_lectura = ANY (ARRAY['camara'::text, 'manual'::text, 'pegado'::text]));

ALTER TABLE public.ubicacion_traspaso DROP CONSTRAINT IF EXISTS ubicacion_traspaso_antiguedad_check;
ALTER TABLE public.ubicacion_traspaso ADD CONSTRAINT ubicacion_traspaso_antiguedad_check
    CHECK (antiguedad_gps_seg IS NULL OR antiguedad_gps_seg >= 0);

COMMENT ON COLUMN public.ubicacion_traspaso.metodo_lectura IS
    'Cómo leyó el receptor el código: camara, manual (escrito) o pegado. NULL en la solicitud.';
COMMENT ON COLUMN public.ubicacion_traspaso.ubicacion_simulada IS
    'true si Android informó que la ubicación proviene de una app de ubicación simulada.';
COMMENT ON COLUMN public.ubicacion_traspaso.antiguedad_gps_seg IS
    'Segundos entre la lectura GPS y su envío al servidor.';

COMMIT;
