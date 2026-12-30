import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas.disponibilidad import carga_valida, cobertura, guardar_semana, mostrar_guardado, validar_disponibilidad, vista_disponibilidad
from unefa.vistas.interfaz import avisar_seleccion, icono_advertencia, icono_pregunta, mostrar_aviso


class DisponibilidadTest(unittest.TestCase):
    contexto = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)

    def test_decision_de_cambios_sin_guardar(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.attributes("-alpha", 0)
        root.update()
        acciones = (("Guardar", "Soft.TButton", "guardar"), ("Descartar", "Danger.TButton", "descartar"),
                    ("Cancelar", "TButton", None))

        def pulsar(texto):
            aviso = root.winfo_children()[-1]
            for panel in aviso.winfo_children():
                for barra in panel.winfo_children():
                    for boton in barra.winfo_children():
                        if isinstance(boton, ttk.Button) and boton.cget("text") == texto:
                            boton.invoke()
                            return
            aviso.destroy()
            self.fail("No se encontró el botón solicitado.")

        for texto, _, valor in acciones:
            root.after(50, pulsar, texto)
            resultado = mostrar_aviso(root, "Cambios sin guardar", icono_pregunta,
                                      acciones=acciones, animar=False)
            self.assertEqual(resultado, valor)
            self.assertIsNone(root.grab_current())
            self.assertFalse(root.winfo_children())

    def test_advertencia_sin_relleno_y_con_exclamacion_progresiva(self):
        inicio = icono_advertencia(1, 0)
        medio = icono_advertencia(1, .6)
        final = icono_advertencia(1, 1)
        self.assertEqual(inicio.getpixel((48, 44))[3], 0)
        self.assertGreater(medio.getpixel((48, 44))[3], 200)
        self.assertEqual(medio.getpixel((48, 57))[3], 0)
        self.assertGreater(final.getpixel((48, 57))[3], 200)
        self.assertGreater(final.getpixel((48, 10))[3], 200)
        self.assertEqual(final.getpixel((48, 17))[3], 0)
        self.assertGreater(final.getpixel((48, 24))[3], 200)
        self.assertEqual(final.getpixel((39, 54))[3], 0)

    @patch("unefa.vistas.interfaz.mostrar_aviso")
    def test_aviso_de_bloques_respeta_preferencias(self, mostrar):
        control = unittest.mock.Mock()
        control._root.return_value.ajustes_interfaz = {"animaciones": False}
        avisar_seleccion(control, "uno o varios bloques de horario")
        mostrar.assert_called_once_with(control, "Selección necesaria", icono_advertencia,
                                        animar=False, mensaje="Selecciona uno o varios bloques de horario.")

    @patch("unefa.vistas.interfaz.monotonic")
    def test_aceptar_libera_la_ventana_principal(self, reloj):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.attributes("-alpha", 0)
        padre = ttk.Frame(root)
        padre.pack()
        root.update()
        for animar in (True, False):
            reloj.return_value = 0
            mostrar_guardado(padre, animar=animar)
            root.update()
            self.assertIsNone(root.grab_current())
            fondo, aviso = padre.winfo_children()
            orden = list(map(str, root.tk.call("wm", "stackorder", root)))
            self.assertLess(orden.index(str(root)), orden.index(str(fondo)))
            self.assertLess(orden.index(str(fondo)), orden.index(str(aviso)))
            if not animar:
                self.assertAlmostEqual(float(fondo.attributes("-alpha")), .55, places=2)
            aceptar = next(w for panel in aviso.winfo_children() for w in panel.winfo_children()
                           if isinstance(w, ttk.Button) and w.cget("text") == "Aceptar")
            if animar:
                reloj.return_value = .6
                root.after(40, root.quit)
                root.mainloop()
            aceptar.invoke()
            if animar:
                reloj.return_value = .72
                root.after(40, root.quit)
                root.mainloop()
                self.assertAlmostEqual(float(aviso.attributes("-alpha")), .5, places=2)
                self.assertAlmostEqual(float(fondo.attributes("-alpha")), .275, places=2)
                aceptar.invoke()
                reloj.return_value = .9
                root.after(40, root.quit)
                root.mainloop()
            root.update()
            self.assertIsNone(root.grab_current())
            self.assertFalse(padre.winfo_children())

    def test_aviso_libera_los_clics_al_cambiar_de_ventana(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.attributes("-alpha", 0)
        otra = tk.Toplevel(root)
        otra.attributes("-alpha", 0)
        root.update()
        root.focus_force()
        root.update()
        mostrar_guardado(root)
        root.update()
        self.assertIsNone(root.grab_current())
        aviso = root.winfo_children()[-1]
        self.assertIsNot(aviso, otra)
        otra.focus_force()
        root.update()
        self.assertIs(root.focus_get(), otra)
        self.assertIsNone(root.grab_current())
        self.assertFalse(aviso.winfo_exists())
        root.lift()
        root.focus_force()
        root.update()
        self.assertEqual(root.winfo_children(), [otra])

    def test_dos_guardados_sin_captura_ni_cierre_por_tiempo(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.attributes("-alpha", 0)
        root.update()
        for intento in range(2):
            mostrar_guardado(root)
            root.update()
            self.assertIsNone(root.grab_current())
            fondo, aviso = root.winfo_children()
            if intento == 0:
                fondo.event_generate("<Button-1>")
            else:
                root.after(8600, root.quit)
                root.mainloop()
                self.assertTrue(aviso.winfo_exists())
                self.assertTrue(fondo.winfo_exists())
                aceptar = next(w for panel in aviso.winfo_children() for w in panel.winfo_children()
                               if isinstance(w, ttk.Button) and w.cget("text") == "Aceptar")
                aceptar.invoke()
                root.after(400, root.quit)
                root.mainloop()
            self.assertFalse(aviso.winfo_exists())
            self.assertFalse(fondo.winfo_exists())
            self.assertIsNone(root.grab_current())

    def test_cobertura_semanal(self):
        self.assertEqual(cobertura("8", 6, 10)[0], 0.75)
        self.assertIn("Faltan 2", cobertura("8", 6, 10)[1])
        self.assertIn("sin margen", cobertura("8", 8, 10)[1])
        self.assertIn("4 h de margen", cobertura("8", 12, 18)[1])
        self.assertIn("Reduce", cobertura("8", 12, 10)[1])
        for valor in ("", "0", "11", "-1"):
            self.assertEqual(cobertura(valor, 8, 10)[0], 0)

    def test_topes_por_dedicacion(self):
        for tope in (10, 18, 30, 36):
            self.assertTrue(carga_valida(str(tope), tope))
            self.assertTrue(carga_valida("1", tope))
            for texto in ("", "0", "00", "70", "-1", "1.5", "abc", str(tope + 1)):
                self.assertFalse(carga_valida(texto, tope))

    def test_disponibilidad_cuenta_bloques_distintos_y_permite_reemplazos(self):
        actuales = {(1, i) for i in range(1, 19)}
        validar_disponibilidad(actuales, {(1, 1): 1}, 18)
        validar_disponibilidad(actuales, {(1, 1): 0, (2, 1): 1}, 18)
        with self.assertRaisesRegex(ValueError, "19 disponibles"):
            validar_disponibilidad(actuales, {(1, 1): 1, (2, 1): 1}, 18)
        self.assertIn("Reduce", cobertura("10", 19, 18)[1])

    @patch("unefa.vistas.disponibilidad.transaccion")
    def test_cero_y_disponibilidad_excesiva_no_se_guardan(self, tx):
        with self.assertRaisesRegex(ValueError, "mínima"):
            guardar_semana(self.contexto, 3, "0", {})
        tx.assert_not_called()
        cursor = tx.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"horas_maximas": 18}
        cursor.fetchall.return_value = [dict(id_dia=1, id_bloque=i) for i in range(18)]
        with self.assertRaisesRegex(ValueError, "19 disponibles"):
            guardar_semana(self.contexto, 3, "10", {(2, 1): 1})
        cursor.executemany.assert_not_called()
        self.assertTrue(all("INSERT" not in call.args[0] for call in cursor.execute.call_args_list))

    @patch("unefa.vistas.disponibilidad.docentes_globales", return_value=[(1, "Prueba")])
    @patch("unefa.vistas.disponibilidad.consultar")
    @patch("unefa.vistas.disponibilidad.DisponibilidadSemanal")
    def test_rechaza_70_sin_guardar_el_7(self, semana, consultar, docentes):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        root.withdraw()
        consultar.return_value = [dict(tope=18, tipo="Medio tiempo", registrada=10, nombre_docente="Prueba")]
        vista_disponibilidad(root, self.contexto)
        controles = [w for marco in root.winfo_children() for w in marco.winfo_children()]
        entrada = next(w for w in controles if type(w) is ttk.Entry)
        guardar = next(w for w in controles if isinstance(w, ttk.Button) and w.cget("text") == "Guardar cambios")
        entrada.delete(0, "end")
        entrada.insert(0, "0")
        self.assertEqual(entrada.get(), "")
        entrada.insert(0, "70")
        self.assertEqual(entrada.get(), "")
        entrada.insert(0, "7")
        entrada.insert("end", "0")
        self.assertEqual(entrada.get(), "7")
        self.assertTrue(guardar.instate(["disabled"]))
        entrada.delete(0, "end")
        entrada.insert(0, "18")
        self.assertEqual(entrada.get(), "18")
        self.assertTrue(guardar.instate(["!disabled"]))
        tablero = semana.return_value
        tablero.bloques = {i: {"esta_disponible": int(i < 17)} for i in range(19)}
        tablero.seleccion = {16, 17, 18}
        disponible = next(w for w in controles if isinstance(w, ttk.Button) and w.cget("text") == "Disponible")
        with patch("unefa.vistas.disponibilidad.advertir") as aviso:
            disponible.invoke()
            aviso.assert_called_once()
        self.assertEqual(sum(f["esta_disponible"] for f in tablero.bloques.values()), 17)

    @patch("unefa.vistas.disponibilidad.transaccion")
    def test_carga_y_bloques_en_una_transaccion(self, tx):
        cursor = tx.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"horas_maximas": 10}
        guardar_semana(self.contexto, 3, "8", {(1, 1): 1, (2, 3): 0})
        tx.assert_called_once()
        self.assertEqual(cursor.execute.call_args.args[1], (2, 3, 8, 8))
        self.assertEqual(cursor.executemany.call_args.args[1], [(2, 3, 1, 1, 1), (2, 3, 2, 3, 0)])

    @patch("unefa.vistas.disponibilidad.transaccion")
    def test_exceso_no_guarda_bloques(self, tx):
        cursor = tx.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"horas_maximas": 10}
        with self.assertRaisesRegex(ValueError, "10 horas"):
            guardar_semana(self.contexto, 3, "11", {(1, 1): 1})
        cursor.execute.assert_called_once()
        cursor.executemany.assert_not_called()

    @patch("unefa.vistas.disponibilidad.transaccion")
    def test_coordinador_sin_habilitacion(self, tx):
        cursor = tx.return_value.__enter__.return_value
        cursor.fetchone.return_value = None
        contexto = Contexto(Usuario(2, "QA", "Coordinador", 1), 1, 2)
        with self.assertRaisesRegex(ValueError, "habilita"):
            guardar_semana(contexto, 3, "8", {(1, 1): 1})
        cursor.execute.assert_called_once()
        cursor.executemany.assert_not_called()
