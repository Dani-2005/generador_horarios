from threading import local
import unittest
from unittest.mock import MagicMock, patch

from unefa import conexion


@patch.object(conexion, "_lecturas", new_callable=local)
@patch.object(conexion, "conectar")
class LecturasTest(unittest.TestCase):
    def test_reutiliza_conexion_pero_actualiza_datos(self, conectar, lecturas):
        db = conectar.return_value
        cursor = db.cursor.return_value.__enter__.return_value
        cursor.fetchall.side_effect = [[{"total": 1}], [{"total": 2}]]
        sql = "SELECT COUNT(*) AS total FROM secciones"
        self.assertEqual(conexion.consultar(sql), [{"total": 1}])
        self.assertEqual(conexion.consultar(sql), [{"total": 2}])
        conectar.assert_called_once()
        self.assertIs(db.autocommit, True)
        self.assertEqual(cursor.execute.call_count, 2)
        conexion.cerrar_lectura()
        db.close.assert_called_once()
        self.assertFalse(hasattr(lecturas, "conexion"))

    def test_renueva_conexion_cerrada(self, conectar, lecturas):
        anterior = MagicMock()
        anterior.is_connected.return_value = False
        lecturas.conexion = anterior
        conexion.consultar("SELECT 1")
        anterior.close.assert_called_once()
        self.assertIs(lecturas.conexion, conectar.return_value)
        conectar.assert_called_once()
