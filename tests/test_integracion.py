
import os
import unittest
from decimal import Decimal
from contextlib import closing

from fastapi import HTTPException
from app.db import get_connection
from app.routes.ordenes import (
    NuevaOrden,
    crear_orden_completa,
    listar_ordenes_detalladas,
    actualizar_orden,
    eliminar_orden
)
from app.routes.recepciones import (
    RecepcionRequest,
    procesar_recepcion_acid
)


class TestIntegracion(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if os.getenv("DB_NAME") != "minimarket_rollback_test":
            raise RuntimeError(
                "Las pruebas requieren minimarket_rollback_test"
            )

        with closing(get_connection()) as conn:
            if conn.info.dbname != "minimarket_rollback_test":
                raise RuntimeError("Base de datos incorrecta")

    def consulta(self, sql, parametros=()):
        with closing(get_connection()) as conn:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(sql, parametros)
                    if cur.description:
                        return cur.fetchall()

    def datos_orden(self, cantidad=20, costo="9.75"):
        return NuevaOrden(
            id_proveedor=1,
            fecha_emision="2026-12-09",
            fecha_entrega_prevista="2026-12-20",
            items=[
                {
                    "id_producto": 1,
                    "cantidad_solicitada": cantidad,
                    "costo_unitario": costo
                }
            ]
        )

    def limpiar_orden(self, id_orden):
        registros = self.consulta(
            "SELECT id_orden FROM orden_compra "
            "WHERE id_orden = %s",
            (id_orden,)
        )

        if registros:
            eliminar_orden(id_orden)

    def crear_orden_prueba(self):
        resultado = crear_orden_completa(self.datos_orden())
        id_orden = resultado["id_orden"]
        self.addCleanup(self.limpiar_orden, id_orden)
        return id_orden

    def test_crud_ordenes(self):
        # POST
        id_orden = self.crear_orden_prueba()

        # GET
        ordenes = listar_ordenes_detalladas()
        orden = next(
            o for o in ordenes
            if o["id_orden"] == id_orden
        )

        self.assertEqual(orden["estado"], "PENDIENTE")
        self.assertEqual(orden["cantidad_solicitada"], 20)
        self.assertEqual(
            orden["costo_unitario"], Decimal("9.75")
        )

        # PUT
        actualizar_orden(
            id_orden,
            self.datos_orden(30, "10.50")
        )

        ordenes = listar_ordenes_detalladas()
        orden = next(
            o for o in ordenes
            if o["id_orden"] == id_orden
        )

        self.assertEqual(orden["cantidad_solicitada"], 30)
        self.assertEqual(
            orden["costo_unitario"], Decimal("10.50")
        )

        # DELETE
        eliminar_orden(id_orden)

        self.assertEqual(
            self.consulta(
                "SELECT * FROM orden_compra "
                "WHERE id_orden = %s",
                (id_orden,)
            ),
            []
        )

        # Verificar eliminacion en cascada
        self.assertEqual(
            self.consulta(
                "SELECT * FROM detalle_orden_compra "
                "WHERE id_orden = %s",
                (id_orden,)
            ),
            []
        )

        # Eliminar una orden inexistente
        with self.assertRaises(HTTPException) as error:
            eliminar_orden(id_orden)

        self.assertEqual(error.exception.status_code, 404)

    def estado_inventario(self):
        return self.consulta("""
            SELECT
                (SELECT cantidad_disponible
                 FROM existencia
                 WHERE id_lote = 1
                 AND id_ubicacion = 1) AS disponible,

                (SELECT cantidad_reservada
                 FROM existencia
                 WHERE id_lote = 1
                 AND id_ubicacion = 1) AS reservado,

                (SELECT COUNT(*)
                 FROM recepcion_mercaderia) AS recepciones,

                (SELECT COUNT(*)
                 FROM detalle_recepcion) AS detalles,

                (SELECT COUNT(*)
                 FROM movimiento_inventario) AS movimientos
        """)

    def test_rollback_recepcion(self):
        id_orden = self.crear_orden_prueba()

        self.consulta("""
            ALTER TABLE movimiento_inventario
            ADD CONSTRAINT chk_test_rollback_auto
            CHECK (
                observaciones IS DISTINCT FROM
                'PRUEBA_ROLLBACK_AUTOMATICA'
            )
        """)

        self.addCleanup(
            self.consulta,
            """
            ALTER TABLE movimiento_inventario
            DROP CONSTRAINT chk_test_rollback_auto
            """
        )

        antes = self.estado_inventario()

        recepcion = RecepcionRequest(
            id_orden=id_orden,
            fecha_recepcion="2026-12-09",
            id_lote=1,
            id_producto=1,
            id_ubicacion=1,
            cantidad_recibida=20,
            cantidad_aceptada=20,
            cantidad_rechazada=0,
            observaciones="PRUEBA_ROLLBACK_AUTOMATICA"
        )

        with self.assertRaises(HTTPException) as error:
            procesar_recepcion_acid(recepcion)

        self.assertEqual(error.exception.status_code, 400)

        self.assertIn(
            "chk_test_rollback_auto",
            str(error.exception.detail)
        )

        despues = self.estado_inventario()

        self.assertEqual(antes, despues)

        orden = self.consulta(
            "SELECT estado FROM orden_compra "
            "WHERE id_orden = %s",
            (id_orden,)
        )

        self.assertEqual(orden[0]["estado"], "PENDIENTE")

        self.assertEqual(
            self.consulta(
                "SELECT * FROM recepcion_mercaderia "
                "WHERE id_orden = %s",
                (id_orden,)
            ),
            []
        )


if __name__ == "__main__":
    unittest.main()
