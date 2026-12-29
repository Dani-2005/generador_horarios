"""Lectura y guardado de versiones del horario UNEFA."""

from unefa.conexion import consultar, transaccion
from unefa.vigencias import bloques, carga_externa, externos, fecha_inicial
from unefa.distribucion import verificar_continuidad
from unefa.vistas.planificacion import seccion_del_periodo


def versiones(contexto, publicadas=False):
    filtro = "AND estado = 'Publicado'" if publicadas else ""
    return consultar(
        f"""SELECT id_horario_maestro, descripcion_version, estado
            FROM horarios_maestros WHERE id_carrera = %s AND id_periodo = %s {filtro}
            ORDER BY id_horario_maestro DESC""", (contexto.carrera, contexto.periodo),
    )


def celdas(contexto, version, fecha=None, original=False):
    contexto.validar_planificacion()
    if version is None:
        return []
    return bloques(contexto, None if original else fecha or fecha_inicial(contexto), version)


def guardar_presencialidad(contexto, version, cambios):
    """Guarda únicamente los bloques modificados del borrador de la coordinación."""
    contexto.validar_planificacion()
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


def se_solapan(inicio, fin, otro_inicio, otro_fin):
    return inicio < otro_fin and otro_inicio < fin


def _bloquear_periodo(cursor, contexto):
    cursor.execute("SELECT GET_LOCK(%s, 8) AS obtenido", (f"unefa:horarios:{contexto.periodo}",))
    if cursor.fetchone()["obtenido"] != 1:
        raise ValueError("Hay otro guardado de horarios en curso. Intenta de nuevo.")


def verificar_accesibilidad(cursor, filas):
    """Comprueba la planta actual incluso si el catálogo cambió tras generar."""
    docentes = sorted({f["id_docente"] for f in filas})
    if not docentes:
        return
    marcas = ", ".join(["%s"] * len(docentes))
    cursor.execute(f"""SELECT id_docente FROM docentes WHERE id_docente IN ({marcas})
                       AND requiere_planta_baja=1 FOR SHARE""", tuple(docentes))
    restringidos = {d["id_docente"] for d in cursor.fetchall()}
    if restringidos:
        cursor.execute("SELECT id_espacio FROM espacios WHERE planta=1 FOR SHARE")
        planta_baja = {a["id_espacio"] for a in cursor.fetchall()}
        if any(f["id_docente"] in restringidos and f["id_espacio"] not in planta_baja for f in filas):
            raise ValueError("El docente requiere un espacio en planta baja. Selecciona un aula con ubicación 1-XX.")


def _verificar_otros_horarios(cursor, contexto, filas):
    from unefa.vistas.restricciones import reglas_modelo
    verificar_continuidad(filas)
    cursor.execute(
        """SELECT ms.id_seccion, ms.id_materia, ms.id_aula_obligatoria
           FROM materia_seccion ms JOIN secciones s USING (id_seccion)
           JOIN semestres n USING (id_semestre)
           WHERE n.id_carrera=%s AND s.id_periodo=%s AND ms.id_aula_obligatoria IS NOT NULL FOR SHARE""",
        (contexto.carrera, contexto.periodo),
    )
    fijas = {(f["id_seccion"], f["id_materia"]): f["id_aula_obligatoria"] for f in cursor.fetchall()}
    for f in filas:
        fija = fijas.get((f["id_seccion"], f["id_materia"]))
        if fija is not None and fija != f["id_espacio"]:
            raise ValueError("El salón no coincide con el obligatorio. Revisa Asignación de materias.")
    ocupadas = externos(contexto, cursor)
    carga = carga_externa(ocupadas)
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
    contexto.validar_planificacion()
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        verificar_accesibilidad(cursor, filas)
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
    contexto.validar_planificacion()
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
            verificar_accesibilidad(cursor, filas)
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
    contexto.validar_planificacion()
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute("""SELECT c.*, e.tipo_espacio FROM celdas_horario c
                          JOIN horarios_maestros h USING (id_horario_maestro)
                          JOIN espacios e USING (id_espacio)
                          WHERE c.id_celda=%s AND h.id_horario_maestro=%s AND h.id_carrera=%s
                          AND h.id_periodo=%s AND h.estado='Borrador' FOR UPDATE""",
                       (celda,version,contexto.carrera,contexto.periodo))
        actual = cursor.fetchone()
        if not actual:
            raise ValueError("Solo puedes ajustar bloques de un borrador de tu carrera y período.")
        verificar_accesibilidad(cursor, [{"id_docente": actual["id_docente"], "id_espacio": espacio}])
        cursor.execute("""SELECT b.hora_inicio,b.hora_fin,e.tipo_espacio FROM bloques_horas b
                          JOIN turnos_academicos t USING (id_turno)
                          CROSS JOIN espacios e JOIN estatus_espacios ee USING (id_estatus_espacio)
                          WHERE b.id_bloque=%s AND t.nombre_turno IN ('Diurno','Vespertino')
                            AND e.id_espacio=%s AND ee.estatus='Activo'
                            AND e.tipo_espacio NOT IN ('Ambiente','Referencia SICEU')""",
                       (bloque,espacio))
        nuevo = cursor.fetchone()
        if not nuevo or ("laboratorio" in actual["tipo_espacio"].lower() and "laboratorio" not in nuevo["tipo_espacio"].lower()):
            raise ValueError("Selecciona un bloque de mañana o tarde y un espacio compatible con la clase.")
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
