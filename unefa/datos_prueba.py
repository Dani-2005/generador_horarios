"""Ejemplo de Ingeniería de Sistemas para probar la generación desde la aplicación."""

from unefa.conexion import transaccion
from unefa.secciones import codigos_secciones


PERIODO = "Prueba Sistemas 2026-I"
# Código del pensum, nombre ficticio, dedicación, carga lectiva y días disponibles.
DOCENTES = (
    ("MAT-31314", "Elena", "Tiempo variable", 10, (1, 3)),
    ("SYC-32814", "Andrés", "Medio tiempo", 12, (1, 2, 4)),
    ("CJU-37314", "Mariana", "Medio tiempo", 8, (2, 3, 5)),
    ("TTC-31154", "Daniel", "Tiempo completo", 12, (1, 2, 4, 5)),
    ("DIN-31183", "Gabriela", "Dedicación exclusiva", 8, (2, 3, 4, 5)),
    ("SIS-08-ET", "Luis", "Medio tiempo", 6, (1, 2, 3, 4, 5)),
    ("SIS-08-ENT", "Carla", "Medio tiempo", 6, (1, 2, 3, 4, 5)),
    ("ACT-11010", "Rafael", "Tiempo variable", 4, (1, 2, 3, 4, 5)),
)


def cargar_prueba(contexto):
    if contexto.carrera is None:
        raise ValueError("Selecciona Ingeniería de Sistemas para cargar el ejemplo.")
    with transaccion() as cursor:
        cursor.execute("""SELECT COUNT(*) AS total FROM information_schema.tables
                          WHERE table_schema=DATABASE() AND table_name = 'carga_lectiva_periodo'""")
        if cursor.fetchone()["total"] != 1:
            raise ValueError("Actualiza la base con base_de_datos/sistema_horarios_unefa.sql para usar el ejemplo.")
        cursor.execute("SELECT id_carrera FROM carreras WHERE id_carrera=%s AND codigo_carrera='SIS' FOR UPDATE",
                       (contexto.carrera,))
        if not cursor.fetchone():
            raise ValueError("Este ejemplo corresponde a Ingeniería de Sistemas.")
        grupos = codigos_secciones("SIS", 8, [], 2)
        cursor.execute("SELECT id_periodo FROM periodos_academicos WHERE nombre_periodo=%s", (PERIODO,))
        existente = cursor.fetchone()
        if existente:
            cursor.execute("""SELECT s.codigo_grupo FROM secciones s JOIN semestres n USING (id_semestre)
                              WHERE s.id_periodo=%s AND n.id_carrera=%s""",
                           (existente["id_periodo"], contexto.carrera))
            codigos = {fila["codigo_grupo"] for fila in cursor.fetchall()}
            if not ({codigo for codigo, _ in grupos} <= codigos or {"PR-8-D1", "PR-8-D2"} <= codigos):
                raise ValueError("El período de prueba ya existe con otros datos. Revísalo en Secciones.")
            return existente["id_periodo"]

        cursor.execute("""SELECT m.id_materia, m.codigo_materia, m.id_semestre, m.horas_semanales
                          FROM materias m JOIN semestres n USING (id_semestre)
                          WHERE n.id_carrera=%s AND n.numero_semestre=8""", (contexto.carrera,))
        materias = {fila["codigo_materia"]: fila for fila in cursor.fetchall()}
        if {codigo: carga for codigo, _, _, carga, _ in DOCENTES} != {
            codigo: 2 * fila["horas_semanales"] for codigo, fila in materias.items()
        }:
            raise ValueError("El ejemplo requiere las ocho materias de 8.º, incluidas las electivas y la actividad complementaria.")
        cursor.execute("""SELECT id_espacio FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
                          WHERE estatus='Activo' AND tipo_espacio='Aula' ORDER BY codigo_aula LIMIT 2""")
        aulas = cursor.fetchall()
        if len(aulas) < 2:
            raise ValueError("Activa dos aulas en Aulas y laboratorios para cargar el ejemplo.")
        cursor.execute("""SELECT id_turno, id_bloque FROM bloques_horas JOIN turnos_academicos USING (id_turno)
                          WHERE nombre_turno='Diurno' ORDER BY bloques_horas.hora_inicio""")
        bloques = cursor.fetchall()
        if len(bloques) != 7:
            raise ValueError("El ejemplo requiere los siete bloques del turno diurno.")
        cursor.execute("SELECT id_dia FROM dias_semana")
        if not {1, 2, 3, 4, 5}.issubset({fila["id_dia"] for fila in cursor.fetchall()}):
            raise ValueError("El ejemplo requiere los días de lunes a viernes.")
        cursor.execute("SELECT nombre, id_dedicacion, horas_maximas FROM tipos_dedicacion")
        dedicaciones = {fila["nombre"]: fila for fila in cursor.fetchall()}
        if any(dedicacion not in dedicaciones for _, _, dedicacion, _, _ in DOCENTES):
            raise ValueError("Revisa los tipos de dedicación del catálogo de docentes.")
        cursor.execute("SELECT id_estatus_docente FROM estatus_docentes WHERE estatus='Activo'")
        estado = cursor.fetchone()
        if not estado:
            raise ValueError("Falta el estatus Activo en el catálogo de docentes.")
        activo = estado["id_estatus_docente"]
        cursor.execute("""INSERT INTO periodos_academicos (nombre_periodo,fecha_inicio,fecha_fin)
                          VALUES (%s,'2026-01-12','2026-06-30')""", (PERIODO,))
        periodo = cursor.lastrowid
        cursor.executemany("INSERT INTO espacios_carrera_periodo (id_carrera,id_periodo,id_espacio) VALUES (%s,%s,%s)",
                           [(contexto.carrera, periodo, aula["id_espacio"]) for aula in aulas])
        secciones = []
        for (grupo, identificador), aula in zip(grupos, aulas):
            cursor.execute("""INSERT INTO secciones (codigo_grupo,identificador,id_semestre,id_turno,id_espacio,id_periodo)
                              VALUES (%s,%s,%s,%s,%s,%s)""",
                           (grupo, identificador, next(iter(materias.values()))["id_semestre"],
                            bloques[0]["id_turno"], aula["id_espacio"], periodo))
            secciones.append(cursor.lastrowid)
        for i, (codigo, nombre, dedicacion, carga, dias) in enumerate(DOCENTES, 1):
            cursor.execute("""INSERT INTO docentes (cedula,primer_nombre,primer_apellido,telefono,email,
                              id_dedicacion,aprobado_desarrollo_docente,id_estatus_docente)
                              VALUES (%s,%s,'Prueba',%s,%s,%s,1,%s)""",
                           (f"V9999900{i}", nombre, f"0000-000000{i}", f"sistemas{i}@prueba.invalid",
                            dedicaciones[dedicacion]["id_dedicacion"], activo))
            docente = cursor.lastrowid
            materia = materias[codigo]["id_materia"]
            cursor.execute("INSERT INTO docentes_materias (id_docente,id_materia) VALUES (%s,%s)", (docente, materia))
            cursor.execute("INSERT INTO carga_lectiva_periodo VALUES (%s,%s,%s)", (periodo, docente, carga))
            cursor.executemany("""INSERT INTO disponibilidad_docentes (id_periodo,id_docente,id_dia,id_bloque,esta_disponible)
                                  VALUES (%s,%s,%s,%s,1)""",
                               [(periodo, docente, dia, bloque["id_bloque"]) for bloque in bloques for dia in dias]
                               [:dedicaciones[dedicacion]["horas_maximas"]])
            cursor.executemany("INSERT INTO materia_seccion (id_seccion,id_materia,id_docente) VALUES (%s,%s,%s)",
                               [(seccion, materia, docente) for seccion in secciones])
        return periodo
