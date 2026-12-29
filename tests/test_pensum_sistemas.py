import ast
from pathlib import Path
from unittest import TestCase

from unefa.datos_prueba import DOCENTES
from unefa.pensum_sistemas import leer_pensum, leer_plan


class PensumSistemasTest(TestCase):
    def test_carga_semanal_y_creditos(self):
        materias = leer_pensum()
        self.assertEqual(len(materias), 59)
        self.assertEqual(sum(m.uc for m in materias), 214)
        self.assertEqual([sum(sum(m.horas) for m in materias if m.semestre == n) for n in range(1, 9)],
                         [31, 36, 35, 41, 41, 45, 39, 33])

    def test_folklore_se_programa_en_octavo_sin_sumar_creditos(self):
        octavo = [m for m in leer_pensum() if m.semestre == 8]
        self.assertEqual(len(octavo), 8)
        self.assertEqual(sum(m.uc for m in octavo), 25)
        self.assertEqual([m.registro() for m in octavo if m.codigo == "ACT-11010"],
                         [("ACT-11010", "Tradición, Cultura y Folklore Local", 8, 2, 0, 0, 0, "")])

    def test_cultura_se_programa_en_sexto_sin_sumar_creditos(self):
        sexto = [m for m in leer_pensum() if m.semestre == 6]
        self.assertEqual(len(sexto), 8)
        self.assertEqual(sum(m.uc for m in sexto), 30)
        self.assertEqual([m.registro() for m in sexto if m.codigo == "ACT-13010"],
                         [("ACT-13010", "Cultura y Comunicación", 6, 2, 0, 0, 0, "")])

    def test_trabajo_de_grado_sin_bloques(self):
        plan = leer_plan()
        self.assertEqual(sum(m.uc for m in plan), 224)
        self.assertEqual([m.registro() for m in plan if m.semestre is None],
                         [("TGR-30010", "Trabajo Especial de Grado", None, 0, 0, 0, 10, "214 UC")])
        self.assertNotIn("TGR-30010", {m.codigo for m in leer_pensum()})

    def test_electivas_separadas_y_ejemplo_de_octavo(self):
        materias = leer_pensum()
        electivas = {m.codigo: m.horas for m in materias if m.nombre.startswith("Electiva")}
        self.assertEqual(electivas, {f"SIS-0{n}-{tipo}": (3, 0, 0) for n in (7, 8) for tipo in ("ET", "ENT")})
        self.assertEqual({codigo: carga for codigo, _, _, carga, _ in DOCENTES},
                         {m.codigo: 2 * sum(m.horas) for m in materias if m.semestre == 8})

    def test_requisitos_segun_el_documento(self):
        requisitos = {m.codigo: m.requisitos for m in leer_plan()}
        self.assertEqual(requisitos["MAT-31114"], "MAT-31213/MAT-21413")
        self.assertEqual(requisitos["MAT-21215"], "CO.MAT-21524")
        self.assertEqual(requisitos["SYC-30834"], "CO-SYC-30525")

    def test_instalador_coincide_con_csv(self):
        ruta = Path(__file__).resolve().parents[1] / "base_de_datos" / "sistema_horarios_unefa.sql"
        bloque = ruta.read_text(encoding="utf-8").split("INSERT INTO pensum_sistemas_2010", 1)[1]
        valores = bloque.split("VALUES", 1)[1].split("AS nuevo", 1)[0].strip()
        filas = ast.literal_eval("[" + valores.replace(", NULL,", ", None,") + "]")
        self.assertEqual(filas, [m.registro() for m in leer_plan()])
