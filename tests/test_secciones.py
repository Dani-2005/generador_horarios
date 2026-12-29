import unittest

from unefa.secciones import codigos_secciones
from unefa.vistas.generar_horario import optimizar


class SeccionesTest(unittest.TestCase):
    def test_numeracion_por_semestre(self):
        self.assertEqual(codigos_secciones("SIS", 8, [], 3), [
            ("08S-2630-D1", "D1"), ("08S-2630-D2", "D2"), ("08S-2630-D3", "D3"),
        ])
        self.assertEqual(codigos_secciones("SIS", 1, [], 1), [("01S-2630-D1", "D1")])

    def test_respeta_las_secciones_existentes(self):
        self.assertEqual(codigos_secciones("SIS", 7, ["d1", "D3"], 2),
                         [("07S-2630-D2", "D2"), ("07S-2630-D4", "D4")])

    def test_limites_del_identificador(self):
        for cantidad in (0, -1, 10000):
            with self.assertRaises(ValueError):
                codigos_secciones("SIS", 1, [], cantidad)

    def test_una_seccion_con_clases_de_manana_y_tarde(self):
        plan = [dict(id_seccion=1, id_materia=1, codigo_grupo="07S-2630-D1", numero_semestre=7,
                     nombre_asignatura="Prueba", horas_semanales=1, horas_laboratorio=0,
                     preferido=None, id_espacio=None, compartida=False)]
        plan.append(dict(plan[0], id_materia=2))
        docentes = [dict(id_docente=1, id_materia=1, horas_maximas=2, dedicacion="Tiempo completo")]
        docentes.append(dict(docentes[0], id_materia=2))
        aulas = [dict(id_espacio=1, tipo_espacio="Aula")]
        franjas = [dict(id_dia=1, id_bloque=pk, id_turno=turno, numero_bloque=1,
                        hora_inicio=hora, hora_fin=hora+45)
                   for pk, turno, hora in [(1, 1, 420), (8, 2, 780)]]
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=pk) for pk in (1, 8)]
        filas, _ = optimizar(plan, docentes, aulas, franjas, disponibles, [])
        self.assertEqual({(f["id_seccion"], f["id_bloque"]) for f in filas}, {(1, 1), (1, 8)})
        with self.assertRaisesRegex(ValueError, "No hay una solución"):
            optimizar(plan, docentes, aulas, franjas, disponibles[:1], [])
