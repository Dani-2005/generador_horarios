import unittest

from unefa.horarios import preparar_ajuste, sesiones_ajustables, tramos_destino


class AjusteClase(unittest.TestCase):
    def setUp(self):
        self.franjas = [dict(id_bloque=pk, hora_inicio=i*45, hora_fin=(i+1)*45)
                        for i, pk in enumerate((6, 7, 14, 8))]
        self.clase = [dict(b, id_celda=i, id_dia=1, id_seccion=3, id_materia=4,
                           id_docente=5, id_espacio=10+i, presencial=i)
                      for i, b in enumerate(self.franjas[1:3])]

    def test_agrupa_por_dia_incluso_solo_siceu_y_excluye_terreno(self):
        otro = dict(self.clase[0], id_dia=2, id_celda=3)
        filas = self.clase[::-1] + [otro, dict(otro, terreno=True)]
        self.assertEqual(sesiones_ajustables(filas), [self.clase, [otro]])

    def test_franjas_segun_horas_y_sin_saltos(self):
        self.assertEqual(list(tramos_destino(self.franjas, 3)),
                         [self.franjas[:3], self.franjas[1:]])
        self.assertFalse(list(tramos_destino(self.franjas[::2], 2)))

    def test_desplazar_un_bloque_sin_chocar_con_la_propia_clase(self):
        for inicio, esperado in [(0, [(0, 6, 10), (1, 7, 11)]), (2, [(1, 8, 11), (0, 14, 10)])]:
            cambios = preparar_ajuste(self.clase, self.clase, self.franjas[inicio:inicio+2], 1, None)
            self.assertEqual([(f["id_celda"], f["id_bloque"], f["id_espacio"]) for f in cambios], esperado)

    def test_conflicto_en_segundo_bloque(self):
        otra = dict(self.franjas[1], id_celda=9, id_dia=2, id_seccion=6, id_docente=7, id_espacio=8)
        for campo, valor in [("id_seccion", 3), ("id_docente", 5), ("id_espacio", 20)]:
            filas = self.clase + [{**otra, campo: valor}]
            with self.assertRaisesRegex(ValueError, "ya tiene clase"):
                preparar_ajuste(filas, self.clase, self.franjas[:2], 2, 20)
