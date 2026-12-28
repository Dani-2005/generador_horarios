"""Lectura y guardado de versiones del horario UNEFA."""

from collections import Counter

from unefa.conexion import consultar, transaccion
from unefa.vistas.planificacion import seccion_del_periodo


def versiones(contexto, publicadas=False):
    filtro = "AND estado = 'Publicado'" if publicadas else ""
    return consultar(
        f"""SELECT id_horario_maestro, descripcion_version, estado
            FROM horarios_maestros WHERE id_carrera = %s AND id_periodo = %s {filtro}
            ORDER BY id_horario_maestro DESC""", (contexto.carrera, contexto.periodo),
    )


def celdas(contexto, version):
    return consultar(
        """SELECT c.id_celda, solo.id_celda IS NULL AS presencial,
                  sc.id_seccion, sc.codigo_grupo, s.numero_semestre,
                  m.id_materia, m.nombre_asignatura, m.horas_semanales,
                  d.id_docente, d.cedula, CONCAT_WS(' ', d.primer_nombre, d.primer_apellido) AS docente,
                  e.id_espacio, e.codigo_aula, e.tipo_espacio, ds.id_dia, ds.nombre_dia,
                  b.id_bloque, b.hora_inicio, b.hora_fin
           FROM celdas_horario c JOIN horarios_maestros hm USING (id_horario_maestro)
           LEFT JOIN bloques_solo_siceu solo ON solo.id_celda = c.id_celda
           JOIN secciones sc USING (id_seccion) JOIN semestres s USING (id_semestre)
           JOIN materias m USING (id_materia) JOIN docentes d USING (id_docente)
           JOIN espacios e ON e.id_espacio = c.id_espacio JOIN dias_semana ds USING (id_dia)
           JOIN bloques_horas b USING (id_bloque)
           WHERE hm.id_horario_maestro = %s AND hm.id_carrera = %s AND hm.id_periodo = %s
           ORDER BY ds.id_dia, b.hora_inicio, sc.codigo_grupo""",
        (version, contexto.carrera, contexto.periodo),
    )


def guardar_presencialidad(contexto, version, cambios):
    """Guarda únicamente los bloques modificados del borrador de la coordinación."""
    if contexto.usuario.administrador:
        raise ValueError("La selección de horas presenciales corresponde al coordinador.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute("""SELECT id_horario_maestro FROM horarios_maestros
                          WHERE id_horario_maestro=%s AND id_carrera=%s AND id_periodo=%s
                            AND estado='Borrador' FOR UPDATE""", (version, contexto.carrera, contexto.periodo))
        if not cursor.fetchone():
            raise ValueError("Selecciona un borrador de tu carrera y período.")
        cursor.execute("SELECT id_celda FROM celdas_horario WHERE id_horario_maestro=%s FOR UPDATE", (version,))
        ids = {fila["id_celda"] for fila in cursor.fetchall()}
        if not ids.issuperset(cambios):
            raise ValueError("Un bloque ya no pertenece a esta versión. Vuelve a abrir el horario.")
        presenciales = [(pk,) for pk, presencial in cambios.items() if presencial]
        oficiales = [(pk,) for pk, presencial in cambios.items() if not presencial]
        if presenciales:
            cursor.executemany("DELETE FROM bloques_solo_siceu WHERE id_celda=%s", presenciales)
        if oficiales:
            cursor.executemany("""INSERT INTO bloques_solo_siceu (id_celda) VALUES (%s)
                                  ON DUPLICATE KEY UPDATE id_celda=bloques_solo_siceu.id_celda""", oficiales)


EXTERNOS_SQL = """
    SELECT c.id_docente, c.id_espacio, c.id_dia, b.hora_inicio, b.hora_fin
    FROM celdas_horario c JOIN bloques_horas b USING (id_bloque)
    JOIN (
        SELECT MAX(id_horario_maestro) AS id_horario_maestro
        FROM horarios_maestros
        WHERE id_periodo = %s AND id_carrera <> %s AND estado = 'Publicado'
        GROUP BY id_carrera
    ) hm USING (id_horario_maestro)
"""


def externos(contexto):
    return consultar(EXTERNOS_SQL, (contexto.periodo, contexto.carrera))


def se_solapan(inicio, fin, otro_inicio, otro_fin):
    return inicio < otro_fin and otro_inicio < fin


def _bloquear_periodo(cursor, contexto):
    cursor.execute("SELECT GET_LOCK(%s, 8) AS obtenido", (f"unefa:horarios:{contexto.periodo}",))
    if cursor.fetchone()["obtenido"] != 1:
        raise ValueError("Hay otro guardado de horarios en curso. Intenta de nuevo.")


def _verificar_otros_horarios(cursor, contexto, filas):
    from unefa.vistas.restricciones import reglas_modelo
    cursor.execute(EXTERNOS_SQL, (contexto.periodo, contexto.carrera))
    ocupadas = cursor.fetchall()
    carga = Counter(fila["id_docente"] for fila in ocupadas)
    for fila in filas:
        carga[fila["id_docente"]] += 1
        for otra in ocupadas:
            if fila["id_dia"] != otra["id_dia"]:
                continue
            comparten = (fila["id_docente"] == otra["id_docente"] or fila["id_espacio"] == otra["id_espacio"])
            if comparten and se_solapan(fila["hora_inicio"], fila["hora_fin"], otra["hora_inicio"], otra["hora_fin"]):
                raise ValueError("Un docente o espacio ya está ocupado en otra carrera para este período.")
    if not filas:
        raise ValueError("El horario no contiene celdas.")
    ids = sorted({fila["id_docente"] for fila in filas})
    marcas = ", ".join(["%s"] * len(ids))
    cursor.execute(
        f"""SELECT d.id_docente, LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,t.horas_maximas)) AS horas_maximas
            FROM docentes d JOIN tipos_dedicacion t USING (id_dedicacion)
            LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
            WHERE d.id_docente IN ({marcas})""", (contexto.periodo, *ids),
    )
    if any(carga[f["id_docente"]] > f["horas_maximas"] for f in cursor.fetchall()):
        raise ValueError("La carga conjunta de un docente supera su límite lectivo del período.")
    cursor.execute("SELECT id_docente,id_dia,id_bloque FROM disponibilidad_docentes WHERE id_periodo=%s AND esta_disponible=1",
                   (contexto.periodo,))
    disponibles = {(f["id_docente"],f["id_dia"],f["id_bloque"]) for f in cursor.fetchall()}
    if any((f["id_docente"],f["id_dia"],f["id_bloque"]) not in disponibles for f in filas):
        raise ValueError("Hay bloques sin disponibilidad docente confirmada para este período.")
    for regla in reglas_modelo(contexto):
        if regla["tipo_restriccion"] == "Dura" and any(
            regla["dia"] in (None, f["id_dia"]) and regla["bloque"] in (None, f["id_bloque"])
            and (regla["id_docente"] == f["id_docente"] or regla["id_espacio"] == f["id_espacio"])
            for f in filas
        ):
            raise ValueError("Un bloque del horario coincide con una restricción del período.")


def guardar_version(contexto, nombre, filas, metricas):
    if contexto.usuario.administrador:
        raise ValueError("La generación de horarios corresponde al coordinador de la carrera.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        _verificar_otros_horarios(cursor, contexto, filas)
        for seccion in sorted({f["id_seccion"] for f in filas}):
            seccion_del_periodo(cursor, contexto, seccion)
        cursor.execute(
            """INSERT INTO horarios_maestros (id_carrera, id_periodo, descripcion_version, id_usuario_creador)
               VALUES (%s, %s, %s, %s)""", (contexto.carrera, contexto.periodo, nombre, contexto.usuario.id),
        )
        version = cursor.lastrowid
        cursor.executemany(
            """INSERT INTO celdas_horario
               (id_horario_maestro, id_dia, id_bloque, id_seccion, id_materia, id_docente, id_espacio)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""", [
                (version, f["id_dia"], f["id_bloque"], f["id_seccion"], f["id_materia"],
                 f["id_docente"], f["id_espacio"]) for f in filas
            ],
        )
        cursor.execute(
            """INSERT INTO historico_kpis
               (id_horario_maestro, escenario_elegido, tiempo_procesamiento_seg, estado_solucion_csp,
                restricciones_duras_violadas, restricciones_blandas_cumplidas,
                total_horas_muertas_docentes, porcentaje_eficiencia_infraestructura)
               VALUES (%s, 'A', %s, %s, 0, %s, %s, %s)""",
            (version, *metricas),
        )
        return version


def avanzar_estado(contexto, version):
    if contexto.usuario.administrador:
        raise ValueError("La publicación corresponde al coordinador de la carrera.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute(
            """SELECT estado FROM horarios_maestros
               WHERE id_horario_maestro = %s AND id_carrera = %s AND id_periodo = %s FOR UPDATE""",
            (version, contexto.carrera, contexto.periodo),
        )
        fila = cursor.fetchone()
        siguiente = {"Borrador": "Revisado", "Revisado": "Publicado"}.get(fila["estado"] if fila else None)
        if not siguiente:
            raise ValueError("La versión ya está publicada o no pertenece a la selección actual.")
        if siguiente == "Publicado":
            cursor.execute(
                """WITH programado AS (
                       SELECT c.id_seccion,c.id_materia,COUNT(*) AS horas,COUNT(DISTINCT c.id_docente) AS docentes,
                              SUM(LOWER(e.tipo_espacio) LIKE '%laboratorio%') AS laboratorio
                       FROM celdas_horario c JOIN espacios e USING(id_espacio)
                       WHERE c.id_horario_maestro=%s GROUP BY c.id_seccion,c.id_materia
                   )
                   SELECT s.codigo_grupo,m.nombre_asignatura FROM secciones s JOIN semestres n USING(id_semestre)
                   JOIN estatus_secciones es USING(id_estatus_seccion)
                   JOIN materias m USING(id_semestre)
                   LEFT JOIN materia_seccion ms ON ms.id_materia=m.id_materia AND ms.id_seccion=s.id_seccion
                   LEFT JOIN docencia_compartida dc ON dc.id_ms=ms.id_ms
                   LEFT JOIN programado p ON p.id_materia=m.id_materia AND p.id_seccion=s.id_seccion
                   WHERE n.id_carrera=%s AND s.id_periodo=%s AND es.estatus='Activo'
                     AND (COALESCE(p.horas,0)<>m.horas_semanales OR p.laboratorio<m.horas_laboratorio
                          OR (p.docentes>1 AND dc.id_ms IS NULL))
                   UNION ALL
                   SELECT s.codigo_grupo,m.nombre_asignatura FROM programado p JOIN secciones s USING(id_seccion)
                   JOIN estatus_secciones es USING(id_estatus_seccion) JOIN materias m USING(id_materia)
                   WHERE es.estatus<>'Activo' OR m.id_semestre<>s.id_semestre LIMIT 1""",
                (version,contexto.carrera,contexto.periodo),
            )
            pendiente = cursor.fetchone()
            if pendiente:
                raise ValueError(f"Revisa {pendiente['codigo_grupo']} · {pendiente['nombre_asignatura']}. "
                                 "La versión ya no coincide con la planificación actual.")
            cursor.execute(
                """SELECT c.id_celda, c.id_docente, c.id_espacio, c.id_dia, c.id_bloque,
                          c.id_seccion, c.id_materia, b.hora_inicio, b.hora_fin
                   FROM celdas_horario c JOIN bloques_horas b USING (id_bloque)
                   WHERE c.id_horario_maestro = %s""", (version,),
            )
            filas = cursor.fetchall()
            _verificar_otros_horarios(cursor, contexto, filas)
            for f in filas:
                cursor.execute("CALL sp_validar_celda(%s, %s, %s, %s, %s, %s, %s, %s)",
                               (version, f["id_dia"], f["id_bloque"], f["id_seccion"],
                                f["id_materia"], f["id_docente"], f["id_espacio"], f["id_celda"]))
                while cursor.nextset():
                    if cursor.with_rows:
                        cursor.fetchall()
            cursor.execute(
                """SELECT 1 FROM horarios_maestros
                   WHERE id_carrera = %s AND id_periodo = %s AND estado = 'Publicado'
                     AND id_horario_maestro > %s LIMIT 1""", (contexto.carrera, contexto.periodo, version),
            )
            if cursor.fetchone():
                raise ValueError("Ya existe una versión posterior publicada para la carrera.")
        cursor.execute("UPDATE horarios_maestros SET estado = %s WHERE id_horario_maestro = %s",
                       (siguiente, version))
        return siguiente


def mover_bloque(contexto, version, celda, dia, bloque, espacio):
    """Reubica una clase en su turno conservando materia, sección y docente."""
    if contexto.usuario.administrador:
        raise ValueError("Selecciona una cuenta de coordinación.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute("""SELECT c.*, b.id_turno, e.tipo_espacio FROM celdas_horario c
                          JOIN horarios_maestros h USING (id_horario_maestro)
                          JOIN bloques_horas b USING (id_bloque) JOIN espacios e USING (id_espacio)
                          WHERE c.id_celda=%s AND h.id_horario_maestro=%s AND h.id_carrera=%s
                          AND h.id_periodo=%s AND h.estado='Borrador' FOR UPDATE""",
                       (celda,version,contexto.carrera,contexto.periodo))
        actual = cursor.fetchone()
        if not actual:
            raise ValueError("Solo puedes ajustar bloques de un borrador de tu carrera y período.")
        cursor.execute("""SELECT b.hora_inicio,b.hora_fin,e.tipo_espacio FROM bloques_horas b
                          CROSS JOIN espacios e JOIN estatus_espacios ee USING (id_estatus_espacio)
                          WHERE b.id_bloque=%s AND b.id_turno=%s AND e.id_espacio=%s AND ee.estatus='Activo'
                            AND e.tipo_espacio NOT IN ('Ambiente','Referencia SICEU')""",
                       (bloque,actual["id_turno"],espacio))
        nuevo = cursor.fetchone()
        if not nuevo or ("laboratorio" in actual["tipo_espacio"].lower() and "laboratorio" not in nuevo["tipo_espacio"].lower()):
            raise ValueError("Selecciona un bloque del mismo turno y un espacio compatible con la clase.")
        cursor.execute("""SELECT 1 FROM celdas_horario c JOIN bloques_horas b USING (id_bloque)
                          WHERE id_horario_maestro=%s AND id_celda<>%s AND id_dia=%s
                            AND (id_docente=%s OR id_seccion=%s OR id_espacio=%s)
                            AND b.hora_inicio<%s AND b.hora_fin>%s LIMIT 1""",
                       (version,celda,dia,actual["id_docente"],actual["id_seccion"],espacio,
                        nuevo["hora_fin"],nuevo["hora_inicio"]))
        if cursor.fetchone():
            raise ValueError("Ese bloque ya está ocupado por la sección, el docente o el aula.")
        cursor.execute("""UPDATE celdas_horario SET id_dia=%s,id_bloque=%s,id_espacio=%s WHERE id_celda=%s""",
                       (dia,bloque,espacio,celda))
        cursor.execute("""SELECT c.*,b.hora_inicio,b.hora_fin FROM celdas_horario c JOIN bloques_horas b USING(id_bloque)
                          WHERE c.id_horario_maestro=%s""", (version,))
        _verificar_otros_horarios(cursor, contexto, cursor.fetchall())
