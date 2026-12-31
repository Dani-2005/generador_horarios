"""Secciones regulares de jornada diurna, independientes por semestre y período."""

from unefa.asignacion_aulas import ASIGNADOS, exigir_espacio
from unefa.conexion import consultar, transaccion


def periodos_anteriores(contexto):
    contexto.validar_planificacion()
    return consultar(
        """SELECT p.id_periodo, p.nombre_periodo, actual.nombre_periodo AS destino
           FROM periodos_academicos p JOIN periodos_academicos actual ON actual.id_periodo=%s
           WHERE p.fecha_inicio < actual.fecha_inicio AND EXISTS (
               SELECT 1 FROM secciones s JOIN semestres n USING(id_semestre)
               WHERE s.id_periodo=p.id_periodo AND n.id_carrera=%s)
           ORDER BY p.fecha_inicio DESC, p.nombre_periodo""", (contexto.periodo, contexto.carrera))


def sugerencias_aulas(contexto, origen, cursor=None):
    """Sigue el mismo D al avanzar un semestre. Primero y segundo rotan."""
    contexto.validar_planificacion()
    sql = f"""WITH uso AS (
        SELECT c.id_seccion, c.id_espacio,
               ROW_NUMBER() OVER (PARTITION BY c.id_seccion ORDER BY COUNT(*) DESC, c.id_espacio) AS orden
        FROM celdas_horario c JOIN espacios e USING(id_espacio)
        WHERE c.id_horario_maestro = (
            SELECT MAX(id_horario_maestro) FROM horarios_maestros
            WHERE id_carrera=%s AND id_periodo=%s AND estado='Publicado')
          AND c.terreno=0 AND TRIM(e.tipo_espacio)='Aula'
        GROUP BY c.id_seccion, c.id_espacio
    )
    SELECT d.id_seccion, d.codigo_grupo AS destino, s.codigo_grupo AS origen,
           d.id_espacio AS actual, a.nombre_ubicacion AS nombre_actual,
           e.id_espacio AS sugerida, e.nombre_ubicacion AS nombre_aula,
           s.id_espacio IS NULL AS inferida
    FROM secciones d JOIN semestres n ON n.id_semestre=d.id_semestre
    JOIN semestres m ON m.id_carrera=n.id_carrera AND m.numero_semestre=n.numero_semestre-1
    JOIN secciones s ON s.id_semestre=m.id_semestre AND s.identificador=d.identificador
        AND s.id_turno=d.id_turno AND s.id_periodo=%s
    JOIN periodos_academicos p ON p.id_periodo=s.id_periodo
    JOIN periodos_academicos q ON q.id_periodo=d.id_periodo AND p.fecha_inicio<q.fecha_inicio
    JOIN estatus_secciones es ON es.id_estatus_seccion=s.id_estatus_seccion AND es.estatus='Activo'
    JOIN estatus_secciones ed ON ed.id_estatus_seccion=d.id_estatus_seccion AND ed.estatus='Activo'
    LEFT JOIN uso u ON u.id_seccion=s.id_seccion AND u.orden=1
    JOIN espacios e ON e.id_espacio=COALESCE(s.id_espacio,u.id_espacio)
    LEFT JOIN espacios a ON a.id_espacio=d.id_espacio
    WHERE n.id_carrera=%s AND d.id_periodo=%s AND m.numero_semestre>=3
      AND TRIM(e.tipo_espacio)='Aula' AND NOT (d.id_espacio <=> e.id_espacio)
      AND e.id_espacio IN (SELECT id_espacio {ASIGNADOS})
    ORDER BY n.numero_semestre DESC, LENGTH(d.identificador), d.identificador"""
    clave = contexto.carrera, contexto.periodo
    params = (contexto.carrera, origen, origen, *clave, *clave)
    if cursor is None:
        return consultar(sql, params)
    cursor.execute(sql + " FOR UPDATE", params)
    return cursor.fetchall()


def aplicar_sugerencias(contexto, origen, elegidas):
    if not elegidas:
        raise ValueError("Selecciona al menos una sugerencia de aula.")
    with transaccion() as cursor:
        vigentes = {f["id_seccion"]: f for f in sugerencias_aulas(contexto, origen, cursor)}
        for fila in elegidas:
            pk = fila["id_seccion"]
            if vigentes.get(pk) != fila:
                raise ValueError("Las aulas o secciones cambiaron. Vuelve a consultar las sugerencias.")
            exigir_espacio(cursor, contexto, fila["sugerida"])
            cursor.execute("""UPDATE secciones SET id_espacio=%s
                              WHERE id_seccion=%s AND id_periodo=%s AND id_espacio <=> %s""",
                           (fila["sugerida"], pk, contexto.periodo, fila["actual"]))
            if cursor.rowcount != 1:
                raise ValueError("La sección cambió. Vuelve a consultar las sugerencias.")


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
