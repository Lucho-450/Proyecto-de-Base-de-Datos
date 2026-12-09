
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import date
from psycopg2.extensions import (
    TRANSACTION_STATUS_INTRANS,
    TRANSACTION_STATUS_INERROR
)
from app.db import get_connection

router = APIRouter(prefix="/recepciones", tags=["Recepción de Mercadería (ACID)"])


class RecepcionRequest(BaseModel):
    id_orden: int
    fecha_recepcion: date
    id_lote: int
    id_producto: int
    id_ubicacion: int
    cantidad_recibida: int
    cantidad_aceptada: int
    cantidad_rechazada: int
    observaciones: str = ""


@router.post("/procesar")
def procesar_recepcion_acid(data: RecepcionRequest):
    conn = get_connection()

    try:
        if data.cantidad_recibida <= 0:
            raise HTTPException(
                status_code=400,
                detail="La cantidad recibida debe ser mayor que cero"
            )

        if data.cantidad_aceptada < 0 or data.cantidad_rechazada < 0:
            raise HTTPException(
                status_code=400,
                detail="Las cantidades aceptada y rechazada no pueden ser negativas"
            )

        if data.cantidad_recibida != data.cantidad_aceptada + data.cantidad_rechazada:
            raise HTTPException(
                status_code=400,
                detail="La cantidad recibida debe ser igual a la aceptada más la rechazada"
            )


        
        conn.autocommit = True

        with conn.cursor() as cur:
            cur.execute("BEGIN ISOLATION LEVEL READ COMMITTED;")

            cur.execute("""
                SELECT estado, fecha_emision
                FROM orden_compra
                WHERE id_orden = %s
                FOR UPDATE;
            """, (data.id_orden,))


            orden = cur.fetchone()

            if not orden:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            
            if orden["estado"] not in ("PENDIENTE", "ENVIADA"):
                raise HTTPException(
                    status_code=400,
                    detail="La orden no está en un estado válido para recibir mercadería"
                )

            if data.fecha_recepcion < orden["fecha_emision"]:
                raise HTTPException(
                    status_code=400,
                    detail="La fecha de recepción no puede ser anterior a la fecha de emisión de la orden"
                )


            cur.execute("""
                SELECT l.id_lote
                FROM lote l
                JOIN detalle_orden_compra doc
                    ON doc.id_producto = l.id_producto
                WHERE l.id_lote = %s
                  AND l.id_producto = %s
                  AND doc.id_orden = %s;
            """, (data.id_lote, data.id_producto, data.id_orden))

            if not cur.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail="El lote y el producto no corresponden a la orden de compra"
                )

            cur.execute("""
                SELECT
                    doc.cantidad_solicitada,
                    COALESCE((
                        SELECT SUM(dr.cantidad_aceptada)
                        FROM recepcion_mercaderia rm
                        JOIN detalle_recepcion dr
                            ON rm.id_recepcion = dr.id_recepcion
                        JOIN lote l
                            ON dr.id_lote = l.id_lote
                        WHERE rm.id_orden = doc.id_orden
                          AND l.id_producto = doc.id_producto
                          AND rm.estado = 'COMPLETADA'
                    ), 0) AS cantidad_aceptada
                FROM detalle_orden_compra doc
                WHERE doc.id_orden = %s
                  AND doc.id_producto = %s;
            """, (data.id_orden, data.id_producto))

            cantidades = cur.fetchone()

            cantidad_pendiente = (
                cantidades["cantidad_solicitada"]
                - cantidades["cantidad_aceptada"]
            )

            if data.cantidad_aceptada > cantidad_pendiente:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "La cantidad aceptada supera la cantidad "
                        f"pendiente del producto: {cantidad_pendiente}"
                    )
                )
            
            cur.execute("""
                SELECT id_ubicacion
                FROM ubicacion_almacen
                WHERE id_ubicacion = %s
                  AND estado = 'ACTIVO';
            """, (data.id_ubicacion,))

            if not cur.fetchone():
                raise HTTPException(
                    status_code=400,
                    detail="La ubicación no existe o está inactiva"
                )

            cur.execute("""
                INSERT INTO recepcion_mercaderia
                    (id_orden, fecha_recepcion, estado, observaciones)
                VALUES (%s, %s, 'COMPLETADA', %s)
                RETURNING id_recepcion;
            """, (data.id_orden, data.fecha_recepcion, data.observaciones))

            id_recepcion = cur.fetchone()["id_recepcion"]

            cur.execute("""
                INSERT INTO detalle_recepcion
                    (id_recepcion, id_lote, cantidad_recibida,
                     cantidad_aceptada, cantidad_rechazada)
                VALUES (%s, %s, %s, %s, %s);
            """, (
                id_recepcion,
                data.id_lote,
                data.cantidad_recibida,
                data.cantidad_aceptada,
                data.cantidad_rechazada
            ))

            if data.cantidad_aceptada > 0:
                cur.execute("""
                INSERT INTO existencia (
                    id_lote,
                    id_ubicacion,
                    cantidad_disponible,
                    cantidad_reservada
                )
                VALUES (%s, %s, %s, 0)
                ON CONFLICT (id_lote, id_ubicacion)
                DO UPDATE SET
                   cantidad_disponible =
                   existencia.cantidad_disponible
                   + EXCLUDED.cantidad_disponible;
                   """, (
                data.id_lote,
                data.id_ubicacion,
                data.cantidad_aceptada
                ))

                cur.execute("""
                   INSERT INTO movimiento_inventario
                   (id_tipo_movimiento, id_producto,
                   id_lote, id_ubicacion, cantidad,
                   referencia_operacion, observaciones)
                   VALUES (1, %s, %s, %s, %s, %s, %s);
                   """, (
                   data.id_producto,
                   data.id_lote,
                   data.id_ubicacion,
                   data.cantidad_aceptada,
                   f"REC-{id_recepcion}",
                   data.observaciones
                 ))

        
            cur.execute("""
                SELECT EXISTS (
                    SELECT 1
                    FROM detalle_orden_compra doc
                    WHERE doc.id_orden = %s
                      AND doc.cantidad_solicitada > COALESCE((
                          SELECT SUM(dr.cantidad_aceptada)
                          FROM recepcion_mercaderia rm
                          JOIN detalle_recepcion dr
                              ON rm.id_recepcion = dr.id_recepcion
                          JOIN lote l
                              ON dr.id_lote = l.id_lote
                          WHERE rm.id_orden = doc.id_orden
                            AND l.id_producto = doc.id_producto
                            AND rm.estado = 'COMPLETADA'
                      ), 0)
                ) AS hay_pendientes;
            """, (data.id_orden,))

            hay_pendientes = cur.fetchone()["hay_pendientes"]

            if not hay_pendientes:
                cur.execute("""
                    UPDATE orden_compra
                    SET estado = 'RECIBIDA'
                    WHERE id_orden = %s;
                """, (data.id_orden,))

        
            cur.execute("COMMIT;")

        return {

            "mensaje": "Recepción procesada correctamente",
            "id_recepcion": id_recepcion,
            "cantidad_aceptada": data.cantidad_aceptada,
            "cantidad_rechazada": data.cantidad_rechazada
        }
    
    except HTTPException:
        if conn.get_transaction_status() in (
            TRANSACTION_STATUS_INTRANS,
            TRANSACTION_STATUS_INERROR
        ):
            with conn.cursor() as cur:
                cur.execute("ROLLBACK;")
        raise

    except Exception as e:
        if conn.get_transaction_status() in (
            TRANSACTION_STATUS_INTRANS,
            TRANSACTION_STATUS_INERROR
        ):
            with conn.cursor() as cur:
                cur.execute("ROLLBACK;")

        raise HTTPException(
            status_code=400,
            detail=f"Error al procesar la recepción: {str(e)}"
        )

    finally:
        conn.close()
