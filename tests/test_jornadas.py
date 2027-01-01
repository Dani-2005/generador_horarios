import unittest

from unefa.distribucion import indicadores, leer_reparto, verificar_jornadas
from unefa.vistas.generar_horario import optimizar


class JornadasTest(unittest.TestCase):
    def generar(self, cargas, disponibilidad, ocupadas=(), tope=None, reparto=None, dias=(1, 2, 6)):
        plan, profesores, disponibles = [], [], []
        for i, horas in enumerate(cargas, 1):
            plan.append(dict(id_seccion=1, id_materia=i, codigo_grupo="01S-2630-D1",
                             numero_semestre=1, nombre_asignatura="Seminario I" if horas == 1 else "Curso",
                             horas_semanales=horas, horas_laboratorio=0, preferido=i,
                             id_espacio=1))
            profesores.append(dict(id_docente=i, id_materia=i, horas_maximas=tope or horas,
                                   dedicacion="Tiempo completo"))
            disponibles.extend(dict(id_docente=i, id_dia=d, id_bloque=b) for d,b in disponibilidad[i-1])
        plan[0]["reparto_bloques"] = reparto
        horarios = [dict(id_dia=d, id_bloque=b, numero_bloque=b, id_turno=1 if b <= 8 else 2,
                         hora_inicio=420+45*(b-1), hora_fin=420+45*b)
                    for d in dias for b in range(1, 15)]
        aulas = [dict(id_espacio=1, tipo_espacio="Aula", planta=1)]
        filas, _ = optimizar(plan, profesores, aulas, horarios, disponibles, ocupadas)
        verificar_jornadas(filas)
        return filas, indicadores(filas, horarios)[0]

    def test_dias_libres_por_seccion(self):
        dias = range(1, 7)
        opciones = [[(d, b), (d, b + 1)] for d in dias for b in (1, 3)]
        with self.assertRaisesRegex(ValueError, "solución compatible"):
            self.generar([2] * 12, opciones, dias=dias)
        filas, _ = self.generar([2] * 10, opciones[:10], dias=dias)
        self.assertEqual(len({f["id_dia"] for f in filas}), 5)
        with self.assertRaisesRegex(ValueError, "día libre"):
            verificar_jornadas(filas + [dict(filas[0], id_dia=6)])
        opciones[8].extend([(1, 5), (1, 6)])
        opciones[9].extend([(1, 7), (1, 8)])
        filas, _ = self.generar([2] * 10, opciones[:10], dias=dias)
        self.assertEqual(len({f["id_dia"] for f in filas}), 4)

    def test_reparto_por_dias(self):
        for reparto in ("2+4", "3+3", "2+2+2"):
            partes = list(map(int, reparto.split("+")))
            dias = (1, 2, 6)[:len(partes)]
            opciones = [[(d, b) for d in dias for b in range(1, 7)]]
            opciones.extend([[(d, 7), (d, 8)] for d in dias])
            filas, _ = self.generar([6] + [2] * len(dias), opciones, reparto=reparto)
            self.assertEqual(sorted(sum(f["id_materia"] == 1 and f["id_dia"] == d for f in filas)
                                    for d in dias), partes)

    def test_reparto_escrito_por_el_usuario(self):
        materia = dict(nombre_asignatura="Curso", horas_semanales=6)
        self.assertEqual(leer_reparto(materia, "4+2"), (4, 2))
        self.assertIsNone(leer_reparto(materia, "6"))
        self.assertEqual(leer_reparto(materia, None), ())
        for texto in ("1+5", "4+3", "2+2", "2+x", "2++4", "0+6"):
            self.assertIsNone(leer_reparto(materia, texto))
        materia.update(nombre_asignatura="Defensa Integral I", horas_semanales=4)
        self.assertIsNone(leer_reparto(materia, "2+2"))

    def test_diagnostica_reparto_que_impide_generar(self):
        opciones = [[(1, 1), (1, 2), (2, 1), (2, 2), (2, 3), (2, 4)],
                    [(1, 5), (1, 6)], [(2, 5), (2, 6)]]
        with self.assertRaisesRegex(ValueError, "Curso · 3[+]3") as error:
            self.generar([6, 2, 2], opciones, reparto="3+3")
        self.assertIn("01S-2630-D1", str(error.exception))
        self.assertIn("automático", str(error.exception))

    def test_reparto_imposible_no_se_ignora(self):
        opciones = [[(1, b) for b in range(1, 7)], [(1, 7), (1, 8)]]
        with self.assertRaisesRegex(ValueError, "reparto"):
            self.generar([6, 2], opciones, reparto="2+4")
        with self.assertRaises(ValueError):
            self.generar([6, 2], opciones)

    def test_maximo_diario_por_materia(self):
        from unefa.distribucion import verificar_continuidad
        opciones = [[(1, b) for b in range(1, 6)], [(1, 6), (1, 7)]]
        with self.assertRaises(ValueError):
            self.generar([5, 2], opciones)
        filas = [dict(id_seccion=1, id_materia=1, id_dia=1, hora_inicio=i, hora_fin=i+1)
                 for i in range(5)]
        verificar_continuidad(filas[:4])
        with self.assertRaisesRegex(ValueError, "4 bloques"):
            verificar_continuidad(filas)

    def test_docente_en_dos_carreras_comparte_carga_y_no_se_solapa(self):
        externa = [dict(id_docente=1, id_espacio=2, id_dia=1, id_bloque=b,
                        hora_inicio=420+45*(b-1), hora_fin=420+45*b) for b in (1, 2)]
        opciones = [[(d, b) for d in (1, 2) for b in bloques] for bloques in ((1, 2), (3, 4))]
        filas, _ = self.generar([2, 2], opciones, externa, tope=4)
        self.assertEqual({f["id_dia"] for f in filas}, {2})
        with self.assertRaises(ValueError):
            self.generar([2, 2], opciones, externa, tope=3)

    def test_prefiere_manana_con_hueco_corto_a_tarde_continua(self):
        opciones = [[(1,1),(1,2),(2,9),(2,10)], [(1,4),(1,5),(2,11),(2,12)]]
        filas, _ = self.generar([2,2], opciones)
        self.assertEqual({f["id_dia"] for f in filas}, {1})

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

    def test_prioriza_almuerzo_en_jornada_mixta(self):
        filas, huecos = self.generar([2, 2], [[(1, 6), (1, 7), (1, 8)], [(1, 9), (1, 10)]])
        self.assertEqual(sorted(f["id_bloque"] for f in filas), [6, 7, 9, 10])
        self.assertEqual(huecos, 0)

    def test_mediodia_lectivo_sin_jornada_completa(self):
        for bloques in ((5, 6, 7, 8), (8, 9, 10, 11)):
            filas, huecos = self.generar([2, 2], [[(1, b) for b in grupo]
                                                  for grupo in (bloques[:2], bloques[2:])])
            self.assertEqual(sorted(f["id_bloque"] for f in filas), list(bloques))
            self.assertEqual(huecos, 0)

    def test_almuerzo_a_las_1300_si_hay_clase_a_las_1215(self):
        filas, huecos = self.generar([2, 3], [[(1, 7), (1, 8)], [(1, 10), (1, 11), (1, 12)]])
        self.assertEqual(huecos, 0)
        self.assertNotIn(9, [f["id_bloque"] for f in filas])

    def test_pausa_a_las_1130_no_sustituye_el_almuerzo(self):
        with self.assertRaisesRegex(ValueError, "almorzar"):
            self.generar([2, 3], [[(1, 5), (1, 6)], [(1, 8), (1, 9), (1, 10)]])

    def test_jueves_de_10_a_1730_sin_almuerzo_es_invalido(self):
        bloques = [range(5, 7), range(7, 10), range(10, 13), range(13, 15)]
        with self.assertRaisesRegex(ValueError, "almorzar"):
            self.generar([2, 3, 3, 2], [[(1, b) for b in grupo] for grupo in bloques])
        filas = [dict(id_dia=4, id_seccion=1, id_materia=i, hora_inicio=420+45*(b-1), hora_fin=420+45*b)
                 for i, grupo in enumerate(bloques) for b in grupo]
        with self.assertRaisesRegex(ValueError, "almuerzo"):
            verificar_jornadas(filas)

    def test_almuerzo_descuenta_solo_un_bloque_y_conserva_limite(self):
        _, huecos = self.generar([2, 2], [[(1, 5), (1, 6)], [(1, 9), (1, 10)]])
        self.assertEqual(huecos, 1)
        with self.assertRaises(ValueError):
            self.generar([2, 2], [[(1, 4), (1, 5)], [(1, 9), (1, 10)]])

    def test_huecos_cortos_y_limite(self):
        for inicio in (3,4,5):
            _, libres = self.generar([2,2], [[(1,1),(1,2)], [(1,inicio),(1,inicio+1)]])
            self.assertEqual(libres, inicio-3)
        for inicio in (6,7):
            with self.assertRaises(ValueError):
                self.generar([2,2], [[(1,1),(1,2)], [(1,inicio),(1,inicio+1)]])
        _, libres = self.generar([2,2], [[(1,1),(1,2)], [(1,b) for b in (3,4,5,6)]])
        self.assertEqual(libres, 0)
