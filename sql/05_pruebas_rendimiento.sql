
-- Datos sinteticos para pruebas de rendimiento
-- Ejecutar exclusivamente en una base de datos de pruebas.
-- Requiere haber ejecutado previamente los scripts 01 y 02.

BEGIN;

-- Verificar que se utilice exclusivamente la base de rendimiento
DO $$
BEGIN
    IF current_database() <> 'minimarket_benchmark' THEN
        RAISE EXCEPTION
            'El benchmark solo puede ejecutarse en minimarket_benchmark. Base actual: %',
            current_database();
    END IF;
END;
$$;

-- 1. Generar 100 000 lotes de prueba
INSERT INTO lote (
    numero_lote,
    fecha_fabricacion,
    fecha_vencimiento,
    id_producto
)
SELECT
    'BENCH-' || LPAD(n::TEXT, 6, '0'),
    DATE '2024-01-01' + (n % 365),
    CASE
        WHEN n % 100 = 0
            THEN DATE '2026-12-31'
        ELSE DATE '2027-01-01' + (n % 730)
    END,
    CASE n % 3
        WHEN 0 THEN 1
        WHEN 1 THEN 4
        ELSE 5
    END
FROM generate_series(1, 100000) AS serie(n);


-- 2. Generar 100 000 movimientos de inventario
INSERT INTO movimiento_inventario (
    id_tipo_movimiento,
    id_producto,
    id_lote,
    id_ubicacion,
    fecha,
    cantidad,
    referencia_operacion,
    observaciones
)
SELECT
    1,
    id_producto,
    id_lote,
    1,
    CASE
        WHEN n % 100 = 0
            THEN DATE '2026-06-01' + (n % 180)
        ELSE DATE '2025-01-01' + (n % 365)
    END,
    1 + (n % 100),
    'BENCH-MOV-' || LPAD(n::TEXT, 6, '0'),
    'Registro sintetico para pruebas de rendimiento'
FROM (
    SELECT
        id_lote,
        id_producto,
        RIGHT(numero_lote, 6)::INTEGER AS n
    FROM lote
    WHERE numero_lote ~ '^BENCH-[0-9]{6}$'
) AS lotes_prueba;

COMMIT;


-- 3. Actualizar las estadisticas del planificador
ANALYZE lote;
ANALYZE movimiento_inventario;


-- 4. Verificar la cantidad de registros generados
SELECT COUNT(*) AS lotes_generados
FROM lote
WHERE numero_lote ~ '^BENCH-[0-9]{6}$';

SELECT COUNT(*) AS movimientos_generados
FROM movimiento_inventario
WHERE referencia_operacion LIKE 'BENCH-MOV-%';
