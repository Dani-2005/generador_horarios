"""Lectura y guardado de versiones del horario UNEFA."""

from unefa.asignacion_aulas import AULA_FIJA, ASIGNADOS
from unefa.conexion import consultar, transaccion
from unefa.vigencias import bloques, carga_externa, externos, fecha_inicial
from unefa.distribucion import rotular_defensa, verificar_continuidad, verificar_jornadas
from unefa.vistas.planificacion import seccion_del_periodo


def estado_visible(estado):
    """Conserva el estado interno de las versiones editables en MySQL."""
    return "Guardado" if estado == "Borrador" else estado


def versiones(contexto, publicadas=False):
    filtro = "AND h.estado = 'Publicado'" if publicadas else ""
    return consultar(
        f"""SELECT h.id_horario_maestro, h.descripcion_version, h.estado, c.nombre_carrera, p.nombre_periodo
            FROM horarios_maestros h JOIN carreras c USING(id_carrera)
            JOIN periodos_academicos p USING(id_periodo)
            WHERE h.id_carrera = %s AND h.id_periodo = %s {filtro}
            ORDER BY id_horario_maestro DESC""", (contexto.carrera, contexto.periodo),
    )


def celdas(contexto, version, fecha=None, original=False):
    contexto.validar_planificacion()
    if version is None:
        return []
    filas = bloques(contexto, None if original else fecha or fecha_inicial(contexto), version)
    rotular_defensa(filas)
    return filas


def guardar_presencialidad(contexto, version, cambios):
    """Guarda únicamente los bloques modificados del borrador de la coordinación."""
    contexto.validar_planificacion()
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute("""SELECT id_horario_maestro FROM horarios_maestros
                          WHERE id_horario_maestro=%s AND id_carrera=%s AND id_periodo=%s
                            AND estado='Borrador' FOR UPDATE""", (version, contexto.carrera, contexto.periodo))
        if not cursor.fetchone():
            raise ValueError("Selecciona un horario guardado de tu carrera y período.")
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
        if any(f["id_docente"] in restringidos and f["id_espacio"] not in planta_baja
               for f in filas if not f.get("terreno")):
            raise ValueError("El docente requiere un espacio en planta baja. Selecciona un aula con ubicación 1-XX.")


def _verificar_otros_horarios(cursor, contexto, filas):
    verificar_continuidad(filas)
    verificar_jornadas(filas)
    cursor.execute("SELECT id_espacio " + ASIGNADOS + " FOR SHARE", (contexto.carrera, contexto.periodo))
    permitidos = {r["id_espacio"] for r in cursor.fetchall()}
    if any(not f.get("terreno") and f["id_espacio"] not in permitidos for f in filas):
        raise ValueError("El horario contiene espacios sin asignar a esta carrera en este período.")
    cursor.execute(
        f"""SELECT ms.id_seccion, ms.id_materia, a.id_espacio AS id_aula_obligatoria
           FROM materia_seccion ms JOIN secciones s USING (id_seccion)
           JOIN semestres n USING (id_semestre)
           {AULA_FIJA}
           WHERE n.id_carrera=%s AND s.id_periodo=%s AND a.id_espacio IS NOT NULL FOR SHARE""",
        (contexto.carrera, contexto.periodo),
    )
    fijas = {(f["id_seccion"], f["id_materia"]): f["id_aula_obligatoria"] for f in cursor.fetchall()}
    for f in filas:
        fija = fijas.get((f["id_seccion"], f["id_materia"]))
        if fija is not None and not f.get("terreno") and fija != f["id_espacio"]:
            raise ValueError("El salón no coincide con el obligatorio. Revisa Asignación de materias.")
    ocupadas = externos(contexto, cursor)
    carga = carga_externa(ocupadas)
    contados = {(f["id_docente"], f["id_dia"], f["id_bloque"]) for f in ocupadas if f.get("terreno_fijo")}
    for fila in filas:
        clave = fila["id_docente"], fila["id_dia"], fila["id_bloque"]
        if clave not in contados:
            carga[fila["id_docente"]] += 1
            contados.add(clave)
        for otra in ocupadas:
            if fila["id_dia"] != otra["id_dia"]:
                continue
            if fila.get("terreno") and otra.get("terreno") and fila["id_bloque"] == otra["id_bloque"]:
                continue
            comparten = (fila["id_docente"] == otra["id_docente"] or fila["id_espacio"] == otra["id_espacio"])
            if comparten and se_solapan(fila["hora_inicio"], fila["hora_fin"], otra["hora_inicio"], otra["hora_fin"]):
                raise ValueError("Un docente o espacio ya está ocupado en otra carrera para este período.")
    if not filas:
        raise ValueError("El horario no contiene celdas.")
    ids = sorted({fila["id_docente"] for fila in filas})
    marcas = ", ".join(["%s"] * len(ids))
    cursor.execute(
        f"""SELECT d.id_docente, LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS horas_maximas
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
               (id_horario_maestro, id_dia, id_bloque, id_seccion, id_materia, id_docente, id_espacio, terreno)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""", [
                (version, f["id_dia"], f["id_bloque"], f["id_seccion"], f["id_materia"],
                 f["id_docente"], f["id_espacio"], bool(f.get("terreno"))) for f in filas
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


def eliminar_version(contexto, version, estado_confirmado):
    """Elimina únicamente la versión confirmada y sus dependencias en cascada."""
    contexto.validar_planificacion()
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        claves = (version, contexto.carrera, contexto.periodo)
        cursor.execute("""SELECT estado FROM horarios_maestros
                          WHERE id_horario_maestro=%s AND id_carrera=%s AND id_periodo=%s
                          FOR UPDATE""", claves)
        fila = cursor.fetchone()
        if not fila or fila["estado"] != estado_confirmado:
            raise ValueError("El horario cambió o ya no está disponible. Vuelve a seleccionarlo.")
        cursor.execute("SELECT 1 FROM variaciones_docentes WHERE id_horario_maestro=%s LIMIT 1",
                       (version,))
        if cursor.fetchone():
            raise ValueError("Este horario tiene sustituciones docentes asociadas. "
                             "Se conserva para mantener su historial.")
        cursor.execute("""DELETE FROM horarios_maestros
                          WHERE id_horario_maestro=%s AND id_carrera=%s AND id_periodo=%s""", claves)
        if cursor.rowcount != 1:
            raise ValueError("No se pudo eliminar la versión seleccionada.")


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
                       SELECT c.id_seccion,c.id_materia,COUNT(*) AS horas,COUNT(DISTINCT c.id_docente) AS docentes
                       FROM celdas_horario c
                       WHERE c.id_horario_maestro=%s GROUP BY c.id_seccion,c.id_materia
                   )
                   SELECT s.codigo_grupo,m.nombre_asignatura FROM secciones s JOIN semestres n USING(id_semestre)
                   JOIN estatus_secciones es USING(id_estatus_seccion)
                   JOIN materias m USING(id_semestre)
                   LEFT JOIN programado p ON p.id_materia=m.id_materia AND p.id_seccion=s.id_seccion
                   WHERE n.id_carrera=%s AND s.id_periodo=%s AND es.estatus='Activo'
                     AND (COALESCE(p.horas,0)<>m.horas_semanales OR p.docentes<>1)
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
                          c.id_seccion, c.id_materia, b.hora_inicio, b.hora_fin, m.nombre_asignatura, c.terreno
                   FROM celdas_horario c JOIN bloques_horas b USING (id_bloque)
                   JOIN materias m USING (id_materia)
                   WHERE c.id_horario_maestro = %s""", (version,),
            )
            filas = cursor.fetchall()
            verificar_accesibilidad(cursor, filas)
            _verificar_otros_horarios(cursor, contexto, filas)
            for f in filas:
                cursor.execute("CALL sp_validar_bloque_semanal(%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                               (version, f["id_dia"], f["id_bloque"], f["id_seccion"],
                                f["id_materia"], f["id_docente"], f["id_espacio"], f["id_celda"], f["terreno"]))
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


FRANJAS_AJUSTE = """SELECT id_bloque, b.hora_inicio, b.hora_fin FROM bloques_horas b
                     JOIN turnos_academicos USING(id_turno)
                     WHERE nombre_turno IN ('Diurno','Vespertino') ORDER BY b.hora_inicio"""


def sesiones_ajustables(filas):
    """La sesión incluye también los bloques ocultos por el filtro de aula o presencialidad."""
    grupos = {}
    for f in filas:
        if not f.get("terreno"):
            clave = f["id_seccion"], f["id_materia"], f["id_dia"]
            grupos.setdefault(clave, []).append(f)
    return [sorted(grupo, key=lambda f: f["hora_inicio"]) for grupo in grupos.values()]


def tramos_destino(franjas, cantidad):
    for i in range(len(franjas) - cantidad + 1):
        tramo = franjas[i:i + cantidad]
        if all(a["hora_fin"] == b["hora_inicio"] for a, b in zip(tramo, tramo[1:])):
            yield tramo


def preparar_ajuste(filas, sesion, tramo, dia, espacio):
    ids = {f["id_celda"] for f in sesion}
    otras = [f for f in filas if f["id_celda"] not in ids and f["id_dia"] == dia]
    nueva = []
    for origen, destino in zip(sesion, tramo, strict=True):
        f = dict(origen, **destino, id_dia=dia)
        if espacio is not None:
            f["id_espacio"] = espacio
        for otra in otras:
            if not se_solapan(f["hora_inicio"], f["hora_fin"], otra["hora_inicio"], otra["hora_fin"]):
                continue
            for campo, recurso in (("id_seccion", "La sección"), ("id_docente", "El docente"),
                                   ("id_espacio", "El aula")):
                if f[campo] == otra[campo]:
                    raise ValueError(f"{recurso} ya tiene clase en ese horario. Elige otro destino.")
        nueva.append(f)
    # Al desplazar hacia adelante, libera primero el último bloque para evitar
    # colisiones temporales con las claves únicas de la propia sesión en MySQL.
    if dia == sesion[0]["id_dia"] and tramo[0]["hora_inicio"] > sesion[0]["hora_inicio"]:
        nueva.reverse()
    return nueva


def mover_bloque(contexto, version, celda, dia, bloque, espacio, *, origen=None):
    """Mueve la sesión completa, conservando los identificadores de cada bloque."""
    contexto.validar_planificacion()
    if dia is None or bloque is None:
        raise ValueError("Selecciona el día y el horario de destino.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, contexto)
        cursor.execute("""SELECT c.*, b.hora_inicio, b.hora_fin, m.nombre_asignatura,
                                 m.reparto_bloques
                          FROM celdas_horario c JOIN horarios_maestros h USING(id_horario_maestro)
                          JOIN bloques_horas b USING(id_bloque) JOIN materias m USING(id_materia)
                          WHERE h.id_horario_maestro=%s AND h.id_carrera=%s AND h.id_periodo=%s
                          AND h.estado='Borrador' FOR UPDATE""", (version, contexto.carrera, contexto.periodo))
        filas = cursor.fetchall()
        sesion = next((grupo for grupo in sesiones_ajustables(filas)
                       if any(f["id_celda"] == celda for f in grupo)), None)
        if not sesion:
            raise ValueError("Selecciona una clase editable de un horario guardado. Terreno se mantiene en el patio.")
        if origen is not None and firma_sesion(sesion) != origen:
            raise ValueError("La clase cambió. Vuelve a abrir el horario antes de ajustarla.")
        cursor.execute(FRANJAS_AJUSTE)
        tramo = next((t for t in tramos_destino(cursor.fetchall(), len(sesion))
                      if t[0]["id_bloque"] == bloque), None)
        if not tramo:
            raise ValueError(f"Selecciona un horario con {len(sesion)} bloques consecutivos.")
        cambios = preparar_ajuste(filas, sesion, tramo, dia, espacio)
        verificar_accesibilidad(cursor, cambios)
        por_id = {f["id_celda"]: f for f in cambios}
        resultado = [por_id.get(f["id_celda"], f) for f in filas]
        materia = [f for f in resultado if f["id_seccion"] == sesion[0]["id_seccion"]
                   and f["id_materia"] == sesion[0]["id_materia"]]
        if sesion[0]["reparto_bloques"] and sum(f["id_dia"] == dia for f in materia) > len(sesion):
            raise ValueError("Ese día ya tiene una sesión de la materia. Respeta el reparto de horas indicado.")
        _verificar_otros_horarios(cursor, contexto, resultado)
        for f in cambios:
            cursor.execute("""UPDATE celdas_horario SET id_dia=%s,id_bloque=%s,id_espacio=%s WHERE id_celda=%s""",
                           (dia, f["id_bloque"], f["id_espacio"], f["id_celda"]))


def firma_sesion(sesion):
    return [(f["id_celda"], f["id_dia"], f["id_bloque"], f["id_espacio"], f["id_docente"]) for f in sesion]
