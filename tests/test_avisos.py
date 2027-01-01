import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas.catalogos import CARRERAS, FUENTES, PERIODOS, SEMESTRES, vista_catalogo
from unefa.vistas.espacios import ESPACIOS
from unefa.vistas.secciones import SECCIONES
from unefa.vistas.configuracion import vista_configuracion
from unefa.vistas.docentes import DOCENTES
from mysql.connector import Error
from unefa.vistas.interfaz import confirmar_accion, informar_error
from unefa.vistas.materias import SISTEMAS
from unefa.vistas import visor_horarios


def controles(padre, tipo):
    for hijo in padre.winfo_children():
        if isinstance(hijo, tipo):
            yield hijo
        yield from controles(hijo, tipo)


class ErroresTest(unittest.TestCase):
    @patch("unefa.vistas.interfaz.advertir")
    def test_avisos_sin_detalles_sql(self, advertir):
        for codigo, mensaje in [(1451, "No se puede borrar el aula porque tiene información asociada."),
                                (1062, "Ya existe un registro"), (1452, "Uno de los registros"),
                                (9999, "No se pudo completar"), (1644, "Carga inválida")]:
            with self.subTest(codigo=codigo):
                error = Error(msg="Carga inválida" if codigo == 1644 else "SQL privado", errno=codigo)
                informar_error(None, error, al_eliminar="el aula")
                detalle = advertir.call_args.args[1]
                self.assertIn(mensaje, detalle)
                self.assertNotIn("SQL privado", detalle)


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

    def test_eliminar_carrera_con_semestres(self):
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)
        filas = [dict(id_carrera=1, codigo_carrera="SIS", nombre_carrera="Sistemas")]
        with (patch("unefa.vistas.catalogos.consultar", return_value=filas),
              patch("unefa.vistas.catalogos.transaccion") as transaccion,
              patch("unefa.vistas.catalogos.confirmar_accion", return_value=True),
              patch("unefa.vistas.interfaz.advertir") as advertir):
            cursor = transaccion.return_value.__enter__.return_value
            cursor.execute.side_effect = Error(errno=1451, msg="Cannot delete or update a parent row: "
                                               "CONSTRAINT `fk_semestres_carrera` FOREIGN KEY")
            vista_catalogo(self.root, ctx, CARRERAS)
            next(controles(self.root, ttk.Treeview)).selection_set("1")
            self.pulsar("Eliminar")
            self.assertEqual(advertir.call_args.args[1],
                             "No se puede borrar la carrera porque tiene semestres asociados.")

    def test_eliminar_version_desde_visor(self):
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)
        version = dict(id_horario_maestro=8, descripcion_version="Prueba", estado="Publicado",
                       nombre_carrera="Sistemas", nombre_periodo="2027-I")
        with (patch.object(visor_horarios, "verificar_migracion"),
              patch.object(visor_horarios, "versiones", side_effect=[[version], []]),
              patch.object(visor_horarios, "celdas", return_value=[]),
              patch.object(visor_horarios, "HorarioSemanal"),
              patch.object(visor_horarios, "confirmar_accion", side_effect=[False, True]) as confirmar,
              patch.object(visor_horarios, "mostrar_guardado"),
              patch.object(visor_horarios, "eliminar_version") as eliminar):
            visor_horarios.vista_visor_horarios(self.root, ctx)
            self.pulsar("Eliminar horario")
            eliminar.assert_not_called()
            self.assertIn("#8", confirmar.call_args.args[1])
            self.assertIn("todas las secciones", confirmar.call_args.args[1])
            self.pulsar("Eliminar horario")
            eliminar.assert_called_once_with(ctx, 8, "Publicado")
            boton = next(b for b in controles(self.root, ttk.Button) if b.cget("text") == "Eliminar horario")
            self.assertTrue(boton.instate(["disabled"]))

    @patch("unefa.vistas.catalogos.consultar")
    def test_buscar_algebra_sin_acento(self, consultar):
        fila = dict.fromkeys((clave for clave, _, _ in SISTEMAS.columnas), "")
        consultar.return_value = [dict(fila, id_materia=1, nombre_asignatura="Álgebra Lineal"),
                                  dict(fila, id_materia=2, nombre_asignatura="Dibujo")]
        vista_catalogo(self.root, Contexto(Usuario(1, "QA", "Coordinador", 1), 1, 2), SISTEMAS)
        entrada = next(controles(self.root, ttk.Entry))
        tabla = next(controles(self.root, ttk.Treeview))
        for texto in ("alge", "ALGEBRA", "álgebra", "A\u0301lgebra lineal"):
            entrada.insert(0, texto)
            self.assertEqual(tabla.get_children(), ("1",))
            self.assertEqual(tabla.set("1", "nombre_asignatura"), "Álgebra Lineal")
            entrada.delete(0, "end")
            self.assertEqual(len(tabla.get_children()), 2)

    @patch("unefa.vistas.catalogos.consultar", return_value=[])
    def test_aviso_periodo_en_catalogos(self, consultar):
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)
        for catalogo in (CARRERAS, PERIODOS, SEMESTRES, SISTEMAS, DOCENTES, ESPACIOS, SECCIONES):
            with self.subTest(tabla=catalogo.tabla):
                panel = ttk.Frame(self.root)
                panel.pack(fill="both", expand=True)
                vista_catalogo(panel, ctx, catalogo)
                self.root.update()
                avisos = [w for w in controles(panel, tk.Label) if w["text"].startswith("Estos datos")]
                self.assertEqual(len(avisos), 1)
                esperado = ("corresponden al período seleccionado" if catalogo is SECCIONES
                            else "no dependen del período")
                self.assertIn(esperado, avisos[0]["text"])
                self.assertTrue(avisos[0].winfo_ismapped())
                panel.destroy()

    @patch("unefa.vistas.catalogos.mostrar_guardado")
    @patch("unefa.vistas.catalogos.escribir")
    @patch("unefa.vistas.catalogos.consultar")
    def test_interruptor_estatus_docente(self, consultar, escribir, aviso):
        fila = dict(id_docente=1, cedula="V1", nombre_completo="Ana Prueba", primer_nombre="Ana",
                    primer_apellido="Prueba", telefono="0000-0000000", email="a@prueba.invalid",
                    id_dedicacion=3, dedicacion="Planta", id_estatus_docente=8, estatus="Inactivo")
        consultar.side_effect = lambda sql, args: {
            DOCENTES.consulta: [fila],
            FUENTES["dedicacion"]: [dict(id=3, nombre="Planta")],
            FUENTES["estatus_docente"]: [dict(id=8, nombre="Inactivo"), dict(id=7, nombre="Activo")],
        }[sql]
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)
        vista_catalogo(self.root, ctx, DOCENTES)
        self.root.update()
        next(controles(self.root, ttk.Treeview)).selection_set("1")
        self.pulsar("Editar")
        estado = next(controles(self.root, tk.Checkbutton))
        self.assertEqual(estado["text"].strip(), "Inactivo")
        estado.invoke()
        self.assertEqual(estado["text"].strip(), "Activo")
        self.pulsar("Guardar")
        self.assertEqual(escribir.call_args.args[1][-3], 7)
        self.pulsar("Nuevo")
        self.assertEqual(next(controles(self.root, tk.Checkbutton))["text"].strip(), "Activo")

    @patch("unefa.vistas.configuracion.configuracion_global")
    @patch("unefa.vistas.configuracion.mostrar_guardado")
    @patch("unefa.vistas.configuracion.ruta")
    def test_interruptor_animaciones(self, ruta, aviso, globales):
        ajustes = {"animaciones": True, "otro_horario": False}
        ctx = Contexto(Usuario(1, "QA", "Superadministrador", None), 1, 2)
        vista_configuracion(self.root, ctx, ajustes)
        animar = next(controles(self.root, tk.Checkbutton))
        self.assertIn("Animar botones", animar["text"])
        animar.invoke()
        self.assertTrue(ajustes["animaciones"])
        self.pulsar("Guardar preferencias")
        self.assertFalse(ajustes["animaciones"])
        ruta.return_value.write_text.assert_called_once()

    @patch("unefa.vistas.catalogos.transaccion")
    @patch("unefa.vistas.catalogos.consultar")
    def test_buscar_despues_de_editar_materia(self, consultar, transaccion):
        fila = dict(id_materia=1, codigo_materia="BD", nombre_asignatura="Bases de Datos",
                    numero_semestre=5, id_semestre=5, horas_teoricas=3, horas_practicas=0,
                    horas_laboratorio=3, horas_semanales=6, uc=4, requisitos="", usa_lab="No",
                    requiere_laboratorio=0)
        consultar.side_effect = lambda sql, args: ([fila] if sql == SISTEMAS.consulta
                                                  else [dict(id_semestre=5, nombre="5.º semestre")])
        panel = ttk.Frame(self.root)
        panel.pack()
        vista_catalogo(panel, Contexto(Usuario(2, "QA", "Coordinador", 1), 1, 2), SISTEMAS)
        entrada = next(controles(panel, ttk.Entry))
        tabla = next(controles(panel, ttk.Treeview))
        self.root.update()
        for animar in (False, True):
            self.root.ajustes_interfaz["animaciones"] = animar
            entrada.focus_set()
            entrada.insert(0, "base")
            tabla.selection_set("1")
            tabla.focus_set()
            self.pulsar("Editar")
            self.root.update()
            next(controles(self.root.grab_current(), tk.Checkbutton)).invoke()
            self.pulsar("Guardar")
            self.root.update()
            self.pulsar("Aceptar")
            self.root.after(400, self.root.quit)
            self.root.mainloop()
            self.assertIsNone(self.root.grab_current())
            self.assertFalse(list(controles(panel, tk.Toplevel)))
            self.assertIs(self.root.focus_get(), entrada)
            self.assertEqual(entrada.get(), "base")
            entrada.event_generate("<ButtonPress-1>", x=10, y=8)
            entrada.event_generate("<ButtonRelease-1>", x=10, y=8)
            entrada.event_generate("<End>")
            entrada.event_generate("<BackSpace>")
            self.root.update()
            self.assertEqual(entrada.get(), "bas")
            entrada.event_generate("<Escape>")
            self.root.update()
            self.assertEqual(entrada.get(), "")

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
