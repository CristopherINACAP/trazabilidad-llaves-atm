-- =============================================================================
-- 07_orden_traspaso.sql
--
-- Orden de traspaso programada por el tesorero desde el panel web: indica qué
-- llaveros, qué vigilante entrega (origen) y cuál recibe (destino). Sin una orden
-- vigente, la app no permite iniciar el traspaso por QR.
--
-- * Idempotente y en una transacción. No modifica datos existentes.
-- * RLS activado y sin políticas (Django accede con el rol postgres).
-- =============================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS public.orden_traspaso (
    id_orden              bigserial PRIMARY KEY,
    id_tesorero           bigint NOT NULL REFERENCES public.usuario (id_usuario),
    id_vigilante_origen   bigint NOT NULL REFERENCES public.usuario (id_usuario),
    id_vigilante_destino  bigint NOT NULL REFERENCES public.usuario (id_usuario),
    estado                text   NOT NULL DEFAULT 'pendiente',
    fecha_creacion        timestamptz NOT NULL DEFAULT now(),
    vence_en              timestamptz NOT NULL,
    fecha_cierre          timestamptz,
    id_traspaso           bigint REFERENCES public.traspaso (id_traspaso),
    observacion           text,
    CONSTRAINT orden_traspaso_estado_check
        CHECK (estado = ANY (ARRAY['pendiente'::text, 'completada'::text, 'cancelada'::text, 'vencida'::text])),
    CONSTRAINT orden_traspaso_vigilantes_distintos CHECK (id_vigilante_origen <> id_vigilante_destino),
    CONSTRAINT orden_traspaso_vence_valido CHECK (vence_en > fecha_creacion),
    CONSTRAINT orden_traspaso_cierre_valido CHECK (
        (estado = 'pendiente' AND fecha_cierre IS NULL) OR (estado <> 'pendiente' AND fecha_cierre IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS public.orden_traspaso_llavero (
    id_orden_llavero bigserial PRIMARY KEY,
    id_orden         bigint NOT NULL REFERENCES public.orden_traspaso (id_orden),
    id_llavero       bigint NOT NULL REFERENCES public.llavero (id_llavero),
    CONSTRAINT orden_traspaso_llavero_unico UNIQUE (id_orden, id_llavero)
);

-- Cada intento de traspaso queda ligado a la orden que lo autorizó.
ALTER TABLE public.traspaso ADD COLUMN IF NOT EXISTS id_orden_traspaso bigint REFERENCES public.orden_traspaso (id_orden);

CREATE INDEX IF NOT EXISTS ix_orden_traspaso_pendiente_origen
    ON public.orden_traspaso (id_vigilante_origen) WHERE estado = 'pendiente';
CREATE INDEX IF NOT EXISTS ix_orden_traspaso_pendiente_destino
    ON public.orden_traspaso (id_vigilante_destino) WHERE estado = 'pendiente';
CREATE INDEX IF NOT EXISTS ix_orden_traspaso_llavero_llavero ON public.orden_traspaso_llavero (id_llavero);

ALTER TABLE public.orden_traspaso ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orden_traspaso_llavero ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.orden_traspaso IS 'Traspaso programado por el tesorero; habilita el traspaso por QR en la app.';

COMMIT;
