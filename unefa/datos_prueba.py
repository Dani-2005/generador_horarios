"""Ejemplo de Ingeniería de Sistemas para probar la generación desde la aplicación."""

from unefa.conexion import transaccion


PERIODO = "Prueba Sistemas 2026-I"
# Código del pensum, nombre ficticio, dedicación, carga lectiva y días disponibles.
DOCENTES = (
    ("MAT-31314", "Elena", "Tiempo variable", 10, (1, 3)),
    ("SYC-32814", "Andrés", "Medio tiempo", 12, (1, 2, 4)),
    ("CJU-37314", "Mariana", "Medio tiempo", 8, (2, 3, 5)),
    ("TTC-31154", "Daniel", "Tiempo completo", 12, (1, 2, 4, 5)),
    ("DIN-31183", "Gabriela", "Dedicación exclusiva", 8, (2, 3, 4, 5)),
)


def cargar_prueba(contexto):
    if contexto.usuario.administrador:
        raise ValueError("Entra con la cuenta de coordinación de Sistemas.")
    with transaccion() as cursor:
        cursor.execute("""SELECT COUNT(*) AS total FROM information_schema.tables
                          WHERE table_schema=DATABASE() AND table_name IN ('carga_lectiva_periodo','docencia_compartida')""")
        if cursor.fetchone()["total"] != 2:
            raise ValueError("Actualiza la base con base_de_datos/sistema_horarios_unefa.sql para usar el ejemplo.")
        cursor.execute("SELECT id_carrera FROM carreras WHERE id_carrera=%s AND codigo_carrera='SIS' FOR UPDATE",
                       (contexto.carrera,))
        if not cursor.fetchone():
            raise ValueError("Este ejemplo corresponde a Ingeniería de Sistemas.")
        cursor.execute("SELECT id_periodo FROM periodos_academicos WHERE nombre_periodo=%s", (PERIODO,))
        existente = cursor.fetchone()
        if existente:
            cursor.execute("""SELECT COUNT(*) AS total FROM secciones s JOIN semestres n USING (id_semestre)
                              WHERE s.id_periodo=%s AND n.id_carrera=%s AND s.codigo_grupo IN ('PR-8-D1','PR-8-D2')""",
                           (existente["id_periodo"], contexto.carrera))
            if cursor.fetchone()["total"] != 2:
                raise ValueError("El período de prueba ya existe con otros datos. Revísalo en Planificación.")
            return existente["id_periodo"]

        cursor.execute("""SELECT m.id_materia, m.codigo_materia, m.id_semestre, m.horas_semanales
                          FROM materias m JOIN semestres n USING (id_semestre)
                          WHERE n.id_carrera=%s AND n.numero_semestre=8""", (contexto.carrera,))
        materias = {fila["codigo_materia"]: fila for fila in cursor.fetchall()}
        if {codigo: carga for codigo, _, _, carga, _ in DOCENTES} != {
            codigo: 2 * fila["horas_semanales"] for codigo, fila in materias.items()
        }:
            raise ValueError("El ejemplo requiere las cinco materias con código de 8.º del pensum diurno 2010.")
        cursor.execute("""SELECT id_espacio FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
                          WHERE estatus='Activo' AND tipo_espacio='Aula' ORDER BY codigo_aula LIMIT 2""")
        aulas = cursor.fetchall()
        if len(aulas) < 2:
            raise ValueError("Activa dos aulas en Espacios para cargar el ejemplo.")
        cursor.execute("""SELECT id_turno, id_bloque FROM bloques_horas JOIN turnos_academicos USING (id_turno)
                          WHERE nombre_turno='Diurno' ORDER BY bloques_horas.hora_inicio""")
        bloques = cursor.fetchall()
        if len(bloques) != 7:
            raise ValueError("El ejemplo requiere los siete bloques del turno diurno.")
        cursor.execute("SELECT id_dia FROM dias_semana")
        if not {1, 2, 3, 4, 5}.issubset({fila["id_dia"] for fila in cursor.fetchall()}):
            raise ValueError("El ejemplo requiere los días de lunes a viernes.")
        cursor.execute("SELECT nombre, id_dedicacion FROM tipos_dedicacion")
        dedicaciones = {fila["nombre"]: fila["id_dedicacion"] for fila in cursor.fetchall()}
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
        secciones = []
        for numero, aula in enumerate(aulas, 1):
            cursor.execute("""INSERT INTO secciones (codigo_grupo,identificador,id_semestre,id_turno,id_espacio,id_periodo)
                              VALUES (%s,%s,%s,%s,%s,%s)""",
                           (f"PR-8-D{numero}", f"D-{numero}", next(iter(materias.values()))["id_semestre"],
                            bloques[0]["id_turno"], aula["id_espacio"], periodo))
            secciones.append(cursor.lastrowid)
        for i, (codigo, nombre, dedicacion, carga, dias) in enumerate(DOCENTES, 1):
            cursor.execute("""INSERT INTO docentes (cedula,primer_nombre,primer_apellido,telefono,email,
                              id_dedicacion,aprobado_desarrollo_docente,id_estatus_docente)
                              VALUES (%s,%s,'Prueba',%s,%s,%s,1,%s)""",
                           (f"V9999900{i}", nombre, f"0000-000000{i}", f"sistemas{i}@prueba.invalid",
                            dedicaciones[dedicacion], activo))
            docente = cursor.lastrowid
            materia = materias[codigo]["id_materia"]
            cursor.execute("INSERT INTO docentes_carreras (id_docente,id_carrera) VALUES (%s,%s)",
                           (docente, contexto.carrera))
            cursor.execute("INSERT INTO docentes_materias (id_docente,id_materia) VALUES (%s,%s)", (docente, materia))
            cursor.execute("INSERT INTO carga_lectiva_periodo VALUES (%s,%s,%s)", (periodo, docente, carga))
            cursor.executemany("""INSERT INTO disponibilidad_docentes (id_periodo,id_docente,id_dia,id_bloque,esta_disponible)
                                  VALUES (%s,%s,%s,%s,1)""",
                               [(periodo, docente, dia, bloque["id_bloque"]) for dia in dias for bloque in bloques])
            cursor.executemany("INSERT INTO materia_seccion (id_seccion,id_materia,id_docente) VALUES (%s,%s,%s)",
                               [(seccion, materia, docente) for seccion in secciones])
        return periodo
