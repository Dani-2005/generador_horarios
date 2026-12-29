import tkinter as tk
from unittest import TestCase
from unittest.mock import patch

from unefa.vistas import interfaz


class InterruptorTest(TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Se requiere un entorno gráfico Tk.")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.valor = tk.BooleanVar(master=self.root, value=False)
        self.ajustes = {"animaciones": True}
        self.boton = interfaz.interruptor(self.root, self.valor, ajustes=self.ajustes)
        self.reloj = self.enterContext(patch.object(interfaz, "monotonic", return_value=0))
        self.programar = self.enterContext(patch.object(self.boton, "after", return_value="cuadro"))
        self.cancelar = self.enterContext(patch.object(self.boton, "after_cancel"))
        self.dibujar = self.enterContext(patch.object(interfaz, "imagen_interruptor",
                                                     wraps=interfaz.imagen_interruptor))

    def avanzar(self, tiempo):
        self.reloj.return_value = tiempo
        self.programar.call_args.args[1]()
        return self.dibujar.call_args.args[0]

    def test_invierte_desde_la_posicion_actual(self):
        self.boton.invoke()
        self.assertTrue(self.valor.get())
        self.assertAlmostEqual(self.avanzar(.10), .5)
        self.boton.invoke()
        self.cancelar.assert_called_once_with("cuadro")
        self.assertFalse(self.valor.get())
        self.assertAlmostEqual(self.avanzar(.15), .25)
        self.assertEqual(self.avanzar(.25), 0)

    def test_sin_animacion_cambia_de_inmediato(self):
        self.ajustes["animaciones"] = False
        self.boton.invoke()
        self.programar.assert_not_called()
        self.dibujar.assert_called_once_with(1)
        self.assertEqual(self.boton.cget("text").strip(), "Sí")

    def test_destruir_cancela_la_transicion(self):
        self.boton.invoke()
        self.boton.destroy()
        self.cancelar.assert_called_once_with("cuadro")
        self.assertFalse(self.valor.trace_info())

    def test_cambio_programatico_anima_sin_invocar_el_comando(self):
        self.valor.set(True)
        self.assertAlmostEqual(self.avanzar(.10), .5)
        self.valor.set(False)
        self.assertEqual(self.avanzar(.25), 0)
        self.assertEqual(self.boton.cget("text").strip(), "No")
