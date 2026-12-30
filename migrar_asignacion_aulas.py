"""Importación única para instalaciones anteriores a la asignación de aulas."""
import json
from pathlib import Path

from unefa.conexion import transaccion
from unefa.asignacion_aulas import ACTIVOS


def migrar():
    base = Path(__file__).resolve().parent
    esquema = (base / "base_de_datos/sistema_horarios_unefa.sql").read_text(encoding="utf8")
    inicio = esquema.index("CREATE TABLE IF NOT EXISTS espacios_carrera_periodo")
    with transaccion() as cursor:
        cursor.execute("SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='espacios_carrera_periodo'")
        if cursor.fetchone():
            return
        cursor.execute("SELECT id_espacio " + ACTIVOS)
        activos = {r["id_espacio"] for r in cursor.fetchall()}
        cursor.execute("""SELECT DISTINCT n.id_carrera, s.id_periodo FROM secciones s
                          JOIN semestres n USING(id_semestre) WHERE s.id_periodo IS NOT NULL""")
        registros = []
        for f in cursor.fetchall():
            c, p = f["id_carrera"], f["id_periodo"]
            ruta = base / ".preferencias" / f"espacios-{c}-{p}.json"
            ids = activos
            if ruta.exists():
                ids = activos.intersection(json.loads(ruta.read_text(encoding="utf8")))
            registros.extend((c, p, pk) for pk in sorted(ids))
        cursor.execute(esquema[inicio:esquema.index(";", inicio)])
        if registros:
            cursor.executemany("INSERT INTO espacios_carrera_periodo VALUES (%s,%s,%s)", registros)


if __name__ == "__main__":
    migrar()
