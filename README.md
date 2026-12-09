# Proyecto-de-Base-de-Datos

INTEGRANTES:

1. Luis Fernando Llosa Romero 

2.Juan  Fernando  Incacutipa  Choque

3.Katheryne Flor Aimituma Ccallo

4.Rocio Nicole Manzanedo Punto

# ERP Minimarket — Base de Datos en PostgreSQL

Proyecto académico de base de datos relacional y semiestructurada para un **ERP de Minimarket**, implementado en **PostgreSQL 19** sobre la base de datos `minimarket_db`.

## 1. Alcance y Modelo de Datos

El sistema cubre el ciclo operativo de inventario y abastecimiento mediante **18 tablas** interconectadas con claves primarias, claves foráneas y restricciones `CHECK`:

* **Catálogos y maestros:** `categoria`, `unidad_medida`, `producto`, `regla_reposicion`, `proveedor`, `producto_proveedor`, `ubicacion_almacen`, `tipo_movimiento`.
* **Compras y recepción:** `orden_compra`, `detalle_orden_compra`, `recepcion_mercaderia`, `detalle_recepcion`.
* **Control de inventario y movimientos:** `lote`, `existencia`, `movimiento_inventario`, `conteo_inventario`, `detalle_conteo`, `ajuste_inventario`.

### Reglas de integridad destacadas
* En `orden_compra`, los estados permitidos están restringidos a: `PENDIENTE`, `ENVIADA`, `RECIBIDA` y `CANCELADA`.
* Las relaciones entre tablas mantienen la integridad referencial (`FOREIGN KEY`) y las restricciones de dominio (`CHECK`) en estados, cantidades y fechas.

## 2. Estructura del Repositorio

* `sql/01_ddl_tablas.sql`: Creación de las 18 tablas, llaves primarias, llaves foráneas y restricciones `CHECK` en `minimarket_db`.
* `sql/02_dml_datos.sql`: Poblamiento inicial de datos y actualizaciones de prueba, con `TRUNCATE ... RESTART IDENTITY CASCADE` para permitir reejecuciones limpias sin duplicados ni desfase de secuencias.
* `sql/03_indices_optimizacion.sql`: Creación de índices (`CREATE INDEX`) y consultas con `EXPLAIN ANALYZE` para evaluar el rendimiento.
* `sql/04_modulo_jsonb.sql`: Implementación de atributos flexibles en `JSONB` y creación de índice `GIN` sobre `producto`.
* `sql/05_pruebas_rendimiento.sql`: Generación de 200 000 registros sintéticos para evaluar la optimización mediante índices en una base de datos independiente.
* `README.md`: Documentación general del proyecto y evidencias de optimización.

## 3. Orden de Ejecución en PostgreSQL 19

1. Crear y conectarse a la base de datos `minimarket_db`.
2. Ejecutar `sql/01_ddl_tablas.sql` para generar las 18 tablas y sus restricciones.
3. Ejecutar `sql/02_dml_datos.sql` para cargar los registros base.
4. Ejecutar `sql/03_indices_optimizacion.sql` para aplicar los índices y validar planes de ejecución.
5. Ejecutar `sql/04_modulo_jsonb.sql` para habilitar el módulo `JSONB`.

## 4. Optimización y Pruebas de Rendimiento

### 4.1. Metodología de evaluación

Para evaluar el rendimiento de las consultas, se creó una base de datos independiente denominada `minimarket_benchmark`. Mediante el script `sql/05_pruebas_rendimiento.sql`, se generaron 100 000 lotes y 100 000 movimientos de inventario sintéticos, obteniendo un total de 100 005 lotes y 100 004 movimientos.

Se utilizó `ANALYZE` para actualizar las estadísticas del planificador de PostgreSQL y `EXPLAIN (ANALYZE, BUFFERS)` para comparar los planes de ejecución, tiempos y accesos a bloques antes y después de crear los índices.

### 4.2. Movimientos de inventario sin índice

Consulta evaluada:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM movimiento_inventario
WHERE id_producto = 1
AND fecha >= '2026-01-01';
```

Resultado:

```text
Seq Scan on movimiento_inventario
  (cost=0.00..3140.06 rows=724 width=95)
  (actual time=0.042..4.527 rows=335.00 loops=1)
  Filter: ((fecha >= '2026-01-01 00:00:00'::timestamp without time zone) AND (id_producto = 1))
  Rows Removed by Filter: 99669
  Buffers: shared hit=1640
Planning:
  Buffers: shared hit=45
Planning Time: 1.508 ms
Execution Time: 4.577 ms
```

PostgreSQL realizó un escaneo secuencial sobre los 100 004 registros de la tabla, recuperando únicamente 335 movimientos y descartando 99 669 registros.

### 4.3. Movimientos de inventario con índice

Se creó un índice compuesto de tipo B-tree:

```sql
CREATE INDEX idx_movimiento_producto_fecha
ON movimiento_inventario (id_producto, fecha DESC);
```

Resultado de la misma consulta:

```text
Bitmap Heap Scan on movimiento_inventario
  (cost=11.71..1326.12 rows=724 width=95)
  (actual time=0.198..0.536 rows=335.00 loops=1)
  Recheck Cond: ((id_producto = 1) AND (fecha >= '2026-01-01 00:00:00'::timestamp without time zone))
  Heap Blocks: exact=334
  Buffers: shared hit=334 read=2
  -> Bitmap Index Scan on idx_movimiento_producto_fecha
     (cost=0.00..11.53 rows=724 width=0)
     (actual time=0.124..0.124 rows=335.00 loops=1)
     Index Cond: ((id_producto = 1) AND (fecha >= '2026-01-01 00:00:00'::timestamp without time zone))
     Index Searches: 1
     Buffers: shared read=2
Planning:
  Buffers: shared hit=5 read=1
Planning Time: 3.183 ms
Execution Time: 0.585 ms
```

El planificador utilizó el índice compuesto para localizar los registros correspondientes al producto y al intervalo de fechas solicitado. El tiempo de ejecución disminuyó de 4.577 ms a 0.585 ms, mientras que los accesos a bloques durante la ejecución se redujeron de 1640 a 336.

### 4.4. Lotes sin índice

Consulta evaluada:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT *
FROM lote
WHERE fecha_vencimiento <= DATE '2026-12-31';
```

Resultado:

```text
Seq Scan on lote
  (cost=0.00..1986.06 rows=1819 width=29)
  (actual time=0.021..9.245 rows=1003.00 loops=1)
  Filter: (fecha_vencimiento <= '2026-12-31'::date)
  Rows Removed by Filter: 99002
  Buffers: shared hit=736
Planning:
  Buffers: shared hit=27
Planning Time: 1.861 ms
Execution Time: 9.342 ms
```

La consulta realizó un escaneo secuencial sobre los 100 005 lotes existentes, recuperando 1003 registros y descartando 99 002.

### 4.5. Lotes con índice

Se creó un índice B-tree sobre la fecha de vencimiento:

```sql
CREATE INDEX idx_lote_vencimiento
ON lote (fecha_vencimiento);
```

Resultado de la misma consulta:

```text
Bitmap Heap Scan on lote
  (cost=22.39..781.13 rows=1819 width=29)
  (actual time=0.346..1.254 rows=1003.00 loops=1)
  Recheck Cond: (fecha_vencimiento <= '2026-12-31'::date)
  Heap Blocks: exact=736
  Buffers: shared hit=738
  -> Bitmap Index Scan on idx_lote_vencimiento
     (cost=0.00..21.93 rows=1819 width=0)
     (actual time=0.168..0.168 rows=1003.00 loops=1)
     Index Cond: (fecha_vencimiento <= '2026-12-31'::date)
     Index Searches: 1
     Buffers: shared hit=2
Planning:
  Buffers: shared hit=6 read=3
Planning Time: 1.719 ms
Execution Time: 1.354 ms
```

PostgreSQL utilizó el índice para localizar los lotes que cumplían la condición de vencimiento. El tiempo de ejecución disminuyó de 9.342 ms a 1.354 ms, conservando la misma cantidad de registros recuperados.

### 4.6. Comparación de resultados

| Consulta | Sin índice | Con índice | Reducción | Aceleración |
|---|---:|---:|---:|---:|
| Movimientos de inventario | 4.577 ms | 0.585 ms | 87.22 % | 7.82x |
| Lotes por vencimiento | 9.342 ms | 1.354 ms | 85.51 % | 7.13x |

| Consulta | Plan sin índice | Plan con índice |
|---|---|---|
| Movimientos de inventario | Seq Scan | Bitmap Heap Scan / Bitmap Index Scan |
| Lotes por vencimiento | Seq Scan | Bitmap Heap Scan / Bitmap Index Scan |

### 4.7. Justificación de los índices

| Índice | Tipo | Columnas | Justificación |
|---|---|---|---|
| idx_movimiento_producto_fecha | B-tree compuesto | id_producto, fecha DESC | Optimiza consultas de movimientos que filtran por producto y rangos de fechas. También puede facilitar consultas con ordenamiento cronológico descendente. |
| idx_lote_vencimiento | B-tree | fecha_vencimiento | Facilita consultas por rangos de fechas para identificar lotes próximos a vencer o vencidos. |

### 4.8. Análisis de resultados

En las pruebas iniciales, realizadas con pocos registros, PostgreSQL utilizó escaneos secuenciales incluso después de crear los índices. Al incrementar el volumen de datos, el planificador seleccionó estrategias de acceso mediante Bitmap Index Scan en ambas consultas.

En la consulta de movimientos de inventario, el índice compuesto permitió reducir tanto el tiempo de ejecución como los accesos a bloques. En la consulta de lotes, el tiempo de ejecución disminuyó, aunque la cantidad de bloques consultados se mantuvo prácticamente constante.

Los resultados muestran reducciones del tiempo de ejecución del 87.22 % y 85.51 %, respectivamente, para las ejecuciones evaluadas. En ambos casos se recuperó la misma cantidad de filas antes y después de crear los índices.

Estos resultados corresponden a mediciones individuales sobre datos sintéticos. Los tiempos pueden variar según el volumen de información, la distribución de los datos, el estado de la memoria caché y los recursos del equipo.

### 4.9. Reproducción de las pruebas

Para reproducir las pruebas de rendimiento, se debe crear una base de datos independiente y ejecutar los siguientes scripts en orden:

1. `sql/01_ddl_tablas.sql`
2. `sql/02_dml_datos.sql`
3. `sql/05_pruebas_rendimiento.sql`
4. `sql/03_indices_optimizacion.sql`

Los datos sintéticos deben generarse únicamente en la base de datos de pruebas, sin modificar los datos originales del sistema.

## 5. Módulo `JSONB` (`04_modulo_jsonb.sql`)

Se añadió la columna `atributos_extra` de tipo `JSONB` (con valor por defecto `'{}'::jsonb`) en la tabla `producto` para almacenar datos semiestructurados y variables según la categoría sin modificar el esquema relacional fijo. Además, se creó el índice invertido `idx_producto_atributos_gin` (`USING GIN`) para acelerar búsquedas dentro del `JSONB` y se cargaron atributos de ejemplo en los productos con `id_producto = 1` (datos de lácteos y refrigeración) e `id_producto = 4` (origen, estado de congelado y alérgenos). Al ejecutar el script en pgAdmin, **Messages** confirmó la ejecución (`Query returned successfully`) y **Data Output** mostró los registros actualizados con sus objetos `JSONB`.
