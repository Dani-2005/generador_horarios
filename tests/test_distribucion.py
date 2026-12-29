import unittest

from unefa.distribucion import clave_bloque, indicadores, verificar_continuidad
from unefa.vistas.generar_horario import SinAlternativa, optimizar


class DistribucionTest(unittest.TestCase):
    def setUp(self):
        self.plan = [dict(id_seccion=1, id_materia=1, codigo_grupo="01S-2630-D1", numero_semestre=1,
                          nombre_asignatura="Matemática", horas_semanales=3, horas_laboratorio=0,
                          preferido=None, id_espacio=1, compartida=False)]
        self.docentes = [dict(id_docente=1, id_materia=1, horas_maximas=8, dedicacion="Tiempo completo")]
        self.aulas = [dict(id_espacio=i, tipo_espacio="Aula", planta=i) for i in (1, 2)]
        self.franjas = [dict(id_dia=1, id_bloque=i+1, id_turno=1 if i < 4 else 2,
                            numero_bloque=i+1, hora_inicio=t, hora_fin=t+45)
                        for i, t in enumerate([420, 465, 510, 555, 780, 825, 870])]
        self.disponibles = list(range(1, 8))

    def generar(self, anteriores=()):
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in self.disponibles]
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, [],
                             anteriores=anteriores)
        verificar_continuidad(filas)
        return filas

    def test_tres_bloques_seguidos_por_la_manana(self):
        self.disponibles.remove(4)
        self.assertEqual([f["id_bloque"] for f in self.generar()], [1, 2, 3])

    def test_tarde_si_es_la_unica_posibilidad(self):
        self.disponibles = [1, 3, 5, 6, 7]
        self.assertEqual([f["id_bloque"] for f in self.generar()], [5, 6, 7])

    def test_misma_materia_no_admite_saltos_ni_receso(self):
        for bloques in ([1, 2, 4], [3, 4, 5]):
            self.disponibles = bloques
            with self.assertRaises(ValueError):
                self.generar()
            filas = [dict(self.franjas[i-1], id_seccion=1, id_materia=1) for i in bloques]
            with self.assertRaisesRegex(ValueError, "consecutivos"):
                verificar_continuidad(filas)

    def test_huecos_se_evitan_pero_se_admiten(self):
        self.plan[0]["horas_semanales"] = 1
        self.plan.append(dict(self.plan[0], id_materia=2))
        self.docentes.append(dict(self.docentes[0], id_materia=2))
        for disponibles, esperado in (([1, 2, 4], 0), ([1, 4], 2), ([4, 5], 0)):
            self.disponibles = disponibles
            self.assertEqual(indicadores(self.generar(), self.franjas)[0], esperado)

    def test_salon_fijo_y_accesibilidad(self):
        self.plan[0]["id_aula_obligatoria"] = 2
        self.assertEqual({f["id_espacio"] for f in self.generar()}, {2})
        self.docentes[0]["requiere_planta_baja"] = True
        with self.assertRaisesRegex(ValueError, "planta baja"):
            self.generar()

    def test_alternativas_distintas_y_agotamiento(self):
        anteriores = []
        for _ in range(3):
            anteriores.append(self.generar(anteriores))
        self.assertEqual(len({frozenset(map(clave_bloque, filas)) for filas in anteriores}), 3)
        with self.assertRaises(SinAlternativa):
            self.generar(anteriores)
