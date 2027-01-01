from unittest import TestCase

from migrar_repartos import consolidar
from unefa.vistas.catalogos import validar_reparto


class RepartoPensumTest(TestCase):
    def setUp(self):
        self.datos = dict(id_materia=1, nombre_asignatura="Redes", horas_teoricas=2,
                          horas_practicas=2, horas_laboratorio=2, reparto_bloques="2+4")

    def test_total_y_automatico(self):
        validar_reparto(self.datos)
        self.assertEqual(self.datos["reparto_bloques"], "2+4")
        self.datos["horas_teoricas"] = 3
        with self.assertRaises(ValueError):
            validar_reparto(self.datos)
        self.datos["reparto_bloques"] = ""
        validar_reparto(self.datos)
        self.assertIsNone(self.datos["reparto_bloques"])

    def test_defensa_fija(self):
        self.datos.update(nombre_asignatura="Defensa Integral II", reparto_bloques=None)
        with self.assertRaises(ValueError):
            validar_reparto(self.datos)
        self.datos["horas_laboratorio"] = 0
        validar_reparto(self.datos)
        self.datos["reparto_bloques"] = "4"
        with self.assertRaises(ValueError):
            validar_reparto(self.datos)

    def test_migracion_por_materia(self):
        filas = [dict(self.datos, horas_semanales=6, reparto_bloques=r) for r in (None, "2+4", "4+2")]
        self.assertEqual(consolidar(filas), [("2+4", 1)])
        with self.assertRaises(ValueError):
            consolidar(filas + [dict(filas[0], reparto_bloques="3+3")])
