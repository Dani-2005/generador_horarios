from datetime import timedelta
from io import BytesIO
import unittest

from openpyxl import load_workbook
from unefa.vistas.formato_unefa import exportar_seccion

from unefa.vistas.reportes import DIAS, ENCABEZADOS, cuadricula, espacio, exportar_excel, nombre_reporte


class ReporteExcel(unittest.TestCase):
    def test_plantilla_seccion(self):
        version = dict(nombre_periodo="II-2026", nombre_carrera="Ingeniería de Sistemas")
        filas = []
        for i in range(3):
            inicio = timedelta(hours=7, minutes=i*45)
            filas.append(dict(codigo_grupo="08S-2630-D3", numero_semestre=8, id_dia=1,
                              hora_inicio=inicio, hora_fin=inicio+timedelta(minutes=45),
                              id_materia=1, nombre_asignatura="Teleprocesos", terreno=False,
                              docente="Ana", id_docente=1, id_espacio=1 if i<2 else 2,
                              nombre_ubicacion="2-09" if i<2 else "1-05", codigo_aula="024" if i<2 else "005"))
        archivo = BytesIO()
        exportar_seccion(archivo, "xlsx", version, filas)
        hoja = load_workbook(archivo).active
        self.assertEqual(hoja["F5"].value, "SECCIÓN: 08S-2630-D3")
        self.assertIn("C8:C9", hoja.merged_cells)
        self.assertEqual(hoja["C5"].value, "2-09")
        self.assertEqual(hoja["E5"].value, "024")
        self.assertIn("AULA: 2-09", hoja["C8"].value)
        self.assertIn("1-05", hoja["C10"].value)
        self.assertEqual(hoja["A27"].value, "21:15 - 22:00")
        self.assertEqual(hoja["F30"].value, "024 / 005")
        pdf = BytesIO()
        exportar_seccion(pdf, "pdf", version, filas)
        self.assertTrue(pdf.getvalue().startswith(b"%PDF"))
        with self.assertRaises(ValueError):
            exportar_seccion(BytesIO(), "pdf", version, filas + filas)

    def test_aulas_rotativas_y_terreno(self):
        version = dict(nombre_periodo="II-2026", nombre_carrera="Ingeniería de Sistemas")
        for semestre in (1, 2, 3):
            clase = dict(codigo_grupo=f"{semestre:02}S-2630-D1", numero_semestre=semestre,
                         id_dia=2, hora_inicio=timedelta(hours=7), hora_fin=timedelta(hours=7, minutes=45),
                         id_materia=1, nombre_asignatura="Defensa Integral", docente="Ana", id_docente=1)
            filas = [dict(clase, terreno=True, id_espacio=None, nombre_ubicacion="Patio", codigo_aula="Patio"),
                     dict(clase, id_dia=3, terreno=False, id_espacio=4, nombre_ubicacion="2-15", codigo_aula="030")]
            archivo = BytesIO()
            exportar_seccion(archivo, "xlsx", version, filas)
            hoja = load_workbook(archivo).active
            self.assertNotIn("AULA:", hoja["D8"].value)
            self.assertEqual("AULA: 2-15" in hoja["E8"].value, semestre <= 2)
            for ref in ("C5", "E30"):
                self.assertEqual(hoja[ref].value, None if semestre <= 2 else "2-15")
            for ref in ("E5", "F30"):
                self.assertEqual(hoja[ref].value, None if semestre <= 2 else "030")

    def test_defensa_solo_indica_el_aula_de_teoria(self):
        base = dict(hora_inicio=timedelta(hours=7), hora_fin=timedelta(hours=7, minutes=45),
                    codigo_grupo="01S-2630-D1", docente="Docente", nombre_asignatura="Defensa Integral I")
        terreno = dict(base, id_dia=2, nombre_clase="Defensa Integral I (terreno)",
                       terreno=True, nombre_ubicacion="Patio", codigo_aula="Patio")
        teoria = dict(base, id_dia=3, nombre_clase="Defensa Integral I (teoría)",
                      terreno=False, nombre_ubicacion="2-15", codigo_aula="030")
        self.assertEqual(espacio(terreno), "")
        self.assertEqual(espacio(teoria), "2-15")
        fila = cuadricula([terreno, teoria])[0]
        self.assertEqual(fila[2], "Defensa Integral I (terreno) · 01S-2630-D1 · Docente")
        self.assertTrue(fila[3].endswith(" · 2-15"))

    def test_nombres_para_guardar(self):
        version = dict(nombre_periodo="2027/I", nombre_carrera="Ingeniería de Sistemas")
        fila = dict(codigo_grupo="01S-2630-D1", docente="Ana Pérez", cedula="V123", nombre_ubicacion="1-05")
        for campo, destino in (("id_seccion", "01S-2630-D1"), ("id_docente", "Docente Ana Pérez"),
                               ("id_espacio", "Aula 1-05"), (None, "Ingeniería de Sistemas")):
            for formato in ("pdf", "xlsx"):
                self.assertEqual(nombre_reporte(version, campo, fila, formato),
                                 f"Horario - {destino} - 2027-I.{formato}")

    def test_listado(self):
        archivo = BytesIO()
        fila = ("Miércoles", "07:00–07:45", "01S-2630-D1", "=Texto", "Ana", "001")
        exportar_excel(archivo, "Toda la carrera", [fila])
        hoja = load_workbook(archivo).active
        self.assertEqual(tuple(c.value for c in hoja[2]), ENCABEZADOS)
        self.assertEqual(tuple(c.value for c in hoja[3]), fila)
        self.assertEqual(hoja["D3"].data_type, "s")
        self.assertEqual(hoja.auto_filter.ref, "A2:F3")

    def test_semana(self):
        archivo = BytesIO()
        columnas = ("Bloque", *DIAS)
        exportar_excel(archivo, "01S-2630-D1", [("07:00–07:45", "Matemática I", "", "", "", "", "Dibujo")], columnas)
        hoja = load_workbook(archivo).active
        self.assertEqual(tuple(c.value for c in hoja[2]), columnas)
        self.assertEqual(hoja["B3"].value, "Matemática I")
        self.assertEqual(hoja["G3"].value, "Dibujo")
