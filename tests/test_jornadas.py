import unittest

from unefa.distribucion import indicadores, verificar_jornadas
from unefa.vistas.generar_horario import optimizar


class JornadasTest(unittest.TestCase):
    def generar(self, cargas, disponibilidad, ocupadas=(), tope=None):
        plan, profesores, disponibles = [], [], []
        for i, horas in enumerate(cargas, 1):
            plan.append(dict(id_seccion=1, id_materia=i, codigo_grupo="01S-2630-D1",
                             numero_semestre=1, nombre_asignatura="Seminario I" if horas == 1 else "Curso",
                             horas_semanales=horas, horas_laboratorio=0, preferido=i,
                             id_espacio=1))
            profesores.append(dict(id_docente=i, id_materia=i, horas_maximas=tope or horas,
                                   dedicacion="Tiempo completo"))
            disponibles.extend(dict(id_docente=i, id_dia=d, id_bloque=b) for d,b in disponibilidad[i-1])
        horarios = [dict(id_dia=d, id_bloque=b, numero_bloque=b, id_turno=1 if b <= 8 else 2,
                         hora_inicio=420+45*(b-1), hora_fin=420+45*b)
                    for d in (1, 2, 6) for b in range(1, 15)]
        aulas = [dict(id_espacio=1, tipo_espacio="Aula", planta=1)]
        filas, _ = optimizar(plan, profesores, aulas, horarios, disponibles, ocupadas)
        verificar_jornadas(filas)
        return filas, indicadores(filas, horarios)[0]

    def test_docente_en_dos_carreras_comparte_carga_y_no_se_solapa(self):
        externa = [dict(id_docente=1, id_espacio=2, id_dia=1, id_bloque=b,
                        hora_inicio=420+45*(b-1), hora_fin=420+45*b) for b in (1, 2)]
        opciones = [[(d, b) for d in (1, 2) for b in bloques] for bloques in ((1, 2), (3, 4))]
        filas, _ = self.generar([2, 2], opciones, externa, tope=4)
        self.assertEqual({f["id_dia"] for f in filas}, {2})
        with self.assertRaises(ValueError):
            self.generar([2, 2], opciones, externa, tope=3)

    def test_sabado_tarde_solo_si_hace_falta(self):
        tarde = [[(6,9),(6,10)], [(6,11),(6,12)]]
        alternativas = [tarde[0]+[(1,9),(1,10)], tarde[1]+[(1,11),(1,12)]]
        for opciones, dia in [(alternativas, 1), (tarde, 6)]:
            filas, _ = self.generar([2,2], opciones)
            self.assertEqual({f["id_dia"] for f in filas}, {dia})

    def test_minimo_dos_materias_por_dia(self):
        with self.assertRaisesRegex(ValueError, "dos materias"):
            self.generar([2,2], [[(1,1),(1,2)], [(2,1),(2,2)]])

    def test_rechaza_bloque_suelto_aunque_haya_otra_materia(self):
        with self.assertRaises(ValueError):
            self.generar([3,2,2], [[(1,1),(1,2),(2,2)], [(1,3),(1,4)], [(2,3),(2,4)]])

    def test_seminario_junto_a_otra_clase(self):
        filas, _ = self.generar([1,2], [[(1,1),(1,3)], [(1,4),(1,5)]])
        self.assertEqual(sorted(f["id_bloque"] for f in filas), [3,4,5])
        with self.assertRaises(ValueError):
            self.generar([1,2], [[(1,1)], [(1,4),(1,5)]])

    def test_huecos_cortos_y_limite(self):
        for inicio in (3,4,5):
            _, libres = self.generar([2,2], [[(1,1),(1,2)], [(1,inicio),(1,inicio+1)]])
            self.assertEqual(libres, inicio-3)
        for inicio in (6,7):
            with self.assertRaises(ValueError):
                self.generar([2,2], [[(1,1),(1,2)], [(1,inicio),(1,inicio+1)]])
        _, libres = self.generar([2,2], [[(1,1),(1,2)], [(1,b) for b in (3,4,5,6)]])
        self.assertEqual(libres, 0)
