import unittest

from unefa.vistas.generar_horario import optimizar


class MovilidadTest(unittest.TestCase):
    def setUp(self):
        self.plan = [dict(id_seccion=1, id_materia=i, codigo_grupo="08S-2630-D3", numero_semestre=8,
                          nombre_asignatura=nombre, horas_semanales=1, horas_laboratorio=0,
                          preferido=i, id_espacio=2)
                     for i, nombre in enumerate(("Gerencia de proyectos", "Redes"), 1)]
        self.docentes = [dict(id_docente=i, id_materia=i, horas_maximas=1, dedicacion="Tiempo completo",
                              requiere_planta_baja=(i == 1)) for i in (1, 2)]
        self.aulas = [dict(id_espacio=i, tipo_espacio="Aula", planta=i) for i in (1, 2)]
        self.bloques = [dict(id_dia=1, id_bloque=i, id_turno=1, numero_bloque=i,
                             hora_inicio=45*i, hora_fin=45*i+45) for i in (1, 2)]
        self.disponibles = [dict(id_docente=i, id_dia=1, id_bloque=i) for i in (1, 2)]

    def generar(self, ocupadas=()):
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.bloques, self.disponibles, ocupadas)
        return {f["id_materia"]: f["id_espacio"] for f in filas}

    def test_redes_se_queda_en_el_salon_de_gerencia(self):
        self.assertEqual(self.generar(), {1: 1, 2: 1})

    def test_octavo_recupera_el_aula_base_compartida_con_sexto(self):
        plan, docentes, disponibles, referencia = [], [], [], {}
        bloques = [dict(self.bloques[0], id_bloque=i, numero_bloque=i,
                        hora_inicio=45*i, hora_fin=45*(i+1)) for i in range(1, 9)]
        for semestre, materia, primero, horas in ((6, 1, 1, 4), (6, 2, 5, 4),
                                                 (8, 3, 2, 4), (8, 4, 6, 2)):
            plan.append(dict(self.plan[0], id_seccion=semestre, numero_semestre=semestre,
                             id_materia=materia, preferido=materia, horas_semanales=horas))
            docentes.append(dict(self.docentes[1], id_docente=materia, id_materia=materia,
                                 horas_maximas=horas))
            for i in range(primero, primero+horas):
                disponibles.append(dict(id_docente=materia, id_dia=1, id_bloque=i))
                referencia[semestre, materia, 1, i] = 2 if semestre == 6 else 1
        filas, _ = optimizar(plan, docentes, self.aulas, bloques, disponibles, [], referencia=referencia)
        self.assertEqual(len(filas), 14)
        for fila in filas:
            self.assertEqual(fila["id_espacio"], 2 if fila["id_seccion"] == 8 else 1)

    def test_aula_base_cede_para_toda_la_sesion_contigua_pero_no_tras_una_pausa(self):
        for materia in self.plan:
            materia["horas_semanales"] = 2
        for docente in self.docentes:
            docente["horas_maximas"] = 2
        bloques = [dict(id_dia=1, id_bloque=i, id_turno=1, numero_bloque=i,
                        hora_inicio=45*i, hora_fin=45*i+45) for i in range(1, 6)]
        for inicio, aula in ((3, 1), (4, 2)):
            disponibles = [dict(id_docente=d, id_dia=1, id_bloque=i)
                           for d, primero in ((1, 1), (2, inicio)) for i in (primero, primero+1)]
            filas, _ = optimizar(self.plan, self.docentes, self.aulas, bloques, disponibles, [])
            self.assertEqual([f["id_espacio"] for f in filas if f["id_materia"] == 2], [aula, aula])

    def test_cambio_forzado_prefiere_misma_planta(self):
        self.aulas.append(dict(id_espacio=3, tipo_espacio="Aula", planta=1))
        ocupadas = [dict(self.bloques[b-1], id_espacio=i, id_docente=9)
                  for i, b in [(3, 1), (1, 2)]]
        self.assertEqual(self.generar(ocupadas), {1: 1, 2: 3})

    def test_rechaza_dias_con_una_sola_materia(self):
        self.bloques[1]["id_dia"] = self.disponibles[1]["id_dia"] = 2
        with self.assertRaisesRegex(ValueError, "dos materias"):
            self.generar()

    def test_no_se_acepta_planta_desconocida(self):
        self.aulas[0]["planta"] = None
        with self.assertRaisesRegex(ValueError, "planta baja"):
            self.generar()

    def test_horas_de_laboratorio_en_aula_accesible(self):
        self.plan[0]["horas_laboratorio"] = 1
        self.assertEqual(self.generar(), {1: 1, 2: 1})
