-- =============================================================================
-- 04_parametros_sistema.sql
--
-- Parámetros de negocio editables por el administrador desde el panel web
-- (por ahora: radio de la geocerca de traspasos). Si un parámetro no existe,
-- la aplicación usa el valor de .env.
--
-- * Idempotente y en una transacción. No modifica datos existentes.
-- * RLS activado y sin políticas: la tabla no queda expuesta por la API
--   pública de Supabase; Django accede con el rol postgres (omite RLS).
-- =============================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS public.parametro_sistema (
    clave                 text PRIMARY KEY,
    valor                 text NOT NULL,
    descripcion           text,
    actualizado_en        timestamptz NOT NULL DEFAULT now(),
    id_usuario_actualiza  bigint REFERENCES public.usuario (id_usuario)
);

ALTER TABLE public.parametro_sistema ENABLE ROW LEVEL SECURITY;

INSERT INTO public.parametro_sistema (clave, valor, descripcion)
VALUES ('geocerca_radio_metros', '100', 'Distancia máxima en metros entre vigilantes para confirmar un traspaso.')
ON CONFLICT (clave) DO NOTHING;

COMMENT ON TABLE public.parametro_sistema IS 'Parámetros de negocio editables por el administrador (panel web).';

COMMIT;
