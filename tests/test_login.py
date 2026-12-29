import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from unefa.conexion import Usuario
from unefa.vistas import login


def controles(padre):
    for hijo in padre.winfo_children():
        yield hijo
        yield from controles(hijo)


class AccesoTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Se requiere un entorno gráfico Tk.")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.almacen = self.enterContext(patch.object(login, "credenciales"))
        self.autenticar = self.enterContext(patch.object(login, "autenticar"))
        self.autenticar.return_value = Usuario(1, "ejemplo", "Superadministrador", None)
        self.abrir = Mock()

    def formulario(self, guardada=None):
        self.almacen.leer.return_value = guardada
        login.vista_login(self.root, self.abrir)
        widgets = list(controles(self.root))
        self.usuario, self.clave = [w for w in widgets if isinstance(w, ttk.Entry)]
        self.botones = {w["text"].strip(): w for w in widgets if isinstance(w, (ttk.Button, ttk.Checkbutton, tk.Checkbutton))}
        self.recordar = self.botones["Recordar mis credenciales en esta PC"]

    def recuerda(self):
        return self.root.getboolean(self.root.getvar(self.recordar["variable"]))

    def test_interruptor_sin_ayuda_de_acceso(self):
        self.formulario(("ejemplo", "guardada"))
        self.assertNotIn("Ayuda de acceso", self.botones)
        self.assertIsInstance(self.recordar, tk.Checkbutton)
        self.assertTrue(self.recordar["image"])
        self.assertTrue(self.recuerda())
        self.recordar.invoke()
        self.assertFalse(self.recuerda())
        self.almacen.olvidar.assert_not_called()
        self.botones["Entrar"].invoke()
        self.almacen.olvidar.assert_called_once()

    def test_solo_guarda_tras_validar(self):
        self.formulario()
        self.assertFalse(self.recuerda())
        self.usuario.insert(0, "ejemplo")
        self.recordar.invoke()
        self.autenticar.side_effect = [None, self.autenticar.return_value]
        self.clave.insert(0, "incorrecta")
        self.botones["Entrar"].invoke()
        self.almacen.guardar.assert_not_called()
        self.abrir.assert_not_called()
        self.clave.insert(0, "válida")
        self.botones["Entrar"].invoke()
        self.almacen.guardar.assert_called_once_with("ejemplo", "válida")

    def test_valida_sin_mostrar_clave_guardada(self):
        self.formulario(("ejemplo", "guardada"))
        self.assertEqual(self.clave.get(), "")
        self.abrir.assert_not_called()
        self.botones["Entrar"].invoke()
        self.autenticar.assert_called_once_with("ejemplo", "guardada")
        self.abrir.assert_called_once()

    def test_cambiar_usuario_descarta_la_clave(self):
        self.formulario(("ejemplo", "guardada"))
        self.usuario.insert("end", "2")
        self.botones["Entrar"].invoke()
        self.autenticar.assert_not_called()
        self.assertFalse(self.recuerda())
        self.botones["Olvidar cuenta"].invoke()
        self.almacen.olvidar.assert_called_once()
        self.assertEqual(self.usuario.get(), "")

    def test_sin_almacen_se_puede_entrar(self):
        self.almacen.leer.side_effect = OSError()
        self.formulario()
        self.assertEqual(self.recordar.cget("state"), "disabled")
        self.usuario.insert(0, "ejemplo")
        self.clave.insert(0, "válida")
        self.botones["Entrar"].invoke()
        self.almacen.guardar.assert_not_called()
        self.abrir.assert_called_once()
