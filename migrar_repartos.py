"""Traslada una sola vez los repartos compatibles de las secciones al pénsum."""

from unefa.conexion import transaccion
from unefa.distribucion import leer_reparto


def consolidar(filas):
    repartos = {}
    for fila in filas:
        materia = fila["id_materia"]
        partes = leer_reparto(fila, fila["reparto_bloques"])
        if partes is None:
            raise ValueError(f"Reparto inválido en {fila['nombre_asignatura']}")
        if not partes:
            continue
        previo = repartos.setdefault(materia, partes)
        if sorted(previo) != sorted(partes):
            raise ValueError(f"Hay repartos distintos en {fila['nombre_asignatura']}. Revisa las secciones.")
    return [("+".join(map(str, partes)), materia) for materia, partes in repartos.items()]


def migrar():
    with transaccion() as cursor:
        cursor.execute("SHOW COLUMNS FROM materias LIKE 'reparto_bloques'")
        if cursor.fetchone():
            return 0
        cursor.execute("SHOW COLUMNS FROM materia_seccion LIKE 'reparto_bloques'")
        cambios = []
        if cursor.fetchone():
            cursor.execute("""SELECT DISTINCT m.id_materia, m.nombre_asignatura, m.horas_semanales,
                                     ms.reparto_bloques FROM materias m JOIN materia_seccion ms USING(id_materia)
                              WHERE ms.reparto_bloques IS NOT NULL ORDER BY m.id_materia, ms.reparto_bloques""")
            cambios = consolidar(cursor.fetchall())
        cursor.execute("ALTER TABLE materias ADD COLUMN reparto_bloques VARCHAR(24) NULL")
        if cambios:
            cursor.executemany("UPDATE materias SET reparto_bloques=%s WHERE id_materia=%s", cambios)
        return len(cambios)


if __name__ == "__main__":
    print(f"Repartos trasladados al pénsum: {migrar()}")
