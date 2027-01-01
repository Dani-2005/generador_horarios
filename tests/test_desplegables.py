import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from unefa.vistas.interfaz import configurar_tema
from unefa.vistas.secciones import navegar_materias


class DesplegablesTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        if self.root.tk.call("tk", "windowingsystem") != "win32":
            self.skipTest("Prueba del desplegable nativo en Windows")
        self.root.attributes("-alpha", 0)
        configurar_tema(self.root)
        self.combo = ttk.Combobox(self.root, values=("A", "B", "C"), state="readonly")
        self.combo.pack()
        self.root.update()
        self.lista = str(self.combo) + ".popdown"

    def estado(self):
        llamar = self.root.tk.call
        return llamar("winfo", "rooty", self.lista), llamar("wm", "attributes", self.lista, "-alpha")

    def abrir(self):
        self.root.tk.call("ttk::combobox::Post", str(self.combo))
        self.root.update()

    def test_inicial_materia_en_tabla_y_desplegable(self):
        nombres = ["Álgebra", "Bases de Datos", "Biología", "Investigación de Operaciones"]
        tabla = ttk.Treeview(self.root, columns=("materia",), height=2)
        tabla.pack()
        for i, nombre in enumerate(nombres):
            tabla.insert("", "end", iid=str(i), values=(nombre,))
        self.combo.configure(values=[f"MAT-{i} · {n}" for i, n in enumerate(nombres)])
        navegar_materias(tabla, self.combo, nombres)
        tabla.focus_force()
        self.root.update()
        for tecla, indice in (("i", 3), ("a", 0), ("b", 1), ("b", 2), ("b", 1)):
            tabla.event_generate(f"<KeyPress-{tecla}>")
            self.root.update()
            self.assertEqual(tabla.selection(), (str(indice),))
        self.combo.focus_force()
        self.root.update()
        self.combo.event_generate("<KeyPress-b>")
        self.assertEqual(self.combo.current(), 1)
        self.abrir()
        lista = self.lista + ".f.l"
        self.root.tk.call("event", "generate", lista, "<KeyPress-i>")
        self.root.tk.call("event", "generate", lista, "<KeyPress-Return>")
        self.root.update()
        self.assertEqual(self.combo.current(), 3)

    def cerrar(self):
        self.root.tk.call("ttk::combobox::Unpost", str(self.combo))
        self.root.update()

    def test_rueda_no_retrocede_tras_salir_del_borde_superior(self):
        self.comprobar_rueda()

    def test_rueda_cancela_desplazamiento_sin_animacion(self):
        self.root.ajustes_interfaz["animaciones"] = False
        self.comprobar_rueda()

    def comprobar_rueda(self):
        llamar = self.root.tk.call
        self.combo.configure(values=list(range(80)), height=6)
        self.combo.current(0)
        self.abrir()
        filas = self.lista + ".f.l"
        # La animación puede mover el borde bajo el puntero mientras sigue pulsado.
        llamar("event", "generate", filas, "<Leave>", "-state", 256, "-x", 8, "-y", -2)
        llamar("event", "generate", filas, "<MouseWheel>", "-delta", -120)
        inicio = llamar(filas, "yview")[0]
        self.assertGreater(inicio, 0)
        self.root.after(300, self.root.quit)
        self.root.mainloop()
        self.assertEqual(llamar(filas, "yview")[0], inicio)
        self.assertEqual(self.combo.current(), 0)
        llamar("event", "generate", filas, "<MouseWheel>", "-delta", 120)
        self.assertLess(llamar(filas, "yview")[0], inicio)

    @patch("unefa.vistas.interfaz.monotonic")
    def test_cierre_devuelve_el_control_y_permite_reabrir(self, reloj):
        def avanzar(instante):
            reloj.return_value = instante
            self.root.after(50, self.root.quit)
            self.root.mainloop()

        llamar = self.root.tk.call
        reloj.return_value = 0
        self.abrir()
        avanzar(0.2)
        destino = self.estado()
        self.cerrar()
        avanzar(0.28)
        self.assertTrue(llamar("winfo", "ismapped", self.lista))
        self.assertNotEqual(self.estado()[0], destino[0])
        self.assertAlmostEqual(self.estado()[1], 0.5, places=2)
        self.assertNotEqual(str(llamar("grab", "current", str(self.combo))), self.lista)
        self.abrir()
        avanzar(0.5)
        self.assertEqual(self.estado(), destino)
        self.assertFalse(llamar("wm", "attributes", self.lista, "-disabled"))
        self.cerrar()
        avanzar(0.7)
        self.assertFalse(llamar("winfo", "ismapped", self.lista))
        self.assertEqual(self.estado()[1], 1)

    @patch("unefa.vistas.interfaz.monotonic")
    def test_reapertura_y_preferencia(self, reloj):
        reloj.return_value = 0
        self.root.ajustes_interfaz["animaciones"] = False
        self.abrir()
        destino = self.estado()
        self.assertEqual(destino[1], 1)
        self.cerrar()

        self.root.ajustes_interfaz["animaciones"] = True
        self.abrir()
        self.assertNotEqual(self.estado()[0], destino[0])
        self.assertLess(self.estado()[1], 1)
        self.cerrar()
        self.assertEqual(self.estado()[1], 1)
        self.abrir()
        reloj.return_value = 0.3
        self.root.after(50, self.root.quit)
        self.root.mainloop()
        self.assertEqual(self.estado(), destino)
        self.cerrar()
