from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from decimal import Decimal
from typing import List
from app.db import get_connection

router = APIRouter(prefix="/ordenes", tags=["Órdenes de Compra (CRUD Complejo)"])


class ItemOrden(BaseModel):
    id_producto: int
    cantidad_solicitada: int
    costo_unitario: Decimal = Field(
        max_digits=10,
        decimal_places=2
    )


class NuevaOrden(BaseModel):
    id_proveedor: int
    fecha_emision: str
    fecha_entrega_prevista: str
    items: List[ItemOrden]


@router.post("/")
def crear_orden_completa(orden: NuevaOrden):
    conn = get_connection()
    try:
        if not orden.items:
            raise HTTPException(status_code=400, detail="La orden debe tener al menos un producto")

        if len({item.id_producto for item in orden.items}) != len(orden.items):
            raise HTTPException(status_code=400, detail="No se puede repetir un producto en la orden")

        for item in orden.items:
            if item.cantidad_solicitada <= 0 or item.costo_unitario < 0:
                raise HTTPException(status_code=400, detail="La cantidad debe ser positiva y el costo no puede ser negativo")

        with conn.cursor() as cur:
            cur.execute(
                "SELECT id_proveedor FROM proveedor WHERE id_proveedor = %s AND estado = 'ACTIVO';",
                (orden.id_proveedor,)
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Proveedor no encontrado o inactivo")

            
            for item in orden.items:
                cur.execute("""
                    SELECT p.id_producto
                    FROM producto p
                    JOIN producto_proveedor pp
                    ON p.id_producto = pp.id_producto
                    WHERE p.id_producto = %s
                    AND pp.id_proveedor = %s
                    AND p.estado = 'ACTIVO';
                """, (item.id_producto, orden.id_proveedor))

                if not cur.fetchone():
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"El producto con ID {item.id_producto} "
                            "no existe, está inactivo o no pertenece "
                            "al proveedor seleccionado"
                        )
                    )

            
            cur.execute("""
                INSERT INTO orden_compra
                    (fecha_emision, fecha_entrega_prevista, estado, id_proveedor)
                VALUES (%s, %s, 'PENDIENTE', %s)
                RETURNING id_orden;
            """, (orden.fecha_emision, orden.fecha_entrega_prevista, orden.id_proveedor))

            id_orden = cur.fetchone()["id_orden"]

            for item in orden.items:
                cur.execute("""
                    INSERT INTO detalle_orden_compra
                        (cantidad_solicitada, costo_unitario, id_orden, id_producto)
                    VALUES (%s, %s, %s, %s);
                """, (
                    item.cantidad_solicitada,
                    item.costo_unitario,
                    id_orden,
                    item.id_producto
                ))

        conn.commit()
        return {"mensaje": "Orden creada correctamente", "id_orden": id_orden}

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()


@router.get("/")
def listar_ordenes_detalladas():
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT oc.id_orden, oc.fecha_emision,
                       oc.fecha_entrega_prevista, oc.estado,
                       oc.id_proveedor, p.razon_social AS proveedor,
                       pr.id_producto, pr.nombre AS producto,
                       doc.cantidad_solicitada, doc.costo_unitario
                FROM orden_compra oc
                JOIN proveedor p ON oc.id_proveedor = p.id_proveedor
                JOIN detalle_orden_compra doc ON oc.id_orden = doc.id_orden
                JOIN producto pr ON doc.id_producto = pr.id_producto
                ORDER BY oc.id_orden DESC;
            """)
            return cur.fetchall()
    finally:
        conn.close()


@router.put("/{id_orden}")
def actualizar_orden(id_orden: int, orden: NuevaOrden):
    conn = get_connection()
    try:
        if not orden.items:
            raise HTTPException(status_code=400, detail="La orden debe tener al menos un producto")

        if len({item.id_producto for item in orden.items}) != len(orden.items):
            raise HTTPException(status_code=400, detail="No se puede repetir un producto en la orden")

        for item in orden.items:
            if item.cantidad_solicitada <= 0 or item.costo_unitario < 0:
                raise HTTPException(status_code=400, detail="La cantidad debe ser positiva y el costo no puede ser negativo")

        with conn.cursor() as cur:
            cur.execute("""
                SELECT estado
                FROM orden_compra
                WHERE id_orden = %s
                FOR UPDATE;
            """, (id_orden,))
            resultado = cur.fetchone()

            if not resultado:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            if resultado["estado"] != "PENDIENTE":
                raise HTTPException(status_code=400, detail="Solo se pueden actualizar órdenes pendientes")

            cur.execute("""
                SELECT id_recepcion
                FROM recepcion_mercaderia
                WHERE id_orden = %s
                LIMIT 1;
            """, (id_orden,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail="No se puede modificar una orden que ya tiene recepciones")

            cur.execute("""
                SELECT id_proveedor
                FROM proveedor
                WHERE id_proveedor = %s AND estado = 'ACTIVO';
            """, (orden.id_proveedor,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Proveedor no encontrado o inactivo")

            
            for item in orden.items:
                cur.execute("""
                    SELECT p.id_producto
                    FROM producto p
                    JOIN producto_proveedor pp
                    ON p.id_producto = pp.id_producto
                    WHERE p.id_producto = %s
                    AND pp.id_proveedor = %s
                    AND p.estado = 'ACTIVO';
                """, (item.id_producto, orden.id_proveedor))

                if not cur.fetchone():
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"El producto con ID {item.id_producto} "
                            "no existe, está inactivo o no pertenece "
                            "al proveedor seleccionado"
                        )
                    )

            
            cur.execute("""
                UPDATE orden_compra
                SET fecha_emision = %s,
                    fecha_entrega_prevista = %s,
                    id_proveedor = %s
                WHERE id_orden = %s;
            """, (
                orden.fecha_emision,
                orden.fecha_entrega_prevista,
                orden.id_proveedor,
                id_orden
            ))

            cur.execute(
                "DELETE FROM detalle_orden_compra WHERE id_orden = %s;",
                (id_orden,)
            )

            for item in orden.items:
                cur.execute("""
                    INSERT INTO detalle_orden_compra
                        (cantidad_solicitada, costo_unitario, id_orden, id_producto)
                    VALUES (%s, %s, %s, %s);
                """, (
                    item.cantidad_solicitada,
                    item.costo_unitario,
                    id_orden,
                    item.id_producto
                ))

        conn.commit()
        return {"mensaje": "Orden actualizada correctamente", "id_orden": id_orden}

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()


@router.delete("/{id_orden}")
def eliminar_orden(id_orden: int):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT estado
                FROM orden_compra
                WHERE id_orden = %s
                FOR UPDATE;
            """, (id_orden,))
            resultado = cur.fetchone()

            if not resultado:
                raise HTTPException(status_code=404, detail="Orden no encontrada")

            if resultado["estado"] != "PENDIENTE":
                raise HTTPException(status_code=400, detail="Solo se pueden eliminar órdenes pendientes")

            cur.execute("""
                SELECT id_recepcion
                FROM recepcion_mercaderia
                WHERE id_orden = %s
                LIMIT 1;
            """, (id_orden,))
            if cur.fetchone():
                raise HTTPException(status_code=400, detail="No se puede eliminar una orden que ya tiene recepciones")

            cur.execute(
                "DELETE FROM orden_compra WHERE id_orden = %s;",
                (id_orden,)
            )

        conn.commit()
        return {"mensaje": "Orden eliminada correctamente", "id_orden": id_orden}

    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()
