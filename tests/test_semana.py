from datetime import timedelta
import tkinter as tk
import unittest
from unittest.mock import patch

from unefa.vistas.semana import DIAS, HorarioSemanal, agrupar
from unefa.vistas.disponibilidad import DisponibilidadSemanal
from unefa.vistas.interfaz import AZUL_REY, BLANCO


class EncabezadoTest(unittest.TestCase):
    def setUp(self):
        try:
            ventana = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(ventana.destroy)
        ventana.attributes("-alpha", 0)
        self.ventana = ventana

    @patch("unefa.vistas.semana.consultar", return_value=[])
    def test_dias_visibles_al_abrir_y_redimensionar(self, consultar):
        ventana = self.ventana
        semana = HorarioSemanal(ventana)
        semana.pack(fill="both", expand=True)
        dias = semana.dias
        for ancho in (920, 710, 1200):
            ventana.geometry(f"{ancho}x430")
            ventana.update()
            textos = [i for i in dias.find_all() if dias.type(i) == "text"]
            self.assertEqual(tuple(dias.itemcget(i, "text") for i in textos), DIAS)
            for item in textos:
                _, arriba, _, abajo = dias.bbox(item)
                self.assertGreaterEqual(arriba, 0)
                self.assertLessEqual(abajo, dias.winfo_height())

    @patch("unefa.vistas.semana.consultar")
    def test_rueda_mantiene_alineadas_las_horas(self, consultar):
        consultar.return_value = [
            dict(hora_inicio=timedelta(minutes=i), hora_fin=timedelta(minutes=i+45))
            for i in range(420, 1050, 45)
        ]
        semana = HorarioSemanal(self.ventana)
        semana.pack(fill="both", expand=True)
        tabla, reloj = semana.tabla, semana.reloj
        for alto in (410, 190, 410):
            self.ventana.geometry(f"710x{int(semana.winfo_fpixels(f'{alto}p'))}")
            self.ventana.update()
            for control, delta in ((tabla, 120), (reloj, -120), (tabla, 120)):
                control.event_generate("<MouseWheel>", delta=delta)
                self.ventana.update()
                self.assertEqual(tabla.canvasy(0), reloj.canvasy(0))
                if alto == 190 and delta < 0:
                    self.assertGreater(tabla.canvasy(0), 0)
                else:
                    self.assertEqual(tabla.canvasy(0), 0)


    def test_disponibilidad_por_bloque_y_seleccion_multiple(self):
        self.ventana.geometry("710x410")
        semana = DisponibilidadSemanal(self.ventana)
        semana.pack(fill="both", expand=True)
        datos = [dict(id_dia=d, id_bloque=i+1, hora_inicio=timedelta(minutes=420+45*i),
                      hora_fin=timedelta(minutes=465+45*i), esta_disponible=estado)
                 for d in range(1, 7) for i, estado in enumerate((None, 1, 1, 0))]
        semana.cargar(datos)
        self.ventana.update()
        self.assertEqual(len(semana.items_celda), 24)
        horas = [semana.reloj.itemcget(t, "text") for t in semana.reloj.find_all()
                 if semana.reloj.type(t) == "text"]
        self.assertEqual(horas[0], "07:00 – 07:45")
        self.assertEqual([semana.tabla.itemcget(semana.items_celda[0, i][1], "text") for i in range(4)],
                         ["Sin registrar", "Disponible", "Disponible", "No disponible"])

        def pulsar(pos, evento="<Button-1>", estado=0):
            x1, y1, x2, y2 = semana.tabla.coords(semana.items_celda[pos][0])
            semana.tabla.event_generate(evento, x=int((x1+x2)/2), y=int((y1+y2)/2), state=estado)

        pulsar((0, 0))
        pulsar((1, 1), "<B1-Motion>", 256)
        pulsar((2, 2))
        self.assertEqual(semana.seleccion, {(0, 0), (0, 1), (1, 0), (1, 1), (2, 2)})
        pulsar((0, 0))
        self.assertEqual(semana.seleccion, {(0, 1), (1, 0), (1, 1), (2, 2)})
        pulsar((0, 0))
        pulsar((1, 1), "<B1-Motion>", 256)
        self.assertEqual(semana.seleccion, {(0, 0), (0, 1), (1, 0), (1, 1), (2, 2)})
        pulsar((1, 1))
        pulsar((0, 0), "<B1-Motion>", 256)
        self.assertEqual(semana.seleccion, {(2, 2)})
        semana.cargar(datos)
        self.assertFalse(semana.seleccion)
        self.assertIsNone(semana.pendiente)

    @patch("unefa.vistas.disponibilidad.monotonic")
    def test_transicion_y_cambio_de_seleccion(self, reloj):
        ajustes = {"animaciones": True}
        semana = DisponibilidadSemanal(self.ventana, ajustes=ajustes)
        semana.cargar([dict(id_dia=1, hora_inicio=timedelta(hours=7),
                            hora_fin=timedelta(hours=7, minutes=45), esta_disponible=None)])
        fondo, _ = semana.items_celda[0, 0]

        def color():
            return semana.tabla.itemcget(fondo, "fill")

        with patch.object(semana, "after", return_value="pendiente") as programar:
            reloj.return_value = 0
            semana.seleccionar({(0, 0)})
            self.assertEqual(color(), BLANCO)
            reloj.return_value = 0.1
            programar.call_args.args[1]()
            intermedio = color()
            self.assertNotIn(intermedio.upper(), (AZUL_REY, BLANCO))
            semana.seleccionar(set())
            self.assertEqual(color(), intermedio)
            reloj.return_value = 0.4
            programar.call_args.args[1]()
            self.assertEqual(color(), BLANCO)
            self.assertIsNone(semana.pendiente)
        ajustes["animaciones"] = False
        semana.seleccionar({(0, 0)})
        self.assertEqual(color(), AZUL_REY)
        self.assertIsNone(semana.pendiente)


class SemanaTest(unittest.TestCase):
    horas = [(timedelta(minutes=i), timedelta(minutes=i+45)) for i in (645, 690, 780)]

    def clase(self, i, **cambios):
        inicio, fin = self.horas[i]
        fila = dict(hora_inicio=inicio, hora_fin=fin, id_dia=6, codigo_grupo="D1",
                    id_materia=1, id_docente=2, id_espacio=3, presencial=True)
        return dict(fila, **cambios)

    def test_consecutivos_y_pausa(self):
        horas, dias = agrupar(self.horas, [self.clase(i) for i in (2, 0, 1)])
        self.assertEqual(horas, self.horas)
        self.assertEqual(len(dias), 6)
        self.assertEqual([g[:2] for g in dias[5]], [[0, 2], [2, 3]])
        self.assertEqual([g[2] for g in dias[0]], [[], [], []])

    def test_cambios_separan_clases(self):
        for cambio in (dict(id_espacio=4), dict(id_docente=None), dict(presencial=False),
                       dict(id_materia=2), dict(codigo_grupo="D2")):
            with self.subTest(cambio=cambio):
                _, dias = agrupar(self.horas, [self.clase(0), self.clase(1, **cambio)])
                self.assertEqual(len(dias[5]), 3)

    def test_simultaneas_conservan_ambas_secciones(self):
        filas = [self.clase(0), self.clase(0, codigo_grupo="D2"), self.clase(1)]
        _, dias = agrupar(self.horas, filas)
        self.assertEqual(dias[5][0], [0, 1, filas[:2]])
        self.assertEqual(dias[5][1], [1, 2, filas[2:]])
