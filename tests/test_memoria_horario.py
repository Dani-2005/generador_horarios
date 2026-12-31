import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import Mock, patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas import generar_horario as vista


class MemoriaHorarioTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.usuario = Usuario(1, "prueba", "Superadministrador", None)
        self.sesion = {}
        self.hilo = self.enterContext(patch.object(vista, "Thread"))
        self.enterContext(patch.object(vista, "verificar_migracion"))
        self.enterContext(patch.object(vista, "HorarioSemanal"))
        self.enterContext(patch.object(vista, "diagnostico", return_value=(
            [dict(destino=None, nombre_asignatura="Curso", horas_semanales=2)], dict(total=1, franjas=84))))

    def abrir(self, periodo=1, ajustes=None):
        self.panel = ttk.Frame(self.root)
        vista.vista_generar_horario(self.panel, Contexto(self.usuario, 1, periodo), Mock(), self.sesion, ajustes)
        controles = [w for marco in self.panel.winfo_children() for w in marco.winfo_children()]
        self.botones = {w.cget("text"): w for w in controles if isinstance(w, ttk.Button)}
        self.nombre = next(w for w in controles if type(w) is ttk.Entry)
        self.seccion = next(w for w in controles if isinstance(w, ttk.Combobox))

    @patch.object(vista, "versiones")
    def test_otro_horario_requiere_preferencia_y_propuesta_o_version(self, versiones):
        self.abrir()
        self.assertNotIn("Generar otro horario", self.botones)
        versiones.assert_not_called()
        self.panel.destroy()
        versiones.return_value = []
        self.abrir(ajustes={"otro_horario": True})
        self.assertFalse(self.botones["Generar otro horario"].winfo_manager())
        self.panel.destroy()
        versiones.return_value = [{"id_horario_maestro": 1}]
        self.abrir(ajustes={"otro_horario": True})
        otro = self.botones["Generar otro horario"]
        self.assertEqual(otro.winfo_manager(), "pack")
        otro.invoke()
        self.assertTrue(self.hilo.call_args.kwargs["args"][2])
        self.assertTrue(otro.instate(["disabled"]))

    def test_recupera_busqueda_y_vista_previa_por_periodo(self):
        self.abrir()
        self.botones["Generar horario"].invoke()
        self.panel.destroy()
        propuesta = ([dict(id_espacio=1, id_seccion=1)], (), (0, 1, 0, 0), {"D1": [], "D2": []})
        self.sesion[1, 1].cola.put(("horario", ("firma", propuesta)))
        self.abrir()
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.hilo.assert_called_once()
        self.seccion.current(1)
        self.seccion.event_generate("<<ComboboxSelected>>")
        self.nombre.delete(0, "end")
        self.nombre.insert(0, "Mi horario")
        self.panel.destroy()
        self.abrir(2)
        self.assertFalse(self.seccion.get())
        self.panel.destroy()
        self.abrir()
        self.assertEqual(self.seccion.get(), "D2")
        self.assertEqual(self.nombre.get(), "Mi horario")
        guardar = self.botones["Guardar horarios"]
        self.assertTrue(guardar.instate(["!disabled"]))
        with patch.object(vista, "cargar_datos", return_value=[]), patch.object(vista, "advertir") as aviso, \
                patch.object(vista, "guardar_version") as escribir:
            guardar.invoke()
            aviso.assert_called_once()
            escribir.assert_not_called()
