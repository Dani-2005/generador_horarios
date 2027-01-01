import unittest
from unittest.mock import patch
from datetime import timedelta

from unefa.distribucion import indicadores, rotular_defensa, verificar_continuidad
from unefa.vistas.generar_horario import cp_model, optimizar, vista_previa
from unefa.vigencias import carga_externa


class DistribucionTest(unittest.TestCase):
    def setUp(self):
        # Estas pruebas aíslan una sola materia. Las jornadas completas se prueban aparte.
        self.enterContext(patch("unefa.vistas.generar_horario.exigir_jornadas"))
        self.plan = [dict(id_seccion=1, id_materia=1, codigo_grupo="01S-2630-D1", numero_semestre=1,
                          nombre_asignatura="Matemática", horas_semanales=3, horas_laboratorio=0,
                          preferido=None, id_espacio=1)]
        self.docentes = [dict(id_docente=1, id_materia=1, horas_maximas=8, dedicacion="Tiempo completo")]
        self.aulas = [dict(id_espacio=i, tipo_espacio="Aula", planta=i) for i in (1, 2)]
        self.franjas = [dict(id_dia=1, id_bloque=i+1, id_turno=1 if i < 4 else 2,
                            numero_bloque=i+1, hora_inicio=t, hora_fin=t+45)
                        for i, t in enumerate([420, 465, 510, 555, 780, 825, 870])]
        self.disponibles = list(range(1, 8))

    def test_reintenta_solo_si_se_agota_el_tiempo(self):
        for estado, intentos in ((cp_model.UNKNOWN, 2), (cp_model.INFEASIBLE, 1)):
            with self.subTest(estado=estado), patch.object(
                cp_model.CpSolver, "Solve", side_effect=[estado, cp_model.INFEASIBLE]
            ) as resolver:
                with self.assertRaisesRegex(ValueError, "solución compatible"):
                    self.generar()
                self.assertEqual(resolver.call_count, intentos)

    def generar(self):
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in self.disponibles]
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, [])
        verificar_continuidad(filas)
        return filas

    def test_salon_unico_en_primero_aun_sin_optimizar_cambios(self):
        for nombre, horas in (("Geometría Analítica", 4), ("Dibujo", 2)):
            self.plan[0].update(nombre_asignatura=nombre, horas_semanales=horas)
            disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in range(1, horas+1)]
            ocupadas = [dict(self.franjas[0], id_docente=9, id_espacio=1)]
            with patch("unefa.vistas.generar_horario.mejorar_continuidad",
                       side_effect=lambda modelo, solver, estado, *args: (solver, estado)):
                filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, ocupadas)
                self.assertEqual([f["id_espacio"] for f in filas], [2] * horas)
                filas[-1]["id_espacio"] = 1
                with self.assertRaisesRegex(ValueError, "mismo salón"):
                    verificar_continuidad(filas)
                ocupadas.append(dict(self.franjas[1], id_docente=9, id_espacio=2))
                with self.assertRaisesRegex(ValueError, "solución compatible"):
                    optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, ocupadas)

    def test_aula_compartida_prioriza_semestre_superior_y_accesibilidad(self):
        plan = self.plan + [dict(self.plan[0], id_seccion=2, id_materia=2,
                                 numero_semestre=8, codigo_grupo="08S-2630-D1")]
        docentes = self.docentes + [dict(self.docentes[0], id_docente=2, id_materia=2)]
        disponibles = [dict(id_docente=d, id_dia=1, id_bloque=i) for d in (1, 2) for i in (1, 2, 3)]
        for fila in plan:
            fila["id_espacio"] = 2
        for baja, aula in ((False, 2), (True, 1)):
            docentes[1]["requiere_planta_baja"] = baja
            filas, _ = optimizar(plan, docentes, self.aulas, self.franjas, disponibles, [])
            self.assertEqual([f["id_espacio"] for f in filas if f["id_seccion"] == 2], [aula]*3)
            self.assertEqual({f["id_espacio"] for f in filas if f["id_seccion"] == 1}, {3-aula})

    def test_referencia_incompatible_vuelve_a_buscar(self):
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in (2, 3, 4)]
        referencia = {(1, 1, 1, i): 1 for i in (1, 2, 3)}
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas,
                             disponibles, [], referencia=referencia)
        self.assertEqual({f["id_bloque"] for f in filas}, {2, 3, 4})

    def test_otro_horario_excluye_las_horas_previas_aunque_haya_dos_aulas(self):
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in range(1, 5)]
        anterior = {(1, 1, 1, i): 1 for i in (1, 2, 3)}
        datos = self.plan, self.docentes, self.aulas, self.franjas, disponibles, []
        filas, _ = optimizar(*datos, referencia=anterior, evitar=[anterior])
        self.assertEqual({f["id_bloque"] for f in filas}, {2, 3, 4})
        otra = {(1, 1, 1, i): 2 for i in (2, 3, 4)}
        with self.assertRaisesRegex(ValueError, "No hay otra distribución"):
            optimizar(*datos, referencia=otra, evitar=[anterior, otra])

    def test_referencia_valida_respeta_aula_obligatoria(self):
        disponibles = [dict(id_docente=1, id_dia=1, id_bloque=i) for i in self.disponibles]
        referencia = {(1, 1, 1, i): 2 for i in (2, 3, 4)}
        self.plan[0]["id_aula_obligatoria"] = 2
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas,
                             disponibles, [], referencia=referencia)
        self.assertEqual({(f["id_bloque"], f["id_espacio"]) for f in filas}, {(2, 2), (3, 2), (4, 2)})

    def test_no_reparte_una_materia_entre_dos_docentes(self):
        self.docentes.append(dict(self.docentes[0], id_docente=2))
        disponibles = [dict(id_docente=d, id_dia=1, id_bloque=b)
                       for d, b in [(1, 1), (1, 2), (2, 3)]]
        with self.assertRaisesRegex(ValueError, "No hay una solución"):
            optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, [])
        disponibles.append(dict(id_docente=1, id_dia=1, id_bloque=3))
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, self.franjas, disponibles, [])
        self.assertEqual({f["id_docente"] for f in filas}, {1})

    def defensa(self, dia, inicio=420, dia_teoria=1):
        self.plan[0].update(nombre_asignatura="Defensa Integral de la Nación VIII", horas_semanales=4)
        franjas = [dict(id_dia=d, id_bloque=i+1, id_turno=1, numero_bloque=i+1,
                        hora_inicio=timedelta(minutes=m), hora_fin=timedelta(minutes=m+45))
                   for d, base in [(dia_teoria, 510), (dia, inicio)]
                   for i, m in enumerate((base, base+45))]
        disponibles = [dict(f, id_docente=1) for f in franjas]
        return optimizar(self.plan, self.docentes, self.aulas, franjas, disponibles, [])[0]

    def test_defensa_martes_o_jueves(self):
        for dia in (2, 4):
            filas = self.defensa(dia)
            verificar_continuidad(filas)
            rotular_defensa(filas)
            self.assertEqual(len(filas), 4)
            for f in filas:
                parte = "(terreno)" if f["id_dia"] == dia else "(teoría)"
                self.assertTrue(f["nombre_clase"].endswith(parte))


    def test_defensa_admite_teoria_el_sabado(self):
        filas = self.defensa(2, dia_teoria=6)
        verificar_continuidad(filas)
        self.assertEqual([f["id_dia"] for f in filas if not f["terreno"]], [6, 6])

    def test_defensa_sin_franja_valida(self):
        for dia, inicio in ((3, 420), (2, 465)):
            with self.assertRaisesRegex(ValueError, "terreno"):
                self.defensa(dia, inicio)

    def test_terreno_compartido_y_teoria_exclusiva(self):
        plan = [dict(self.plan[0], nombre_asignatura="Defensa Integral I", horas_semanales=4,
                     id_seccion=s, codigo_grupo=f"01S-2630-D{s}") for s in (1, 2, 3)]
        franjas = [dict(id_dia=dia, id_bloque=i+1, id_turno=1, numero_bloque=i+1,
                        hora_inicio=timedelta(minutes=m), hora_fin=timedelta(minutes=m+45))
                   for dia in (1, 2, 3, 5) for i, m in enumerate((420, 465))]
        disponibles = [dict(f, id_docente=1) for f in franjas]
        filas, _ = optimizar(plan, self.docentes, self.aulas[:1], franjas, disponibles, [])
        self.assertEqual(len(filas), 12)
        self.assertEqual(carga_externa(filas)[1], 8)
        self.assertEqual(sum(f.get("terreno", False) for f in filas), 6)
        self.assertTrue(all((f["id_espacio"] is None) == f["terreno"] for f in filas))
        self.assertEqual({f["id_dia"] for f in filas if not f["terreno"]}, {1, 3, 5})
        with self.assertRaises(ValueError):
            optimizar(plan, self.docentes, self.aulas[:1], franjas, disponibles[:-2], [])

    def test_terreno_deja_libre_el_aula_obligatoria_de_teoria(self):
        defensa = dict(self.plan[0], nombre_asignatura="Defensa Integral I",
                       horas_semanales=4, id_aula_obligatoria=1)
        otra = dict(self.plan[0], id_seccion=2, id_materia=2, horas_semanales=2)
        docentes = self.docentes + [dict(self.docentes[0], id_docente=2, id_materia=2)]
        franjas = [dict(id_dia=d, id_bloque=i+1, id_turno=1, numero_bloque=i+1,
                        hora_inicio=timedelta(minutes=m), hora_fin=timedelta(minutes=m+45))
                   for d in (1, 2) for i, m in enumerate((420, 465))]
        disponibles = [dict(f, id_docente=1) for f in franjas]
        disponibles.extend(dict(f, id_docente=2) for f in franjas if f["id_dia"] == 2)
        filas, _ = optimizar([defensa, otra], docentes, self.aulas[:1], franjas, disponibles, [])
        self.assertEqual(sum(f["id_espacio"] == 1 for f in filas), 4)
        self.assertEqual(sum(f["id_dia"] == 2 and f["id_espacio"] is None for f in filas), 2)
        self.assertEqual(sum(f["id_dia"] == 2 and f["id_espacio"] == 1 for f in filas), 2)

    def test_mediodia_lectivo(self):
        franjas = [dict(self.franjas[0], id_bloque=i, numero_bloque=i,
                        hora_inicio=m, hora_fin=m+45, id_turno=2 if m >= 780 else 1)
                   for i, m in ((7, 690), (14, 735), (8, 780))]
        disponibles = [dict(f, id_docente=1) for f in franjas]
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, franjas, disponibles, [])
        verificar_continuidad(filas)
        self.assertEqual(indicadores(filas, franjas)[:3], (0, 2, 1))

    def test_defensa_impide_mover_un_bloque_de_terreno(self):
        filas = self.defensa(2)
        next(f for f in filas if f["id_dia"] == 2)["id_dia"] = 4
        with self.assertRaisesRegex(ValueError, "terreno"):
            verificar_continuidad(filas)

    def test_matematica_solo_entre_semana(self):
        sabado = [dict(f, id_dia=6) for f in self.franjas[:3]]
        disponibles = [dict(id_docente=1, id_dia=6, id_bloque=i) for i in (1, 2, 3)]
        for nombre in ("Matemática I", "MATEMATICA II", "Matemática III"):
            self.plan[0]["nombre_asignatura"] = nombre
            with self.assertRaisesRegex(ValueError, "suficientes bloques"):
                optimizar(self.plan, self.docentes, self.aulas, sabado, disponibles, [])
            with self.assertRaisesRegex(ValueError, "lunes a viernes"):
                verificar_continuidad([dict(self.plan[0], id_dia=6)])
        self.plan[0]["nombre_asignatura"] = "Lógica Matemática"
        filas, _ = optimizar(self.plan, self.docentes, self.aulas, sabado, disponibles, [])
        self.assertEqual(len(filas), 3)
        verificar_continuidad(filas)

    def test_tres_bloques_seguidos_por_la_manana(self):
        self.disponibles.remove(4)
        self.assertEqual([f["id_bloque"] for f in self.generar()], [1, 2, 3])

    def test_tarde_si_es_la_unica_posibilidad(self):
        self.disponibles = [1, 3, 5, 6, 7]
        self.assertEqual([f["id_bloque"] for f in self.generar()], [5, 6, 7])

    def test_misma_materia_no_admite_saltos_ni_receso(self):
        for bloques in ([1, 2, 4], [3, 4, 5]):
            self.disponibles = bloques
            with self.assertRaises(ValueError):
                self.generar()
            filas = [dict(self.franjas[i-1], id_seccion=1, id_materia=1) for i in bloques]
            with self.assertRaisesRegex(ValueError, "consecutivos"):
                verificar_continuidad(filas)

    def test_salon_fijo_y_accesibilidad(self):
        self.plan[0]["id_aula_obligatoria"] = 2
        self.assertEqual({f["id_espacio"] for f in self.generar()}, {2})
        self.docentes[0]["requiere_planta_baja"] = True
        with self.assertRaisesRegex(ValueError, "planta baja"):
            self.generar()

    def test_vista_previa_del_horario_por_seccion(self):
        filas = self.generar()
        self.docentes[0]["docente"] = "Prueba"
        for aula in self.aulas:
            aula["nombre_ubicacion"] = "Aula"
        detalle = vista_previa(filas, (self.plan, self.docentes, self.aulas))
        self.assertEqual(list(detalle), ["01S-2630-D1"])
        self.assertEqual(len(detalle["01S-2630-D1"]), 3)
