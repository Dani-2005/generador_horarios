"""Secciones regulares de jornada diurna, independientes por semestre y período."""

from unefa.conexion import transaccion


def codigos_secciones(carrera, semestre, existentes, cantidad):
    if not 1 <= cantidad <= 9999:
        raise ValueError("Indica una cantidad entre 1 y 9999.")
    # SIS sigue siendo la clave interna del pensum de Sistemas.
    codigo = "2630" if carrera.upper() == "SIS" else carrera
    ocupadas = {nombre.upper() for nombre in existentes}
    nuevas = []
    for numero in range(1, 10000):  # identificador es VARCHAR(5)
        identificador = f"D{numero}"
        if identificador not in ocupadas:
            nuevas.append((f"{semestre:02d}S-{codigo}-{identificador}", identificador))
            if len(nuevas) == cantidad:
                return nuevas
    raise ValueError("No quedan suficientes identificadores disponibles en este semestre.")


def completar_materias(cursor, semestre, seccion=None):
    """Añade solo las asignaciones ausentes dentro de la transacción del cambio."""
    cursor.execute(
        """INSERT INTO materia_seccion (id_seccion, id_materia)
           SELECT s.id_seccion, m.id_materia
           FROM secciones s JOIN materias m USING (id_semestre)
           LEFT JOIN materia_seccion ms ON ms.id_seccion=s.id_seccion AND ms.id_materia=m.id_materia
           WHERE s.id_semestre=%s AND (%s IS NULL OR s.id_seccion=%s) AND ms.id_ms IS NULL""",
        (semestre, seccion, seccion),
    )
    return cursor.rowcount


def crear_secciones(contexto, semestre, previstas):
    contexto.validar_planificacion()
    with transaccion() as cursor:
        cursor.execute(
            """SELECT n.numero_semestre, c.codigo_carrera, t.id_turno, e.id_estatus_seccion
               FROM semestres n JOIN carreras c USING (id_carrera)
               CROSS JOIN turnos_academicos t CROSS JOIN estatus_secciones e
               WHERE n.id_semestre=%s AND n.id_carrera=%s
                 AND t.nombre_turno='Diurno' AND e.estatus='Activo' FOR UPDATE""",
            (semestre, contexto.carrera),
        )
        datos = cursor.fetchone()
        if not datos:
            raise ValueError("Revisa el semestre de la carrera, el turno Diurno y el estatus Activo.")
        cursor.execute(
            "SELECT identificador FROM secciones WHERE id_periodo=%s AND id_semestre=%s FOR UPDATE",
            (contexto.periodo, semestre),
        )
        existentes = [fila["identificador"] for fila in cursor.fetchall()]
        nuevas = codigos_secciones(datos["codigo_carrera"], datos["numero_semestre"], existentes, len(previstas))
        if nuevas != previstas:
            raise ValueError("La lista de secciones cambió. Vuelve a abrir el formulario para actualizarla.")
        for codigo, identificador in nuevas:
            cursor.execute(
                """INSERT INTO secciones
                   (codigo_grupo, identificador, id_semestre, id_periodo, id_turno, id_estatus_seccion)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (codigo, identificador, semestre, contexto.periodo, datos["id_turno"], datos["id_estatus_seccion"]),
            )
            completar_materias(cursor, semestre, cursor.lastrowid)
