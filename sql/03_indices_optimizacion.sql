
-- Pruebas de optimizacion mediante indices.
-- Para reproducir el benchmark, ejecutar previamente
-- 05_pruebas_rendimiento.sql en una base de pruebas.

-- 1. Eliminar los indices existentes
DROP INDEX IF EXISTS idx_movimiento_producto_fecha;
DROP INDEX IF EXISTS idx_lote_vencimiento;

-- 2. Actualizar estadisticas
ANALYZE movimiento_inventario;
ANALYZE lote;

-- 3. Movimientos de inventario SIN indice
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM movimiento_inventario
WHERE id_producto = 1
AND fecha >= '2026-01-01';

-- 4. Lotes SIN indice
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM lote
WHERE fecha_vencimiento <= DATE '2026-12-31';

-- 5. Crear los indices
CREATE INDEX idx_movimiento_producto_fecha
ON movimiento_inventario (id_producto, fecha DESC);

CREATE INDEX idx_lote_vencimiento
ON lote (fecha_vencimiento);

-- 6. Movimientos de inventario CON indice
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM movimiento_inventario
WHERE id_producto = 1
AND fecha >= '2026-01-01';

-- 7. Lotes CON indice
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM lote
WHERE fecha_vencimiento <= DATE '2026-12-31';
