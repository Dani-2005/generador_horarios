import unittest
from datetime import timedelta

from unefa.vistas.coordinacion import coincidencias
from unefa.vistas.generar_horario import optimizar, vista_previa


class CoordinacionTest(unittest.TestCase):
    def generar(self, flexible, marcadas=(1, 3)):
        plan, docentes, disponibles = [], [], []
        aulas = [dict(id_espacio=i, nombre_ubicacion=f"1-0{i}", planta=1, tipo_espacio="Aula")
                 for i in (1, 2)]
        franjas = [dict(id_dia=1, id_bloque=i, id_turno=1, numero_bloque=i,
                        hora_inicio=timedelta(minutes=420+45*(i-1)), hora_fin=timedelta(minutes=420+45*i))
                   for i in range(1, 5)]
        for pk, nombre in enumerate(("Redes", "Inglés", "Física", "Dibujo"), 1):
            grupo = 1 if pk <= 2 else 2
            plan.append(dict(id_materia=pk, id_seccion=grupo, codigo_grupo=f"D{grupo}",
                             nombre_asignatura=nombre, horas_semanales=2, horas_laboratorio=pk % 2,
                             requiere_laboratorio=pk in marcadas, preferido=pk,
                             id_espacio=grupo, id_aula_obligatoria=grupo))
            docentes.append(dict(id_docente=pk, docente=f"Docente {pk}", id_materia=pk,
                                 horas_maximas=2, dedicacion="Tiempo completo"))
            bloques = (1, 2) if pk % 2 else (3, 4)
            if flexible and grupo == 2:
                bloques = range(1, 5)
            disponibles.extend(dict(id_docente=pk, id_dia=1, id_bloque=b) for b in bloques)
        datos = plan, docentes, aulas, franjas, disponibles, []
        filas, _ = optimizar(*datos)
        self.assertEqual(len(filas), 8)
        self.assertTrue(all(f["id_espacio"] == f["id_seccion"] for f in filas))
        grupos = vista_previa(filas, datos)
        return coincidencias(f for grupo in grupos.values() for f in grupo)

    def test_separa_materias_con_laboratorio_si_es_posible(self):
        self.assertEqual(self.generar(True), [])

    def test_las_horas_del_pensum_no_activan_el_aviso(self):
        self.assertEqual(self.generar(False, marcadas=(1,)), [])
        self.assertEqual(self.generar(False, marcadas=()), [])

    def test_el_interruptor_funciona_independientemente_de_las_horas(self):
        self.assertEqual(self.generar(False, marcadas=(2, 4)), [
            (1, timedelta(hours=8, minutes=30), timedelta(hours=10),
             [("D1", "Inglés", "Docente 2"), ("D2", "Dibujo", "Docente 4")])
        ])

    def test_cruce_inevitable_se_agrupa_y_no_bloquea(self):
        self.assertEqual(self.generar(False), [
            (1, timedelta(hours=7), timedelta(hours=8, minutes=30),
             [("D1", "Redes", "Docente 1"), ("D2", "Física", "Docente 3")])
        ])
