"""Planificación de secciones, asignaciones y disponibilidad por período."""

from dataclasses import dataclass
from tkinter import BooleanVar, messagebox, ttk

from mysql.connector import Error

from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import dialogo, informar_error, opciones


def verificar_migracion():
    filas = consultar(
        """SELECT COUNT(*) AS total FROM information_schema.columns
           WHERE table_schema = DATABASE() AND
             ((column_name = 'id_periodo' AND table_name IN ('secciones', 'restricciones_manuales'))
              OR (column_name = 'planta' AND table_name = 'espacios')
              OR (column_name = 'requiere_planta_baja' AND table_name = 'docentes')
              OR (column_name = 'id_aula_obligatoria' AND table_name = 'materia_seccion')
              OR (column_name = 'id_horario_maestro' AND table_name = 'variaciones_docentes')
              OR (column_name = 'id_celda' AND table_name = 'variacion_bloques')
              OR (column_name = 'id_celda' AND table_name = 'bloques_solo_siceu'))""",
    )
    if filas[0]["total"] != 8:
        raise ValueError("Actualiza la base con base_de_datos/sistema_horarios_unefa.sql para habilitar la planificación.")


def seccion_del_periodo(cursor, contexto, seccion):
    cursor.execute(
        """SELECT s.id_semestre FROM secciones s JOIN semestres n USING (id_semestre)
           WHERE s.id_seccion = %s AND n.id_carrera = %s AND s.id_periodo = %s FOR UPDATE""",
        (seccion, contexto.carrera, contexto.periodo),
    )
    fila = cursor.fetchone()
    if fila is None:
        raise ValueError("La sección no pertenece a la carrera y al período seleccionados.")
    return fila["id_semestre"]


@dataclass(frozen=True)
class CopiaPlanificacion:
    secciones: int
    omitidas: int
    materias: int
    preferencias_omitidas: int
    bloques: int

    def resumen(self):
        return (f"Secciones copiadas: {self.secciones}\n"
                f"Secciones que ya estaban en el destino: {self.omitidas}\n"
                f"Asignaciones de materias copiadas: {self.materias}\n"
                f"Preferencias docentes que requieren revisión: {self.preferencias_omitidas}\n"
                f"Bloques de disponibilidad copiados: {self.bloques}")


def copiar_planificacion(contexto, origen, copiar_disponibilidad=False):
    contexto.validar_planificacion()
    if origen == contexto.periodo:
        raise ValueError("Selecciona un período distinto como origen.")
    if copiar_disponibilidad and origen is None:
        raise ValueError("La planificación anterior sin período no tiene disponibilidad asociada.")
    with transaccion() as cursor:
        cursor.execute("SELECT id_carrera FROM carreras WHERE id_carrera = %s FOR UPDATE", (contexto.carrera,))
        if not cursor.fetchone():
            raise ValueError("La carrera seleccionada ya no existe.")
        cursor.execute(
            """SELECT s.id_seccion, s.codigo_grupo, s.id_semestre, s.identificador,
                      s.id_turno, s.id_estatus_seccion, s.id_espacio
               FROM secciones s JOIN semestres n USING (id_semestre)
               WHERE n.id_carrera = %s AND s.id_periodo <=> %s ORDER BY s.id_seccion""",
            (contexto.carrera, origen),
        )
        secciones = cursor.fetchall()
        if not secciones:
            raise ValueError("No hay secciones de la carrera en la planificación de origen.")
        cursor.execute(
            """SELECT s.codigo_grupo, s.id_semestre, s.identificador
               FROM secciones s JOIN semestres n USING (id_semestre)
               WHERE n.id_carrera = %s AND s.id_periodo = %s""",
            (contexto.carrera, contexto.periodo),
        )
        existentes = cursor.fetchall()
        codigos = {s["codigo_grupo"].casefold() for s in existentes}
        identificadores = {(s["id_semestre"], s["identificador"].casefold()) for s in existentes}
        copiadas = materias = preferencias_omitidas = 0
        for s in secciones:
            codigo = s["codigo_grupo"].casefold()
            identidad = s["id_semestre"], s["identificador"].casefold()
            if codigo in codigos or identidad in identificadores:
                continue
            cursor.execute(
                """INSERT INTO secciones (codigo_grupo, id_semestre, identificador, id_turno,
                                          id_estatus_seccion, id_espacio, id_periodo)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (s["codigo_grupo"], s["id_semestre"], s["identificador"], s["id_turno"],
                 s["id_estatus_seccion"], s["id_espacio"], contexto.periodo),
            )
            destino = cursor.lastrowid
            cursor.execute(
                """SELECT ms.id_materia, ms.id_docente, ms.id_aula_obligatoria,
                          CASE WHEN dc.id_carrera IS NOT NULL AND dm.id_materia IS NOT NULL
                                 AND d.aprobado_desarrollo_docente = 1 AND e.estatus = 'Activo'
                               THEN ms.id_docente END AS docente_vigente
                   FROM materia_seccion ms JOIN materias m USING (id_materia)
                   LEFT JOIN docentes d ON d.id_docente = ms.id_docente
                   LEFT JOIN estatus_docentes e ON e.id_estatus_docente = d.id_estatus_docente
                   LEFT JOIN docentes_carreras dc ON dc.id_docente = d.id_docente AND dc.id_carrera = %s
                   LEFT JOIN docentes_materias dm ON dm.id_docente = d.id_docente AND dm.id_materia = m.id_materia
                   WHERE ms.id_seccion = %s AND m.id_semestre = %s""",
                (contexto.carrera, s["id_seccion"], s["id_semestre"]),
            )
            asignaciones = cursor.fetchall()
            if asignaciones:
                cursor.executemany(
                    """INSERT INTO materia_seccion (id_seccion, id_materia, id_docente, id_aula_obligatoria)
                       VALUES (%s, %s, %s, %s)""",
                    [(destino, a["id_materia"], a["docente_vigente"], a["id_aula_obligatoria"])
                     for a in asignaciones],
                )
                cursor.execute("""INSERT INTO docencia_compartida(id_ms)
                               SELECT nueva.id_ms FROM materia_seccion previa
                               JOIN docencia_compartida compartida ON compartida.id_ms=previa.id_ms
                               JOIN materia_seccion nueva ON nueva.id_materia=previa.id_materia AND nueva.id_seccion=%s
                               WHERE previa.id_seccion=%s""", (destino,s["id_seccion"]))
            copiadas += 1
            materias += len(asignaciones)
            preferencias_omitidas += sum(a["id_docente"] is not None and a["docente_vigente"] is None
                                         for a in asignaciones)
            codigos.add(codigo)
            identificadores.add(identidad)
        bloques = 0
        if copiar_disponibilidad:
            cursor.execute(
                """INSERT INTO disponibilidad_docentes (id_periodo, id_docente, id_dia, id_bloque, esta_disponible)
                   SELECT %s, d.id_docente, d.id_dia, d.id_bloque, d.esta_disponible
                   FROM disponibilidad_docentes d JOIN docentes_carreras dc USING (id_docente)
                   WHERE d.id_periodo = %s AND dc.id_carrera = %s
                   ON DUPLICATE KEY UPDATE id_disponibilidad = disponibilidad_docentes.id_disponibilidad""",
                (contexto.periodo, origen, contexto.carrera),
            )
            bloques = cursor.rowcount
        return CopiaPlanificacion(copiadas, len(secciones) - copiadas, materias, preferencias_omitidas, bloques)


def abrir_copia(padre, contexto, recargar):
    fuentes = consultar(
        """SELECT DISTINCT s.id_periodo, p.nombre_periodo, p.fecha_inicio
           FROM secciones s JOIN semestres n USING (id_semestre)
           LEFT JOIN periodos_academicos p USING (id_periodo)
           WHERE n.id_carrera = %s AND NOT (s.id_periodo <=> %s)
           ORDER BY p.fecha_inicio DESC""", (contexto.carrera, contexto.periodo),
    )
    if not fuentes:
        messagebox.showinfo("Copiar planificación", "Todavía no hay una planificación anterior para esta carrera.",
                            parent=padre)
        return
    ventana, cuerpo = dialogo(padre, "Copiar planificación a este período")
    ttk.Label(cuerpo, text="Planificación de origen").pack(anchor="w")
    combo = ttk.Combobox(cuerpo, state="readonly", width=36)
    combo.pack(fill="x", pady=(5, 10))
    ids = opciones(combo, ((f["id_periodo"], f["nombre_periodo"] or "Secciones anteriores sin período") for f in fuentes),
                   fuentes[0]["id_periodo"])
    disponibilidad = BooleanVar(value=False)
    copiar_bloques = ttk.Checkbutton(cuerpo, text="Confirmo que la disponibilidad anterior sigue vigente y deseo copiarla",
                                     variable=disponibilidad)
    copiar_bloques.pack(anchor="w", pady=(0, 10))

    def elegir(_=None):
        anterior = ids[combo.get()] is None
        if anterior:
            disponibilidad.set(False)
        copiar_bloques.state(["disabled"] if anterior else ["!disabled"])

    def copiar():
        try:
            resultado = copiar_planificacion(contexto, ids[combo.get()], disponibilidad.get())
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        messagebox.showinfo("Planificación copiada", resultado.resumen(), parent=ventana)
        ventana.destroy()
        recargar()

    combo.bind("<<ComboboxSelected>>", elegir)
    elegir()
    ttk.Button(cuerpo, text="Copiar a este período", style="Primary.TButton", command=copiar).pack(anchor="e")
