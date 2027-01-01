import unittest
from unittest.mock import patch

from unefa.conexion import Contexto, Usuario
from unefa.vistas.dashboard import pasos_planificacion
from unefa.vistas.menu import GRUPOS
from unefa.vistas.preparacion import diagnostico, resumen_espacios
from unefa.vistas.reportes import destinatarios_reporte


class PlanificacionTest(unittest.TestCase):
    contexto = Contexto(Usuario(1, "admin", "Superadministrador", None), 1, 2)
    datos = {"materias": 5, "docentes": 3, "semestres": 1}
    espacios = {"total": 3}

    def validar_espacio(self, contexto=None, **datos):
        espacios = dict(total=11, planta_baja=5)
        fila = dict(nombre_asignatura="Redes", id_ms=1, horas_laboratorio=3, horas_semanales=6,
                    habilitados=1, disponibles=1, requiere_baja=False)
        fila.update(datos)
        with patch("unefa.vistas.preparacion.consultar", return_value=[espacios]), \
             patch("unefa.vistas.preparacion.revisar", return_value=[fila]):
            diagnostico(contexto or self.contexto)
        return fila

    def test_redes_sin_laboratorio(self):
        fila = self.validar_espacio()
        self.assertIsNone(fila["destino"])
        self.assertIsNone(self.validar_espacio(id_aula_obligatoria=7, tipo_fijo="Aula",
                                              estatus_fijo="Activo", asignada=True)["destino"])
        coordinador = Contexto(Usuario(2, "coord", "Coordinador", 1), 1, 2)
        fila = self.validar_espacio(coordinador, id_aula_obligatoria=7, tipo_fijo="Aula",
                                    estatus_fijo="Activo", asignada=False)
        self.assertIn("superadministrador", fila["detalle"])
        self.assertEqual(fila["destino"], "Aulas")

    def test_distingue_salon_inactivo_incompatible_y_sin_asignar(self):
        fijo = dict(id_aula_obligatoria=7, aula_fija="2-09 (024)", estatus_fijo="Activo",
                    tipo_fijo="Aula", asignada=False, planta_fija=2)
        fila = self.validar_espacio(**fijo)
        self.assertIn("2-09 (024)", fila["estado"])
        self.assertEqual(fila["destino"], "Asignación de aulas")
        resumen = resumen_espacios([fila, fila], {"total": 11})
        self.assertEqual(resumen.count("2-09 (024)"), 1)
        for cambio, causa in ((dict(estatus_fijo="Inactivo"), "no está activo"),
                              (dict(tipo_fijo="Ambiente"), "no es un espacio de clase"),
                              (dict(requiere_baja=True), "planta baja")):
            fila = self.validar_espacio(**(fijo | cambio))
            self.assertIn(causa, fila["estado"])
            self.assertEqual(fila["destino"], "Asignación de materias")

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
        self.assertNotIn("Solo lunes a viernes", fila["estado"])
        self.assertIn("Teoría insuficiente", fila["estado"])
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
