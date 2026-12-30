import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas.catalogos import CARRERAS, vista_catalogo
from unefa.vistas.interfaz import confirmar_accion


def controles(padre, tipo):
    for hijo in padre.winfo_children():
        if isinstance(hijo, tipo):
            yield hijo
        yield from controles(hijo, tipo)


class AvisosTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.root.attributes("-alpha", 0)
        self.root.ajustes_interfaz = {"animaciones": False}
        self.root.update()

    def pulsar(self, texto):
        next(b for b in controles(self.root, ttk.Button) if b.cget("text") == texto).invoke()

    @patch("unefa.vistas.catalogos.consultar", return_value=[])
    @patch("unefa.vistas.catalogos.transaccion")
    def test_guardar_carrera_y_corregir_campos(self, transaccion, consultar):
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), None, None)
        vista_catalogo(self.root, ctx, CARRERAS)
        self.pulsar("Nuevo")
        self.root.update()
        formulario = self.root.grab_current()
        self.pulsar("Guardar")
        self.root.update()
        transaccion.assert_not_called()
        self.assertIn("No se pudo completar la operación", [w.title() for w in controles(formulario, tk.Toplevel)])
        self.pulsar("Aceptar")
        self.root.update()
        self.assertIs(self.root.grab_current(), formulario)
        for campo, valor in zip(controles(formulario, ttk.Entry), ("QA", "Carrera de prueba")):
            campo.insert(0, valor)
        self.pulsar("Guardar")
        self.root.update()
        transaccion.return_value.__exit__.assert_called_once_with(None, None, None)
        self.assertFalse(formulario.winfo_exists())
        self.assertIn("Cambios guardados", [w.title() for w in controles(self.root, tk.Toplevel)])
        self.pulsar("Aceptar")
        self.root.update()
        self.assertIsNone(self.root.grab_current())
        self.assertFalse(list(controles(self.root, tk.Toplevel)))

    def test_eliminar_requiere_confirmacion_explicita(self):
        for boton in ("Cancelar", "Eliminar"):
            self.root.after(60, self.pulsar, boton)
            respuesta = confirmar_accion("Eliminar registro", "¿Eliminar?", parent=self.root, eliminar=True)
            self.assertEqual(respuesta, boton == "Eliminar")
            self.assertIsNone(self.root.grab_current())

    @patch("unefa.vistas.catalogos.consultar", return_value=[])
    @patch("unefa.vistas.catalogos.transaccion")
    def test_error_al_confirmar_no_muestra_exito(self, transaccion, consultar):
        transaccion.return_value.__exit__.side_effect = ValueError("Error de prueba")
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), None, None)
        vista_catalogo(self.root, ctx, CARRERAS)
        self.pulsar("Nuevo")
        self.root.update()
        formulario = self.root.grab_current()
        for campo in controles(formulario, ttk.Entry):
            campo.insert(0, "QA")
        self.pulsar("Guardar")
        self.root.update()
        titulos = [w.title() for w in controles(self.root, tk.Toplevel)]
        self.assertIn("No se pudo completar la operación", titulos)
        self.assertNotIn("Cambios guardados", titulos)
        self.assertTrue(formulario.winfo_exists())
