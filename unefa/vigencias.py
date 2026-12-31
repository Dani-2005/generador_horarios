"""Lectura de horarios por fecha. Las celdas originales permanecen inmutables."""
from collections import Counter
from datetime import date, timedelta

from unefa.asignacion_aulas import AULA_FIJA
from unefa.conexion import consultar


def filas(cursor, sql, args):
    if cursor is None:
        return consultar(sql, args)
    cursor.execute(sql, args)
    return cursor.fetchall()


def limites(contexto, cursor=None):
    periodo = filas(cursor, "SELECT fecha_inicio,fecha_fin FROM periodos_academicos WHERE id_periodo=%s",
                    (contexto.periodo,))
    if not periodo:
        raise ValueError("Selecciona un período académico vigente en el catálogo.")
    return periodo[0]["fecha_inicio"], periodo[0]["fecha_fin"]


def fecha_inicial(contexto):
    inicio, fin = limites(contexto)
    return min(max(date.today(), inicio), fin)


def cortes(contexto, inicio, fin, cursor=None):
    """Cada tramo tiene los mismos docentes, reservas y cargas semanales."""
    fechas = {inicio}
    for v in filas(cursor, """SELECT fecha_efectiva,fecha_fin FROM variaciones_docentes
                              WHERE id_periodo=%s AND estado='Aprobada' AND id_horario_maestro IS NOT NULL
                                AND fecha_efectiva<=%s AND (fecha_fin IS NULL OR fecha_fin>=%s)""",
                   (contexto.periodo, fin, inicio)):
        if v["fecha_efectiva"] > inicio:
            fechas.add(v["fecha_efectiva"])
        if v["fecha_fin"] and v["fecha_fin"] < fin:
            fechas.add(v["fecha_fin"] + timedelta(days=1))
    return sorted(fechas)


def bloques(contexto, fecha, version=None, cursor=None, externas=False):
    """Una versión de la carrera seleccionada o las últimas publicaciones del período."""
    if version is not None:
        filtro = "h.id_horario_maestro=%s AND h.id_carrera=%s"
        args = (version, contexto.carrera)
    else:
        filtro = """h.id_horario_maestro IN (SELECT MAX(id_horario_maestro) FROM horarios_maestros
                    WHERE id_periodo=%s AND estado='Publicado' GROUP BY id_carrera)"""
        args = (contexto.periodo,)
        if externas:
            filtro += " AND h.id_carrera<>%s"
            args += (contexto.carrera,)
    return filas(cursor, f"""
        WITH cambios AS (
            SELECT vb.*,ROW_NUMBER() OVER(PARTITION BY vb.id_celda ORDER BY v.id_variacion DESC) AS prioridad
            FROM variacion_bloques vb JOIN variaciones_docentes v USING(id_variacion)
            WHERE v.estado='Aprobada' AND v.id_periodo=%s AND v.fecha_efectiva<=%s
              AND (v.fecha_fin IS NULL OR v.fecha_fin>=%s)
        ), efectivas AS (
            SELECT c.id_celda,c.id_horario_maestro,h.id_carrera,c.id_seccion,c.id_materia,c.terreno,
                   IF(v.id_celda IS NULL,c.id_docente,v.id_docente) AS id_docente,
                   COALESCE(v.id_dia,c.id_dia) AS id_dia,COALESCE(v.id_bloque,c.id_bloque) AS id_bloque,
                   COALESCE(v.id_espacio,c.id_espacio) AS id_espacio,v.id_variacion
            FROM celdas_horario c JOIN horarios_maestros h USING(id_horario_maestro)
            LEFT JOIN cambios v ON v.id_celda=c.id_celda AND v.prioridad=1
            WHERE h.id_periodo=%s AND {filtro}
        )
        SELECT c.*, solo.id_celda IS NULL AS presencial,sc.codigo_grupo,s.numero_semestre,
               m.nombre_asignatura,m.horas_semanales,m.requiere_laboratorio,
               COALESCE(d.cedula,'') AS cedula,IF(c.id_docente IS NULL,'Pendiente de docente',
               CONCAT_WS(' ',d.primer_nombre,d.primer_apellido)) AS docente,
               CONCAT_WS(' ',d.primer_nombre,NULLIF(d.segundo_nombre,''),d.primer_apellido,
                         NULLIF(d.segundo_apellido,'')) AS docente_completo,
               IF(c.terreno,'Patio',e.codigo_aula) AS codigo_aula,
               IF(c.terreno,'Patio',e.nombre_ubicacion) AS nombre_ubicacion,
               e.planta,COALESCE(e.tipo_espacio,'') AS tipo_espacio,ds.nombre_dia,
               b.hora_inicio,b.hora_fin,a.id_espacio AS id_aula_obligatoria
        FROM efectivas c
        LEFT JOIN bloques_solo_siceu solo ON solo.id_celda=c.id_celda
        JOIN secciones sc ON sc.id_seccion=c.id_seccion JOIN semestres s ON s.id_semestre=sc.id_semestre
        JOIN materias m ON m.id_materia=c.id_materia
        LEFT JOIN materia_seccion ms ON ms.id_materia=c.id_materia AND ms.id_seccion=c.id_seccion
        {AULA_FIJA}
        LEFT JOIN docentes d ON d.id_docente=c.id_docente
        LEFT JOIN espacios e ON e.id_espacio=c.id_espacio JOIN dias_semana ds ON ds.id_dia=c.id_dia
        JOIN bloques_horas b ON b.id_bloque=c.id_bloque
        ORDER BY ds.id_dia,b.hora_inicio,sc.codigo_grupo""",
        (contexto.periodo, fecha, fecha, contexto.periodo, *args))


def externos(contexto, cursor=None):
    # Una nueva versión semanal debe ser compatible con todos los tramos del período.
    # Reserva la unión de los cruces y cuenta la carga máxima simultánea, sin sumarlos.
    inicio, fin = limites(contexto, cursor)
    reservas = {}
    maxima = Counter()
    comunes = None
    for fecha in cortes(contexto, inicio, fin, cursor):
        tramo = bloques(contexto, fecha, cursor=cursor, externas=True)
        maxima |= carga_externa(tramo)
        terreno = {(f["id_docente"], f["id_dia"], f["id_bloque"]) for f in tramo if f.get("terreno")}
        comunes = terreno if comunes is None else comunes & terreno
        for f in tramo:
            reservas[f["id_celda"], f["id_docente"], f["id_espacio"], f["id_dia"], f["id_bloque"]] = f
    for f in reservas.values():
        f["carga_externa"] = maxima[f["id_docente"]]
        f["terreno_fijo"] = (f["id_docente"], f["id_dia"], f["id_bloque"]) in comunes
    return list(reservas.values())


def carga_externa(ocupadas):
    carga = Counter(f["id_docente"] for f in ocupadas if f["id_docente"] is not None and not f.get("terreno"))
    carga.update(d for d, _, _ in {(f["id_docente"], f["id_dia"], f["id_bloque"])
                                  for f in ocupadas if f.get("terreno") and f["id_docente"] is not None})
    for f in ocupadas:
        if "carga_externa" in f and f["id_docente"] is not None:
            carga[f["id_docente"]] = f["carga_externa"]
    return carga
