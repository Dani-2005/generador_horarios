import unittest
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.horarios import avanzar_estado, eliminar_version
from unefa.secciones import crear_secciones
from unefa.vistas.docentes import DOCENTES, guardar_habilitacion
from unefa.vistas.planificacion import copiar_planificacion


class PermisosTest(unittest.TestCase):
    admin = Usuario(1, "admin", "Superadministrador", None)
    coordinador = Usuario(2, "coord", "Coordinador", 1)

    @patch("unefa.horarios.transaccion")
    def test_eliminar_protege_version_ajena_modificada_o_con_sustituciones(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        for fila in (None, {"estado": "Publicado"}, {"estado": "Borrador"}):
            cursor.reset_mock()
            cursor.fetchone.side_effect = [{"obtenido": 1}, fila, {"existe": 1}]
            with self.assertRaises(ValueError):
                eliminar_version(Contexto(self.coordinador, 1, 2), 9, "Borrador")
            self.assertEqual(cursor.execute.call_args_list[1].args[1], (9, 1, 2))
            self.assertFalse(any("DELETE" in c.args[0] for c in cursor.execute.call_args_list))

    def test_catalogo_docentes_sin_control_de_aprobacion(self):
        campos = {campo.clave for campo in DOCENTES.campos}
        self.assertNotIn("aprobado_desarrollo_docente", campos)
        self.assertIn("requiere_planta_baja", campos)
        self.assertIn("id_estatus_docente", campos)
        self.assertEqual([c[0] for c in DOCENTES.columnas],
                         ["cedula", "nombre_completo", "dedicacion", "estatus"])

    def test_carrera_asignada(self):
        Contexto(self.coordinador, 1, 7).validar_planificacion()
        with self.assertRaises(ValueError):
            Contexto(self.coordinador, 2, 7)
        for carrera in (1, 2):
            Contexto(self.admin, carrera, 7).validar_planificacion()

    @patch("unefa.vistas.docentes.transaccion")
    def test_coordinador_no_habilita_en_otra_carrera(self, transaccion):
        for habilitar in (True, False):
            with self.assertRaisesRegex(ValueError, "tu carrera"):
                guardar_habilitacion(Contexto(self.coordinador, 1, 7), 12, 8, 2, 45, habilitar)
        transaccion.assert_not_called()

    @patch("unefa.vistas.docentes.transaccion")
    def test_revalida_carrera_y_semestre_antes_de_habilitar(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.return_value = None
        with self.assertRaisesRegex(ValueError, "semestre"):
            guardar_habilitacion(Contexto(self.admin, 1, None), 12, 8, 2, 45, True)
        self.assertEqual(cursor.execute.call_count, 1)
        self.assertEqual(cursor.execute.call_args.args[1], (12, 2, 8, 45))

    @patch("unefa.vistas.docentes.transaccion")
    def test_admin_habilita_directamente_por_materia(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"existe": 1}
        guardar_habilitacion(Contexto(self.admin, 1, None), 12, 8, 2, 45, True)
        transaccion.assert_called_once()
        _, materia = cursor.execute.call_args_list
        self.assertIn("INSERT INTO docentes_materias", materia.args[0])
        self.assertEqual(materia.args[1], (12, 45))

    @patch("unefa.vistas.docentes.transaccion")
    def test_coordinador_habilita_docente_global_en_su_carrera(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.return_value = {"existe": 1}
        guardar_habilitacion(Contexto(self.coordinador, 1, None), 12, 8, 1, 45, True)
        consulta, alta = cursor.execute.call_args_list
        self.assertNotIn("docentes_carreras", consulta.args[0])
        self.assertEqual(consulta.args[1], (12, 1, 8, 45))
        self.assertIn("INSERT INTO docentes_materias", alta.args[0])
        self.assertEqual(alta.args[1], (12, 45))

    @patch("unefa.vistas.docentes.transaccion")
    def test_no_quita_habilitacion_en_uso(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [{"existe": 1}, {"en_uso": 1}]
        with self.assertRaisesRegex(ValueError, "en uso"):
            guardar_habilitacion(Contexto(self.coordinador, 1, None), 12, 6, 1, 45, False)
        self.assertEqual(cursor.execute.call_count, 2)

    def test_admin_necesita_seleccion_para_escribir(self):
        for ctx in (Contexto(self.admin, None, 7), Contexto(self.admin, 1, None)):
            with self.assertRaisesRegex(ValueError, "Selecciona"):
                crear_secciones(ctx, 3, [("03S-2630-D1", "D1")])
            with self.assertRaisesRegex(ValueError, "Selecciona"):
                copiar_planificacion(ctx, 2)
            with self.assertRaisesRegex(ValueError, "Selecciona"):
                avanzar_estado(ctx, 4)

    @patch("unefa.secciones.transaccion")
    def test_admin_crea_en_la_carrera_y_periodo_seleccionados(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.return_value = dict(numero_semestre=3, codigo_carrera="SIS",
                                           id_turno=1, id_estatus_seccion=1)
        cursor.fetchall.return_value = []
        cursor.lastrowid = 25
        crear_secciones(Contexto(self.admin, 2, 7), 13, [("03S-2630-D1", "D1")])
        consultas = cursor.execute.call_args_list
        self.assertEqual(consultas[0].args[1], (13, 2))
        self.assertEqual(consultas[-2].args[1], ("03S-2630-D1", "D1", 13, 7, 1, 1))
        self.assertIn("INSERT INTO materia_seccion", consultas[-1].args[0])
        self.assertEqual(consultas[-1].args[1], (13, 25, 25))
