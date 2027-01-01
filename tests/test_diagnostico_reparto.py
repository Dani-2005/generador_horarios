from unittest import TestCase

from unefa.diagnostico_reparto import comprobar_sesiones, ConflictoReparto


class DiagnosticoTest(TestCase):
    def setUp(self):
        self.plan = [dict(id_materia=1, nombre_asignatura="Auditoría", codigo_grupo=f"D{i}",
                          horas_semanales=4, reparto_bloques="4") for i in range(1, 4)]
        self.plan.append(dict(id_materia=2, nombre_asignatura="Deporte", horas_semanales=6,
                              preferido=2))
        self.docentes = [dict(id_docente=d, docente=f"Docente {d}", id_materia=m,
                              horas_maximas=12 if d == 1 else 6, tope_semanal=18)
                         for d, m in [(1, 1), (2, 1), (2, 2)]]
        self.franjas = [dict(id_dia=d, nombre_dia=nombre, id_bloque=b,
                             hora_inicio=420+45*b, hora_fin=465+45*b)
                        for d, nombre in [(1, "Lunes"), (4, "Jueves"), (5, "Viernes")]
                        for b in range(7)]
        self.disponibles = [dict(id_docente=1, id_dia=d, id_bloque=b)
                            for d in (1, 4, 5) for b in range(7)
                            if (d == 5 and b != 3) or (d != 5 and b < 4)]
        self.disponibles.extend(dict(id_docente=2, id_dia=1, id_bloque=b) for b in range(6))

    def comprobar(self, externas=()):
        comprobar_sesiones(self.plan, self.docentes, self.franjas, self.disponibles, externas)

    def test_faltan_bloques_consecutivos_con_carga_compartida(self):
        with self.assertRaises(ConflictoReparto) as error:
            self.comprobar()
        for texto in ("Auditoría", "D1, D2, D3", "2 de 3", "4 bloques", "lunes", "jueves",
                      "Docente 2", "viernes de 09:15 a 10:00"):
            self.assertIn(texto, str(error.exception))
        self.disponibles.append(dict(id_docente=1, id_dia=5, id_bloque=3))
        self.comprobar()

    def test_preferencia_no_reserva_carga(self):
        self.docentes.append(dict(self.docentes[-1], id_docente=3))
        self.comprobar()

    def test_no_sugerir_bloque_ocupado_en_otra_carrera(self):
        with self.assertRaises(ConflictoReparto) as error:
            self.comprobar([dict(id_docente=1, id_dia=5, id_bloque=3, hora_inicio=555, hora_fin=600)])
        self.assertNotIn("09:15", str(error.exception))

    def test_no_sugerir_superar_tope(self):
        self.docentes[0]["tope_semanal"] = 14
        with self.assertRaises(ConflictoReparto) as error:
            self.comprobar()
        self.assertNotIn("09:15", str(error.exception))
