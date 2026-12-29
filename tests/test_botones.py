import tkinter as tk
from tkinter import ttk
import unittest

from unefa.vistas.interfaz import configurar_tema
from unefa.vistas.botones import PALETAS, PASOS


class BotonesTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        self.root.attributes("-alpha", 0)
        configurar_tema(self.root)

    def esperar(self):
        self.root.after(270, self.root.quit)
        self.root.mainloop()

    def test_estilos_conservan_tamano_y_respetan_estado(self):
        self.root.ajustes_interfaz["animaciones"] = False
        for nombre in PALETAS:
            boton = ttk.Button(self.root, style=nombre, text="Guardar")
            boton.pack()
            self.root.update()
            tamano = boton.winfo_geometry()
            boton.event_generate("<Enter>")
            self.root.update_idletasks()
            self.assertEqual(boton["style"], f"Paso{PASOS}.{nombre}")
            self.assertEqual(boton.winfo_geometry(), tamano)
            boton.event_generate("<Leave>")
            boton.state(["disabled"])
            boton.event_generate("<Enter>")
            self.assertEqual(boton["style"], nombre)
            boton.destroy()

    def test_entrada_salida_y_destruccion(self):
        boton = ttk.Button(self.root, text="Editar")
        boton.pack()
        self.root.update()
        boton.event_generate("<Enter>")
        self.esperar()
        self.assertEqual(boton["style"], f"Paso{PASOS}.TButton")
        boton.event_generate("<Leave>")
        self.esperar()
        self.assertEqual(boton["style"], "TButton")
        boton.event_generate("<Enter>")
        boton.event_generate("<Leave>")
        boton.event_generate("<Enter>")
        boton.destroy()
        self.esperar()
