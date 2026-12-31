"""Espacios autorizados para una carrera durante un período."""

from unefa.conexion import consultar, transaccion
from unefa.distribucion import es_defensa

ACTIVOS = """FROM espacios JOIN estatus_espacios USING(id_estatus_espacio)
             WHERE estatus='Activo' AND TRIM(tipo_espacio) NOT IN ('Ambiente','Referencia SICEU')
             AND LOWER(tipo_espacio) NOT LIKE '%laboratorio%'"""
ASIGNADOS = ACTIVOS + """ AND id_espacio IN (SELECT id_espacio FROM espacios_carrera_periodo
                                            WHERE id_carrera=%s AND id_periodo=%s)"""


# Las asignaciones antiguas a laboratorios equivalen a Automático.
AULA_FIJA = """LEFT JOIN espacios a ON a.id_espacio=ms.id_aula_obligatoria
               AND LOWER(a.tipo_espacio) NOT LIKE '%laboratorio%'"""


def catalogo():
    return consultar("SELECT id_espacio, nombre_ubicacion, codigo_aula, tipo_espacio, planta "
                     + ACTIVOS + " ORDER BY tipo_espacio, nombre_ubicacion")


def seleccion(carrera, periodo):
    return {f["id_espacio"] for f in consultar(
        "SELECT id_espacio " + ASIGNADOS,
        (carrera, periodo))}


def exigir_admin(contexto):
    if not contexto.usuario.administrador:
        raise ValueError("Solo el superadministrador puede asignar aulas.")
    contexto.validar_planificacion()


def guardar_aulas(contexto, ids, anteriores):
    exigir_admin(contexto)
    clave = contexto.carrera, contexto.periodo
    with transaccion() as cursor:
        cursor.execute("SELECT id_periodo FROM periodos_academicos WHERE id_periodo=%s FOR UPDATE",
                       (contexto.periodo,))
        if not cursor.fetchone():
            raise ValueError("El período ya no existe.")
        cursor.execute("SELECT id_espacio " + ASIGNADOS + " FOR UPDATE", clave)
        if {f["id_espacio"] for f in cursor.fetchall()} != anteriores:
            raise ValueError("La asignación cambió. Vuelve a abrir esta pantalla.")
        cursor.execute("SELECT id_espacio " + ACTIVOS + " FOR SHARE")
        if not ids <= {f["id_espacio"] for f in cursor.fetchall()}:
            raise ValueError("Un espacio dejó de estar disponible. Vuelve a abrir esta pantalla.")
        cursor.execute("DELETE FROM espacios_carrera_periodo WHERE id_carrera=%s AND id_periodo=%s", clave)
        if ids:
            cursor.executemany("INSERT INTO espacios_carrera_periodo (id_carrera,id_periodo,id_espacio) VALUES (%s,%s,%s)",
                               [(*clave, pk) for pk in sorted(ids)])


def exigir_espacio(cursor, contexto, pk):
    if pk is not None:
        cursor.execute("SELECT id_espacio " + ASIGNADOS + " AND id_espacio=%s FOR SHARE",
                       (contexto.carrera, contexto.periodo, pk))
        if not cursor.fetchone():
            raise ValueError("El espacio no está asignado a esta carrera en el período seleccionado.")


def capacidad(filas, espacios):
    bloques = sum(f["horas_semanales"] - (2 if es_defensa(f) else 0) for f in filas)
    return bloques, espacios["total"] * espacios["franjas"]
