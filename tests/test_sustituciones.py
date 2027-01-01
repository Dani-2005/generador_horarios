from dataclasses import replace
from datetime import date
from unittest import TestCase
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.sustituciones import Escenario, Solicitud, cargar, comprobar_origen, configurar, registrar, resolver
from unefa.vigencias import carga_externa, cortes


INICIO = date(2026, 3, 1)
FIN = date(2026, 6, 30)


class SustitucionesTest(TestCase):
    def setUp(self):
        self.ctx = Contexto(Usuario(1, "QA", "Coordinador", 1), 1, 10)
        franjas = {(1, i): dict(id_dia=1, id_bloque=i, hora_inicio=45*i, hora_fin=45*(i+1))
                   for i in (1, 2, 3)}
        clases = [
            dict(id_celda=i, id_seccion=1, id_materia=i, id_docente=i, id_espacio=1,
                 id_aula_obligatoria=None, horas_laboratorio=0, tipo_espacio="Aula",
                 id_horario_maestro=9, id_variacion=None, **franjas[1, i]) for i in (1, 2)
        ]
        docentes = {i: dict(materias={i if i != 3 else 1}, nombre=str(i), carga=3,
                            requiere_planta_baja=False) for i in (1, 2, 3)}
        salones = {1: dict(planta=2, tipo_espacio="Aula"), 2: dict(planta=1, tipo_espacio="Aula")}
        s = Solicitud(9, INICIO, None, 1, 3, frozenset({1}), "Retiro")
        self.e = Escenario(s, {f["id_celda"]: f for f in clases}, [clases], {1, 2}, docentes,
                           {(i, *k) for i in docentes for k in franjas}, salones, franjas)

    def test_teoria_sabado_requiere_disponibilidad(self):
        clase = dict(self.e.propios[1], nombre_asignatura="Defensa Integral I")
        self.assertTrue(self.e.permitido(3, clase, 1, 1, 1))
        self.assertFalse(self.e.permitido(3, clase, 6, 1, 1))
        self.e.disponibles.add((3, 6, 1))
        self.assertTrue(self.e.permitido(3, clase, 6, 1, 1))

    def test_directa_respeta_la_publicacion(self):
        self.assertEqual(self.e.candidatos(), [(3, "3", 3, 1)])
        self.assertEqual(self.e.proponer(), {1: (3, 1, 1, 1)})
        self.assertEqual(self.e.propios[1]["id_docente"], 1)

    @patch("unefa.sustituciones.transaccion")
    def test_coordinador_no_puede_cambiar_interruptor(self, transaccion):
        with self.assertRaisesRegex(ValueError, "superadministrador"):
            configurar(self.ctx.usuario, False)
        transaccion.assert_not_called()

    @patch("unefa.sustituciones.transaccion")
    def test_revalida_administrador_activo(self, transaccion):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchone.return_value = None
        with self.assertRaisesRegex(ValueError, "cuenta activa"):
            configurar(Usuario(1, "QA", "Superadministrador", None), False)
        self.assertEqual(cursor.execute.call_count, 1)

    @patch("unefa.sustituciones._bloquear_periodo")
    @patch("unefa.sustituciones.transaccion")
    def test_apagado_bloquea_solicitudes_ya_abiertas(self, transaccion, _):
        cursor = transaccion.return_value.__enter__.return_value
        cursor.fetchall.return_value = [{"sustituciones_habilitadas": 0}]
        with self.assertRaisesRegex(ValueError, "desactivó"):
            registrar(self.ctx, self.e, self.e.proponer())
        for estado in ("En evaluación", "Aprobada", "Rechazada"):
            with self.assertRaisesRegex(ValueError, "desactivó"):
                resolver(self.ctx, 1, estado)
        self.assertTrue(all("FOR SHARE" in llamada.args[0] for llamada in cursor.execute.call_args_list))

    def test_vacante_reserva_el_bloque_y_el_salon(self):
        self.e.solicitud = replace(self.e.solicitud, entra=None, nivel=3)
        self.assertEqual(self.e.proponer(), {1: (None, 1, 1, 1)})
        with self.assertRaises(ValueError):
            self.e.validar({1: (None, 1, 1, 2)})

    def test_sustitucion_conserva_almuerzo_entre_clases_fijas(self):
        for bloque, hora in enumerate((690, 735, 780, 825, 870), 1):
            self.e.franjas[1, bloque] = dict(id_dia=1, id_bloque=bloque, hora_inicio=hora, hora_fin=hora+45)
        for bloque in (3, 4):
            self.e.tramos[0].append(dict(self.e.propios[2], id_celda=bloque, id_bloque=bloque))
        self.e.solicitud = replace(self.e.solicitud, nivel=2)
        self.e.disponibles.add((3, 1, 5))
        with self.assertRaisesRegex(ValueError, "almuerzo"):
            self.e.validar({1: (3, 1, 1, 1)})
        self.assertEqual(self.e.proponer()[1][2], 5)

    def test_accesibilidad_y_aula_obligatoria(self):
        self.e.docentes[3]["requiere_planta_baja"] = True
        with self.assertRaises(ValueError):
            self.e.proponer()
        self.e.solicitud = replace(self.e.solicitud, nivel=2)
        self.assertEqual(self.e.proponer(), {1: (3, 1, 1, 2)})
        self.e.propios[1]["id_aula_obligatoria"] = 1
        with self.assertRaises(ValueError):
            self.e.proponer()

    def test_ajuste_de_otra_materia_requiere_nivel_tres(self):
        self.e.disponibles -= {(3, 1, 1), (3, 1, 3)}
        self.e.solicitud = replace(self.e.solicitud, nivel=2)
        with self.assertRaises(ValueError):
            self.e.proponer()
        self.e.solicitud = replace(self.e.solicitud, nivel=3)
        cambios = self.e.proponer()
        self.assertEqual(cambios[1], (3, 1, 2, 1))
        self.assertEqual(cambios[2][0], 2)
        self.assertNotEqual(cambios[2][2], 2)

    def test_choque_en_otra_carrera_durante_parte_del_intervalo(self):
        externa = dict(self.e.propios[1], id_celda=99, id_seccion=2, id_docente=3, id_espacio=2)
        self.e.tramos.append([*self.e.tramos[0], externa])
        self.assertEqual(self.e.candidatos(), [(3, "3", 2, 0)])
        with self.assertRaisesRegex(ValueError, "Conflicto de docente"):
            self.e.proponer()
        self.e.docentes[3]["carga"] = 1
        self.assertEqual(self.e.candidatos(), [])

    def test_disponibilidad_y_laboratorio(self):
        self.e.propios[1]["horas_laboratorio"] = 1
        self.e.solicitud = replace(self.e.solicitud, nivel=2)
        self.e.disponibles.remove((3, 1, 1))
        self.assertEqual(self.e.proponer(), {1: (3, 1, 3, 1)})

    def test_continuidad_con_otra_clase_fija(self):
        self.e.propios[2]["id_materia"] = 1
        self.e.solicitud = replace(self.e.solicitud, nivel=2)
        self.e.disponibles.remove((3, 1, 1))
        self.assertEqual(self.e.proponer(), {1: (3, 1, 3, 1)})

    def test_rechaza_propuesta_desactualizada(self):
        with self.assertRaises(ValueError):
            comprobar_origen(self.e, {1: (1, 1, 1, 2)})

    @patch("unefa.vigencias.consultar")
    def test_intervalo_incluye_el_ultimo_dia(self, consultar):
        consultar.return_value = [dict(fecha_efectiva=date(2026, 3, 7), fecha_fin=date(2026, 3, 9)),
                                  dict(fecha_efectiva=date(2026, 3, 8), fecha_fin=None)]
        self.assertEqual(cortes(self.ctx, INICIO, FIN, None), [date(2026, 3, d) for d in (1, 7, 8, 10)])

    def test_carga_maxima_sin_duplicar_ni_contar_vacantes(self):
        filas = [dict(id_docente=3, carga_externa=1)] * 2 + [dict(id_docente=None, carga_externa=0)]
        self.assertEqual(dict(carga_externa(filas)), {3: 1})

    @patch("unefa.sustituciones.publicada", return_value=9)
    @patch("unefa.sustituciones.limites", return_value=(INICIO, FIN))
    def test_rechaza_fechas_y_versiones_fuera_de_alcance(self, *_):
        for s in (replace(self.e.solicitud, desde=date(2025, 1, 1)), replace(self.e.solicitud, version=8),
                  replace(self.e.solicitud, hasta=date(2026, 7, 1))):
            with self.assertRaises(ValueError):
                cargar(self.ctx, s)
