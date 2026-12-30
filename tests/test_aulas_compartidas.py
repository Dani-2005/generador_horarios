import unittest

from unefa.vistas.generar_horario import optimizar


class AulasCompartidasTest(unittest.TestCase):
    def generar(self, jornadas, aulas=(209, 210), fijas=False):
        plan, docentes, disponibles = [], [], []
        franjas = {}
        for seccion, dia, inicio, base in jornadas:
            for desplazamiento in (0, 2):
                pk = len(plan) + 1
                plan.append(dict(id_materia=pk, id_seccion=seccion, codigo_grupo=f"D{seccion}",
                                 nombre_asignatura=f"Curso {pk}", numero_semestre=1,
                                 horas_semanales=2, horas_laboratorio=0, preferido=pk,
                                 id_espacio=base, id_aula_obligatoria=base if fijas else None))
                docentes.append(dict(id_docente=pk, id_materia=pk, horas_maximas=2,
                                     dedicacion="Tiempo completo"))
                for bloque in (inicio + desplazamiento, inicio + desplazamiento + 1):
                    disponibles.append(dict(id_docente=pk, id_dia=dia, id_bloque=bloque))
                    hora = 420 + 45 * (bloque - 1)
                    franjas[dia, bloque] = dict(id_dia=dia, id_bloque=bloque, numero_bloque=bloque,
                                                id_turno=1 if bloque <= 8 else 2,
                                                hora_inicio=hora, hora_fin=hora + 45)
        espacios = [dict(id_espacio=pk, planta=2, tipo_espacio="Aula") for pk in aulas]
        return optimizar(plan, docentes, espacios, list(franjas.values()), disponibles, [])[0]

    def test_reutiliza_aula_con_bases_distintas(self):
        filas = self.generar([(1, 3, 1, 209), (2, 3, 9, 210), (2, 5, 1, 210)])
        self.assertEqual(len(filas), 12)
        self.assertEqual({f["id_espacio"] for f in filas}, {210})

    def test_mismo_salon_obligatorio_en_horas_distintas(self):
        filas = self.generar([(1, 3, 1, 209), (2, 3, 9, 209), (2, 5, 1, 209)], fijas=True)
        self.assertEqual({f["id_espacio"] for f in filas}, {209})

    def test_cruce_necesita_segundo_salon(self):
        jornadas = [(1, 3, 1, 209), (2, 3, 1, 209)]
        filas = self.generar(jornadas)
        self.assertEqual(len({(f["id_bloque"], f["id_espacio"]) for f in filas}), 8)
        with self.assertRaises(ValueError):
            self.generar(jornadas, fijas=True)
