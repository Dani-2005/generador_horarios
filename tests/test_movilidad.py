import unittest

from unefa.vistas.generar_horario import optimizar


class MovilidadTest(unittest.TestCase):
    def setUp(self):
        self.plan = [dict(id_seccion=1, id_materia=i, codigo_grupo="08S-2630-D3", numero_semestre=8,
                          nombre_asignatura=nombre, horas_semanales=1, horas_laboratorio=0,
                          preferido=i, id_espacio=2, compartida=False)
                     for i, nombre in enumerate(("Gerencia de proyectos", "Redes"), 1)]
        self.docentes = [dict(id_docente=i, id_materia=i, horas_maximas=1, dedicacion="Tiempo completo",
                              requiere_planta_baja=(i == 1)) for i in (1, 2)]
        self.aulas = [dict(id_espacio=i, tipo_espacio="Aula", planta=i) for i in (1, 2)]
        self.bloques = [dict(id_dia=1, id_bloque=i, id_turno=1, numero_bloque=i,
                             hora_inicio=45*i, hora_fin=45*i+45) for i in (1, 2)]
        self.disponibles = [dict(id_docente=i, id_dia=1, id_bloque=i) for i in (1, 2)]

    def generar(self, reglas=()):
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.bloques, self.disponibles, [], reglas)
        return {f["id_materia"]: f["id_espacio"] for f in filas}

    def test_redes_se_queda_en_el_salon_de_gerencia(self):
        self.assertEqual(self.generar(), {1: 1, 2: 1})

    def test_cambio_forzado_prefiere_misma_planta(self):
        self.aulas.append(dict(id_espacio=3, tipo_espacio="Aula", planta=1))
        reglas = [dict(id_espacio=i, id_docente=None, dia=1, bloque=b, tipo_restriccion="Dura")
                  for i, b in [(3, 1), (1, 2)]]
        self.assertEqual(self.generar(reglas), {1: 1, 2: 3})

    def test_otro_dia_permite_volver_al_aula_base(self):
        self.bloques[1]["id_dia"] = self.disponibles[1]["id_dia"] = 2
        self.assertEqual(self.generar(), {1: 1, 2: 2})

    def test_no_se_acepta_planta_desconocida(self):
        self.aulas[0]["planta"] = None
        with self.assertRaisesRegex(ValueError, "planta baja"):
            self.generar()

    def test_laboratorio_no_accesible(self):
        self.aulas[1]["tipo_espacio"] = "Laboratorio"
        self.plan[0]["horas_laboratorio"] = 1
        with self.assertRaisesRegex(ValueError, "laboratorio en planta baja"):
            self.generar()
