"""Retira el requisito de aprobación del procedimiento que valida las celdas."""

from unefa.conexion import conectar


def migrar():
    with conectar() as db, db.cursor(dictionary=True, buffered=True) as cursor:
        cursor.execute("SHOW CREATE PROCEDURE sp_validar_bloque_semanal")
        fila = cursor.fetchone()
        original = fila["Create Procedure"]
        if "aprobado_desarrollo_docente" not in original:
            return False
        nuevo = original.replace(" AND d.aprobado_desarrollo_docente = 1", "").replace(
            "no está activo o no fue aprobado por Desarrollo Docente.", "no está activo.")
        if "aprobado_desarrollo_docente" in nuevo or "e.estatus = 'Activo'" not in nuevo:
            raise ValueError("La definición instalada requiere revisión manual.")

        # MySQL elimina los permisos específicos de la rutina al reemplazarla.
        cursor.execute("""SELECT QUOTE(User) AS usuario, QUOTE(Host) AS servidor, Proc_priv AS permisos
                          FROM mysql.procs_priv WHERE Db=DATABASE() AND Routine_type='PROCEDURE'
                          AND Routine_name='sp_validar_bloque_semanal'""")
        permisos = cursor.fetchall()
        cursor.execute("SET SESSION sql_mode=%s", (fila["sql_mode"],))
        cursor.execute("DROP PROCEDURE sp_validar_bloque_semanal")
        try:
            cursor.execute(nuevo)
        except Exception:
            cursor.execute(original)
            raise
        finally:
            for fila in permisos:
                privilegios = fila["permisos"]
                acciones = ", ".join(p for p in ("Execute", "Alter Routine") if p in privilegios)
                opcion = " WITH GRANT OPTION" if "Grant" in privilegios else ""
                cursor.execute(f"GRANT {acciones or 'USAGE'} ON PROCEDURE sp_validar_bloque_semanal "
                               f"TO {fila['usuario']}@{fila['servidor']}{opcion}")
        return True


if __name__ == "__main__":
    print("Validación actualizada." if migrar() else "La validación ya estaba actualizada.")
