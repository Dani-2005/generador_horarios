import unittest
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas.dashboard import pasos_planificacion
from unefa.vistas.menu import GRUPOS
from unefa.vistas.preparacion import diagnostico
from unefa.vistas.reportes import destinatarios_reporte


class PlanificacionTest(unittest.TestCase):
    contexto = Contexto(Usuario(1, "admin", "Superadministrador", None), 1, 2)
    datos = {"materias": 5, "docentes": 3, "semestres": 1}
    espacios = {"total": 3, "laboratorios": 1}

    def pasos(self, filas, versiones=()):
        return pasos_planificacion(self.contexto, self.datos, filas, self.espacios, versiones)

    def test_sin_secciones_no_se_completa_la_validacion(self):
        pasos = self.pasos([])
        self.assertEqual(len(pasos), 10)
        self.assertEqual(next(destino for _, destino, listo in pasos if not listo), "Secciones")
        self.assertFalse(pasos[7][2])
        destinos = {nombre for _, grupo in GRUPOS for nombre, _ in grupo}
        self.assertTrue(all(destino in destinos for _, destino, _ in pasos))

    @patch("unefa.vistas.preparacion.consultar")
    @patch("unefa.vistas.preparacion.revisar")
    def test_carga_compartida_entre_secciones(self, revisar, consultar):
        consultar.return_value = [self.espacios]
        fila = dict(nombre_asignatura="Química", id_ms=1, habilitados=1, disponibles=1,
                    horas_laboratorio=0, horas_semanales=7, secciones=3, carga_total=18)
        revisar.return_value = [fila]
        diagnostico(self.contexto)
        self.assertIn("18 de 21", fila["estado"])
        fila.update(carga_total=0)
        diagnostico(self.contexto)
        self.assertEqual(fila["destino"], "Disponibilidad y carga")
        fila.update(carga_total=28, capacidad_secciones=2)
        diagnostico(self.contexto)
        self.assertIn("2 de 3 secciones", fila["estado"])
        self.assertEqual(fila["destino"], "Disponibilidad y carga")
        fila.update(nombre_asignatura="Defensa Integral I", horas_semanales=4, carga_total=8)
        diagnostico(self.contexto)
        self.assertIsNone(fila["destino"])
        fila.update(capacidad_teoria=2)
        diagnostico(self.contexto)
        self.assertIn("Solo lunes a viernes", fila["estado"])
        self.assertEqual(fila["destino"], "Disponibilidad y carga")
        fila.update(capacidad_teoria=3)
        diagnostico(self.contexto)
        self.assertIsNone(fila["destino"])

    def test_validacion_y_publicacion_de_la_ultima_version(self):
        fila = dict(nombre_asignatura="Prueba", id_ms=1, habilitados=1, disponibles=1, horas_laboratorio=1)
        with patch("unefa.vistas.preparacion.consultar", return_value=[self.espacios]), \
             patch("unefa.vistas.preparacion.revisar", return_value=[fila]):
            filas, _ = diagnostico(self.contexto)
            self.assertIsNone(filas[0]["destino"])
            publicada = {"estado": "Publicado"}
            self.assertTrue(all(listo for _, _, listo in self.pasos(filas, [publicada])))
            self.assertFalse(self.pasos(filas, [{"estado": "Borrador"}, publicada])[-1][2])
            fila["disponibles"] = 0
            filas, _ = diagnostico(self.contexto)
            self.assertEqual(filas[0]["destino"], "Disponibilidad y carga")
            self.assertFalse(self.pasos(filas)[7][2])


class ReportesTest(unittest.TestCase):
    def test_opciones_separadas_y_listado_completo(self):
        fila = dict(codigo_grupo="08S-2630-D1", id_seccion=1, docente="Ana", cedula="V1",
                    id_docente=2, codigo_aula="A-01", id_espacio=3)
        for tipo, etiqueta, campo, pk in (("sección", "08S-2630-D1", "id_seccion", 1),
                                          ("docente", "Ana · V1", "id_docente", 2),
                                          ("aula", "A-01", "id_espacio", 3)):
            self.assertEqual(destinatarios_reporte([fila, fila], tipo),
                             {etiqueta: (campo, pk), "Toda la carrera": (None, None)})
