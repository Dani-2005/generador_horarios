import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

from unefa.asignacion_aulas import capacidad, guardar_aulas
from unefa.conexion import Contexto, Usuario
from unefa.vistas import asignacion_aulas as vista


class AsignacionAulasTest(unittest.TestCase):
    ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 3)

    def test_capacidad_excluye_solo_terreno(self):
        filas = [dict(nombre_asignatura="Defensa Integral I", horas_semanales=4),
                 dict(nombre_asignatura="Inglés", horas_semanales=4)]
        self.assertEqual(capacidad(filas, dict(total=8, franjas=84)), (6, 672))

    @patch("unefa.asignacion_aulas.transaccion")
    def test_coordinador_no_puede_asignar(self, tx):
        ctx = Contexto(Usuario(2, "QA", "Coordinador", 1), 1, 3)
        with self.assertRaisesRegex(ValueError, "superadministrador"):
            guardar_aulas(ctx, {1}, set())
        tx.assert_not_called()

    @patch("unefa.asignacion_aulas.transaccion")
    def test_no_sobrescribe_cambios_concurrentes(self, tx):
        cursor = tx.return_value.__enter__.return_value
        cursor.fetchall.return_value = [dict(id_espacio=4)]
        with self.assertRaisesRegex(ValueError, "cambió"):
            guardar_aulas(self.ctx, {1}, set())
        cursor.executemany.assert_not_called()

    def test_copiar_y_guardar_solo_en_destino(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.withdraw()
        datos = [dict(id_espacio=i, nombre_ubicacion=f"1-0{i}", tipo_espacio="Aula", planta=1)
                 for i in (1, 2)]
        self.enterContext(patch.object(vista, "catalogo", return_value=datos))
        self.enterContext(patch.object(vista, "consultar", return_value=[dict(id_periodo=2, nombre_periodo="Anterior")]))
        leer = self.enterContext(patch.object(vista, "seleccion", side_effect=[{1}, {2, 9}]))
        guardar = self.enterContext(patch.object(vista, "guardar_aulas"))
        self.enterContext(patch.object(vista, "mostrar_guardado"))
        salir = vista.vista_asignacion_aulas(root, self.ctx, {"animaciones": False})
        botones = {b.cget("text"): b for f in root.winfo_children() for b in f.winfo_children()
                   if isinstance(b, ttk.Button)}
        botones["Copiar selección"].invoke()
        leer.assert_called_with(1, 2)
        guardar.assert_not_called()
        botones["Guardar cambios"].invoke()
        guardar.assert_called_once_with(self.ctx, {2}, {1})
        self.assertTrue(salir())
