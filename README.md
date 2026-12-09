# Proyecto-de-Base-de-Datos

INTEGRANTES:

1. Luis Fernando Llosa Romero - Lucho-450

2. Juan  Fernando  Incacutipa  Choque - Lotkrt 

3.Katheryne Flor Aimituma Ccallo - Kathe-fac

4.Rocio Nicole Manzanedo Punto - Choco_c4t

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


#### Gestión de existencias

La cantidad disponible representa las unidades libres para futuras operaciones, mientras que la cantidad reservada representa las unidades comprometidas.

El stock físico total corresponde a la suma de ambas cantidades.

Las dos cantidades deben ser mayores o iguales a cero. No se exige que la cantidad reservada sea menor o igual a la disponible, debido a que representan conjuntos diferentes de unidades del inventario.

Durante una recepción de mercadería, únicamente las unidades aceptadas incrementan la cantidad disponible.


## 2. Estructura del Repositorio


* `app/main.py`: Punto de entrada de la API REST desarrollada con FastAPI.
* `app/db.py`: Configuración y conexión con PostgreSQL mediante psycopg2.
* `app/routes/ordenes.py`: Operaciones CRUD complejas de órdenes de compra.
* `app/routes/recepciones.py`: Procesamiento de recepciones mediante transacciones ACID.
* `app/routes/reportes.py`: Consultas de inventario y exportación de reportes CSV.
* `app/routes/hibrido.py`: Actualización y búsqueda de atributos JSONB.
* `requirements.txt`: Dependencias y versiones necesarias para ejecutar el backend.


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
| Lotes por vencimiento | 9.342 ms | 1.354 ms | 85.51 % | 6.90x |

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

Para reproducir las pruebas de rendimiento, se debe crear una base de datos independiente denominada minimarket_benchmark y ejecutar los siguientes scripts en orden:

1. `sql/01_ddl_tablas.sql`
2. `sql/02_dml_datos.sql`
3. `sql/05_pruebas_rendimiento.sql`
4. `sql/03_indices_optimizacion.sql`

El script 05_pruebas_rendimiento.sql verifica el nombre de la base de datos mediante current_database(). Si la base de datos no es minimarket_benchmark, se genera una excepción antes de insertar los registros sintéticos.

## 5. Módulo `JSONB` (`04_modulo_jsonb.sql`)

Se añadió la columna `atributos_extra` de tipo `JSONB` (con valor por defecto `'{}'::jsonb`) en la tabla `producto` para almacenar datos semiestructurados y variables según la categoría sin modificar el esquema relacional fijo. Además, se creó el índice invertido `idx_producto_atributos_gin` (`USING GIN`) para acelerar búsquedas dentro del `JSONB` y se cargaron atributos de ejemplo en los productos con `id_producto = 1` (datos de lácteos y refrigeración) e `id_producto = 4` (origen, estado de congelado y alérgenos). Al ejecutar el script en pgAdmin, **Messages** confirmó la ejecución (`Query returned successfully`) y **Data Output** mostró los registros actualizados con sus objetos `JSONB`.

## 6. Instalación y configuración del backend

### 6.1. Requisitos previos

- Python 3.11 recomendado.
- PostgreSQL.
- pgAdmin 4 (opcional).
- Git.
- pip.

El backend utiliza FastAPI para implementar los endpoints REST y psycopg2 para realizar consultas SQL directamente sobre PostgreSQL, sin utilizar un ORM.

### 6.2. Clonar el repositorio

```bash
git clone https://github.com/Lucho-450/Proyecto-de-Base-de-Datos.git
cd Proyecto-de-Base-de-Datos
```

### 6.3. Crear el entorno virtual

```bash
python -m venv .venv
```

Activar el entorno virtual en Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

En Linux o macOS:

```bash
source .venv/bin/activate
```

### 6.4. Instalar las dependencias

```bash
python -m pip install -r requirements.txt
```

Las dependencias utilizadas son:

| Dependencia | Versión | Función |
|---|---|---|
| FastAPI | 0.115.0 | Desarrollo de la API REST |
| Uvicorn | 0.30.6 | Servidor ASGI |
| psycopg2-binary | 2.9.9 | Conexión con PostgreSQL |
| Pydantic | 2.9.2 | Validación de datos |

### 6.5. Preparar la base de datos

Crear la base de datos:

```sql
CREATE DATABASE minimarket_db;
```

Conectarse a `minimarket_db` y ejecutar los siguientes archivos SQL en orden:

1. `sql/01_ddl_tablas.sql`
2. `sql/02_dml_datos.sql`
3. `sql/03_indices_optimizacion.sql`
4. `sql/04_modulo_jsonb.sql`

El script `05_pruebas_rendimiento.sql` es independiente y debe ejecutarse únicamente en una base de datos destinada a pruebas de rendimiento.

El script `02_dml_datos.sql` elimina los registros existentes mediante TRUNCATE antes de cargar los datos iniciales. No debe ejecutarse sobre una base de datos con información que se desea conservar.

### 6.6. Configurar la conexión

La conexión con PostgreSQL se encuentra en `app/db.py` y utiliza las siguientes variables de entorno:

| Variable | Valor predeterminado | Descripción |
|---|---|---|
| DB_HOST | localhost | Dirección del servidor |
| DB_PORT | 5432 | Puerto de PostgreSQL |
| DB_NAME | minimarket_db | Nombre de la base de datos |
| DB_USER | postgres | Usuario de PostgreSQL |
| DB_PASSWORD | Sin valor predeterminado (obligatoria) | Contraseña de conexión |

Configuración en Windows PowerShell:

```powershell
$env:DB_HOST="localhost"
$env:DB_PORT="5432"
$env:DB_NAME="minimarket_db"
$env:DB_USER="postgres"
$env:DB_PASSWORD="TU_CONTRASENA"
```

Configuración en Linux o macOS:

```bash
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=minimarket_db
export DB_USER=postgres
export DB_PASSWORD="TU_CONTRASENA"
```

La variable DB_PASSWORD es obligatoria y debe contener la contraseña correspondiente al usuario configurado en PostgreSQL. El backend no utiliza una contraseña predeterminada. No se deben publicar credenciales reales en el repositorio.

### 6.7. Ejecutar el servidor

Desde la carpeta raíz del proyecto:

```bash
python -m uvicorn app.main:app --reload
```

El servidor estará disponible en:

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

Swagger permite ejecutar y verificar los endpoints de manera interactiva sin necesidad de implementar una interfaz gráfica adicional.

## 7. Endpoints disponibles

### 7.1. Órdenes de compra

| Método | Endpoint | Descripción |
|---|---|---|
| POST | `/ordenes/` | Crear una orden con sus detalles |
| GET | `/ordenes/` | Listar órdenes de compra detalladas |
| PUT | `/ordenes/{id_orden}` | Actualizar una orden y sus detalles |
| DELETE | `/ordenes/{id_orden}` | Eliminar una orden según las reglas del sistema |

### 7.2. Recepción de mercadería

| Método | Endpoint | Descripción |
|---|---|---|
| POST | `/recepciones/procesar` | Procesar una recepción mediante una transacción ACID |

El procesamiento registra la recepción y sus detalles, actualiza las existencias cuando existen cantidades aceptadas, registra los movimientos de inventario y actualiza el estado de la orden cuando se completan las cantidades solicitadas.

La operación utiliza BEGIN, COMMIT y ROLLBACK explícitos, con aislamiento READ COMMITTED y bloqueo de la orden mediante FOR UPDATE.


#### Estados de recepción y órdenes de compra

El estado COMPLETADA de una recepción indica que el proceso individual de recepción terminó correctamente, independientemente de las cantidades aceptadas o rechazadas.

Una orden de compra puede tener varias recepciones asociadas. Mientras existan cantidades pendientes de aceptación, la orden conserva su estado anterior.

La orden cambia al estado RECIBIDA únicamente cuando la suma de las cantidades aceptadas alcanza la cantidad solicitada de cada uno de sus productos.

Las cantidades rechazadas no incrementan las existencias ni reducen las cantidades pendientes de la orden. Una recepción totalmente rechazada se registra para mantener la trazabilidad del proceso.


### 7.3. Reportes

| Método | Endpoint | Descripción |
|---|---|---|
| GET | `/reportes/stock-por-categoria/csv` | Generar un reporte de stock por categoría en formato CSV |

Ejemplo:

```text
http://127.0.0.1:8000/reportes/stock-por-categoria/csv?min_stock=10
```

### 7.4. Módulo híbrido JSONB

| Método | Endpoint | Descripción |
|---|---|---|
| PUT | `/hibrido/producto/{id_producto}/atributos` | Actualizar los atributos adicionales de un producto |
| GET | `/hibrido/productos/buscar` | Buscar productos mediante atributos JSONB |

Ejemplo de búsqueda:

```text
http://127.0.0.1:8000/hibrido/productos/buscar?clave=lactosa&valor=true
```

La búsqueda utiliza el operador de contención `@>`, compatible con el índice GIN creado sobre la columna `atributos_extra`.

## 8. Arquitectura del sistema

El proyecto utiliza una arquitectura que separa la exposición de los servicios REST, la conexión con la base de datos y la definición del esquema relacional.

```mermaid
flowchart TD
    A[Cliente / Swagger UI] --> B[FastAPI]
    B --> C[Ordenes de compra]
    B --> D[Recepcion ACID]
    B --> E[Reportes CSV]
    B --> F[Modulo JSONB]
    C --> G[Conexion psycopg2]
    D --> G
    E --> G
    F --> G
    G --> H[(PostgreSQL)]
```

Las operaciones sobre la base de datos se realizan mediante consultas SQL parametrizadas. Las restricciones del esquema relacional y las transacciones protegen la integridad de la información.

## 9. Verificación del funcionamiento

Se proponen las siguientes pruebas funcionales mediante Swagger UI:

| Prueba | Resultado esperado |
|---|---|
| Listar órdenes | Recuperación de órdenes y sus detalles |
| Crear una orden válida | Registro de la orden y sus productos |
| Crear una orden con un producto no asociado al proveedor | Rechazo de la operación |
| Actualizar una orden válida | Actualización de la orden y sus detalles |
| Eliminar una orden permitida | Eliminación de la orden y sus detalles |
| Procesar una recepción válida | Confirmación de la transacción |
| Procesar una recepción con cantidades inválidas | Rechazo de la operación |
| Procesar una recepción totalmente rechazada | Registro sin incremento de existencias |
| Exportar un reporte | Descarga de un archivo CSV |
| Buscar mediante atributos JSONB | Recuperación de productos que cumplen la condición |

Las pruebas deben realizarse sobre una base de datos preparada para desarrollo o evaluación.


### 9.1. Pruebas funcionales realizadas

Se realizaron pruebas mediante Swagger UI y consultas SQL en pgAdmin para comprobar el funcionamiento de las operaciones de compra, recepción de mercadería y las restricciones de integridad.

| Prueba | Resultado obtenido |
|---|---|
| Compilación del backend | Compilación sin errores |
| Inicio del servidor FastAPI | Inicio correcto |
| Creación de una orden de compra | Registro exitoso de la orden y sus detalles |
| Recepción anterior a la fecha de emisión | Operación rechazada |
| Recepción parcial de mercadería | Registro correcto de las cantidades aceptadas |
| Recepción superior a la cantidad pendiente | Operación rechazada |
| Recepción totalmente rechazada | Registro de la recepción con cero unidades aceptadas |
| Recepción de todas las cantidades pendientes | Cambio automático de la orden al estado RECIBIDA |
| Asociación incorrecta entre producto y lote | Rechazo mediante claves foráneas compuestas |
| Almacenamiento de arreglos en atributos JSONB | Rechazo mediante una restricción CHECK |
| Almacenamiento de valores NULL en atributos JSONB | Rechazo mediante una restricción NOT NULL |
| Validación decimal de costos unitarios | Control de precisión y cantidad de decimales |

### 9.2. Prueba de recepción parcial y cierre de una orden

Se creó una orden de compra de 10 unidades del producto con identificador 1. Posteriormente, se realizaron tres recepciones.

| Recepción | Cantidad recibida | Cantidad aceptada | Cantidad rechazada |
|---|---:|---:|---:|
| Primera recepción | 5 | 5 | 0 |
| Segunda recepción | 3 | 0 | 3 |
| Tercera recepción | 5 | 5 | 0 |
| Total | 13 | 10 | 3 |

El sistema mantuvo abierta la orden mientras existían cantidades pendientes. Las unidades rechazadas no se contabilizaron como cantidades aceptadas.

Al completar las 10 unidades solicitadas, se verificó mediante una consulta SQL que la orden cambió automáticamente al estado RECIBIDA.

### 9.3. Prueba de atomicidad mediante ROLLBACK

Para comprobar la atomicidad de la transacción de recepción de mercadería, se utilizó una base de datos independiente denominada `minimarket_rollback_test`.

Se creó una restricción temporal sobre la tabla `movimiento_inventario` para provocar un error controlado durante la inserción de un movimiento.

```sql
ALTER TABLE movimiento_inventario
ADD CONSTRAINT chk_prueba_rollback
CHECK (
    observaciones IS DISTINCT FROM
    'PRUEBA_ROLLBACK_CONTROLADO'
);
```

Se procesó una recepción de 10 unidades aceptadas utilizando la observación `PRUEBA_ROLLBACK_CONTROLADO`.

Durante el procesamiento, la transacción ejecutó las siguientes operaciones:

1. Inicio de la transacción mediante BEGIN.
2. Inserción de la recepción de mercadería.
3. Inserción del detalle de recepción.
4. Actualización de las existencias.
5. Intento de inserción del movimiento de inventario.
6. Incumplimiento de la restricción temporal.
7. Ejecución de ROLLBACK.

Los resultados obtenidos antes y después de la transacción fueron los siguientes:

| Elemento evaluado | Antes | Después |
|---|---:|---:|
| Estado de la orden | PENDIENTE | PENDIENTE |
| Cantidad disponible | 140 | 140 |
| Cantidad reservada | 30 | 30 |
| Registros de recepción | 3 | 3 |
| Detalles de recepción | 3 | 3 |
| Movimientos de inventario | 4 | 4 |

También se comprobó que la recepción correspondiente a la transacción fallida no quedó registrada en la base de datos.

Los resultados demostraron que las operaciones ejecutadas antes del error fueron revertidas, evitando que se almacenaran recepciones incompletas o cantidades de inventario inconsistentes.

La restricción temporal debe eliminarse después de realizar la prueba:

```sql
ALTER TABLE movimiento_inventario
DROP CONSTRAINT chk_prueba_rollback;
```

### 9.4. Restricciones adicionales de integridad

Se implementaron claves foráneas compuestas en las tablas `movimiento_inventario` y `detalle_conteo` para garantizar que el lote registrado pertenezca al producto correspondiente.

La eliminación de un lote permite conservar el producto asociado al registro mediante `ON DELETE SET NULL (id_lote)`.

En el módulo híbrido se establecieron restricciones NOT NULL y CHECK sobre la columna `atributos_extra`, permitiendo almacenar únicamente objetos JSONB.

Asimismo, el backend utiliza el tipo Decimal para los costos unitarios, con una precisión compatible con el tipo NUMERIC(10,2) de PostgreSQL.


### 9.5. Verificación de las operaciones CRUD

Se realizaron pruebas de las cuatro operaciones CRUD mediante Swagger UI sobre una base de datos independiente.

| Método | Operación | Resultado |
|---|---|---|
| POST | Crear una orden de compra | Registro exitoso |
| GET | Consultar órdenes y sus detalles | Recuperación correcta de los datos |
| PUT | Actualizar cantidades, costos y fecha de entrega | Actualización exitosa |
| DELETE | Eliminar una orden pendiente | Eliminación de la orden y sus detalles |
| DELETE | Eliminar una orden inexistente | HTTP 404 |

Durante la prueba se creó una orden de compra con los siguientes valores:

| Campo | Valor inicial | Valor actualizado |
|---|---|---|
| Cantidad solicitada | 20 | 30 |
| Costo unitario | 9.75 | 10.50 |
| Fecha de entrega | 2026-12-15 | 2026-12-20 |
| Estado | PENDIENTE | PENDIENTE |

Posteriormente, se eliminó la orden y se verificó mediante consultas SQL que no quedaron registros asociados en las tablas orden_compra y detalle_orden_compra.

La eliminación de los detalles se realizó mediante la restricción de integridad referencial ON DELETE CASCADE.

### 9.6. Validaciones adicionales de integridad

Se incorporaron las siguientes restricciones al esquema relacional:

| Restricción | Tabla | Finalidad |
|---|---|---|
| chk_proveedor_ruc | proveedor | Exigir un RUC de 11 dígitos numéricos |
| uq_detalle_conteo | detalle_conteo | Evitar duplicados con la misma combinación de conteo, producto, lote y ubicación cuando los identificadores no son nulos |
| uq_codigo_por_proveedor | producto_proveedor | Evitar códigos comerciales duplicados dentro de un mismo proveedor |

Estas restricciones complementan las validaciones del backend y permiten proteger la integridad de los datos directamente desde PostgreSQL.


