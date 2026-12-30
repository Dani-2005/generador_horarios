import tkinter as tk
import unittest
from tkinter import ttk

from unefa.vistas.calendario import campo_fecha


class CalendarioTest(unittest.TestCase):
    def setUp(self):
        try:
            self.raiz = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.raiz.withdraw()
        self.addCleanup(self.raiz.destroy)
        self.inicio = tk.StringVar(self.raiz, "2028-02-28")
        self.fin = tk.StringVar(self.raiz)

    def abrir(self, boton):
        boton.invoke()
        self.raiz.update()
        ventana, = boton.winfo_children()
        cuerpo = next(w for w in ventana.winfo_children() if isinstance(w, ttk.Frame))
        return {w.cget("text"): w for w in cuerpo.grid_slaves() if isinstance(w, ttk.Button)}

    def test_fin_bisiesto(self):
        boton = campo_fecha(self.raiz, self.fin, self.inicio)
        dias = self.abrir(boton)
        self.assertTrue(dias["28"].instate(["disabled"]))
        dias["29"].invoke()
        self.assertEqual(self.fin.get(), "2028-02-29")
        self.assertIn("29/02/2028", boton.cget("text"))

    def test_editar_cancelar_y_cambiar_de_anio(self):
        self.inicio.set("2027-12-01")
        boton = campo_fecha(self.raiz, self.inicio)
        self.abrir(boton)["Cancelar"].invoke()
        self.assertEqual(self.inicio.get(), "2027-12-01")
        dias = self.abrir(boton)
        dias["›"].invoke()
        cuerpo = dias["›"].master
        next(w for w in cuerpo.grid_slaves() if w.cget("text") == "1").invoke()
        self.assertEqual(self.inicio.get(), "2028-01-01")
