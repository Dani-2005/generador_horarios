from unittest import TestCase

from unefa.vistas.interfaz import _posicion_centrada


class PosicionDialogoTest(TestCase):
    def test_centro_de_la_ventana_desplazada(self):
        self.assertEqual(_posicion_centrada((80, 40, 1100, 740), (420, 350), (0, 0, 1280, 760)),
                         (380, 215))

    def test_monitor_a_la_izquierda_del_principal(self):
        self.assertEqual(_posicion_centrada((-1250, 50, -250, 750), (400, 300), (-1440, 0, 0, 860)),
                         (-950, 250))

    def test_respeta_los_bordes_y_la_barra_de_tareas(self):
        self.assertEqual(_posicion_centrada((800, 450, 1500, 950), (400, 300), (0, 0, 1280, 720)),
                         (880, 420))

    def test_conserva_el_borde_superior_de_un_formulario_grande(self):
        self.assertEqual(_posicion_centrada((100, 100, 800, 500), (1400, 900), (30, 10, 1280, 720)),
                         (30, 10))
