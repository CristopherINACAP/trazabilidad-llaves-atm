-- =============================================================================
-- 00_diagnostico.sql  -  SOLO LECTURA. No modifica nada.
-- Ejecutar en Supabase > SQL Editor y compartir los resultados.
-- (El SQL Editor muestra solo el último resultado: ejecutar cada bloque por separado.)
-- =============================================================================

-- 1. Restricciones (PK, FK, UNIQUE, CHECK)
SELECT conrelid::regclass AS tabla, conname, contype, pg_get_constraintdef(oid) AS definicion
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY 1, 2;

-- 2. Índices
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY 1, 2;

-- 3. Defaults e identity de columnas
SELECT table_name, column_name, column_default, is_identity
FROM information_schema.columns
WHERE table_schema = 'public' AND (column_default IS NOT NULL OR is_identity = 'YES')
ORDER BY 1, 2;

-- 4. Triggers
SELECT event_object_table, trigger_name, action_timing, event_manipulation, action_statement
FROM information_schema.triggers
WHERE trigger_schema = 'public'
ORDER BY 1, 2;

-- 5. RLS por tabla
SELECT relname AS tabla, relrowsecurity AS rls_activo
FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
ORDER BY 1;

-- 6. Valores en uso de las columnas de catálogo
SELECT 'usuario.rol' AS columna, rol AS valor, count(*) FROM usuario GROUP BY rol
UNION ALL SELECT 'llavero.estado', estado, count(*) FROM llavero GROUP BY estado
UNION ALL SELECT 'turno.estado', estado, count(*) FROM turno GROUP BY estado
UNION ALL SELECT 'traspaso.estado', estado, count(*) FROM traspaso GROUP BY estado
UNION ALL SELECT 'movimiento.tipo', tipo, count(*) FROM movimiento GROUP BY tipo
UNION ALL SELECT 'ubicacion_traspaso.tipo_registro', tipo_registro, count(*) FROM ubicacion_traspaso GROUP BY tipo_registro
ORDER BY 1, 2;

-- 7. Conflictos que impedirían crear los índices únicos de 01_cambios_mvp.sql
SELECT 'custodia activa duplicada' AS problema, id_llavero::text AS clave, count(*)
FROM custodia WHERE fecha_fin IS NULL GROUP BY id_llavero HAVING count(*) > 1
UNION ALL
SELECT 'codigo de llavero duplicado', codigo, count(*) FROM llavero GROUP BY codigo HAVING count(*) > 1
UNION ALL
SELECT 'nombre_usuario duplicado', nombre_usuario, count(*) FROM usuario GROUP BY nombre_usuario HAVING count(*) > 1;
