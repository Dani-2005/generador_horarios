from tkinter import messagebox, ttk
from mysql.connector import Error

from unefa.conexion import consultar
from unefa.vistas.interfaz import informar_error, llenar, tabla, titulo
from unefa.datos_prueba import PERIODO
from unefa.vistas.secciones import asignaciones


def revisar(contexto):
    return consultar(
        """WITH candidatos AS (
              SELECT dm.id_materia, d.id_docente, COUNT(dd.id_bloque) AS bloques,
                     LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,t.horas_maximas)) AS carga
              FROM docentes d JOIN docentes_carreras dc USING (id_docente)
              JOIN docentes_materias dm USING (id_docente) JOIN tipos_dedicacion t USING (id_dedicacion)
              JOIN estatus_docentes ed USING (id_estatus_docente)
              LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
              LEFT JOIN disponibilidad_docentes dd ON dd.id_docente=d.id_docente AND dd.id_periodo=%s
                                                  AND dd.esta_disponible=1
              WHERE dc.id_carrera=%s AND ed.estatus='Activo' AND d.aprobado_desarrollo_docente=1
              GROUP BY dm.id_materia,d.id_docente,t.horas_maximas,cp.horas_lectivas
           )
           SELECT n.numero_semestre,s.id_seccion,s.codigo_grupo,m.nombre_asignatura,
                  m.horas_semanales,m.horas_laboratorio,ms.id_ms,
                  (SELECT COUNT(*) FROM candidatos a WHERE a.id_materia=m.id_materia) AS habilitados,
                  (SELECT IF(cm.id_ms IS NULL,MAX(LEAST(a.bloques,a.carga)),SUM(LEAST(a.bloques,a.carga)))
                   FROM candidatos a WHERE a.id_materia=m.id_materia) >= m.horas_semanales AS disponibles
           FROM secciones s JOIN semestres n USING (id_semestre)
           JOIN estatus_secciones e USING (id_estatus_seccion)
           LEFT JOIN materias m USING (id_semestre)
           LEFT JOIN materia_seccion ms ON ms.id_seccion=s.id_seccion AND ms.id_materia=m.id_materia
           LEFT JOIN docencia_compartida cm ON cm.id_ms=ms.id_ms
           WHERE n.id_carrera=%s AND s.id_periodo=%s AND e.estatus='Activo'
           ORDER BY n.numero_semestre DESC,s.codigo_grupo,m.nombre_asignatura""",
        (contexto.periodo, contexto.periodo, contexto.carrera, contexto.carrera, contexto.periodo),
    )


def vista_preparacion(padre, contexto, navegar, probar):
    titulo(padre, "Preparación del período", "Revisa cada sección antes de generar el borrador.")
    def abrir_prueba():
        if messagebox.askyesno("Datos de prueba", f"¿Abrir {PERIODO}? Si es la primera vez, se crearán "
                               "dos secciones de 8.º y cinco docentes ficticios en tu base de datos.", parent=padre):
            try:
                probar(contexto)
            except (Error, ValueError) as error:
                informar_error(padre, error)

    controles = ttk.Frame(padre)
    controles.pack(fill="x", pady=(0, 8))
    ttk.Button(controles, text="Datos de prueba", command=abrir_prueba).pack(side="left", padx=(0, 6))
    if not contexto.periodo:
        ttk.Button(controles, text="Registrar período", command=lambda: navegar("Períodos")).pack(side="left")
        return
    marco, lista = tabla(padre, (("sem", "Semestre", 65), ("sec", "Sección", 85),
                                 ("mat", "Materia", 200), ("estado", "Preparación", 225)))
    marco.pack(fill="both", expand=True)
    resumen = ttk.Label(padre)
    resumen.pack(anchor="w", pady=8)
    acciones = {}

    def cargar():
        items = []
        acciones.clear()
        espacios = consultar("""SELECT COUNT(*) AS total,
                                COUNT(CASE WHEN LOWER(tipo_espacio) LIKE '%laboratorio%' THEN 1 END) AS laboratorios
                                FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
                                WHERE estatus='Activo' AND tipo_espacio NOT IN ('Ambiente','Referencia SICEU')""")[0]
        for i, f in enumerate(revisar(contexto)):
            if not f["nombre_asignatura"]:
                estado, destino = "Falta pensum", "Pensum"
            elif not f["id_ms"]:
                estado, destino = "Asignar materia a la sección", "Asignación"
            elif not f["habilitados"]:
                estado, destino = "Habilitar un docente", "Docentes"
            elif not f["disponibles"]:
                estado, destino = "Revisar disponibilidad y carga", "Disponibilidad"
            elif not espacios["total"] or (f["horas_laboratorio"] and not espacios["laboratorios"]):
                estado, destino = "Revisar aulas y laboratorios activos", "Espacios"
            else:
                estado, destino = "Datos completos", None
            if destino:
                acciones[str(i)] = (destino, f["id_seccion"])
            items.append((i, (f["numero_semestre"], f["codigo_grupo"], f["nombre_asignatura"], estado)))
        llenar(lista, items)
        resumen.configure(text=(f"{len(acciones)} pendientes en {len(items)} filas revisadas."
                                if items else "Crea una sección activa para comenzar."))
        generar.state(["!disabled"] if items and not acciones else ["disabled"])

    def resolver(*_):
        seleccion = lista.selection()
        accion = acciones.get(seleccion[0]) if seleccion else None
        if accion:
            destino, seccion = accion
            if destino == "Asignación":
                asignaciones(padre, contexto, seccion, al_guardar=cargar)
            else:
                navegar(destino)

    ttk.Button(controles, text="Secciones", command=lambda: navegar("Planificación")).pack(side="left")
    ttk.Button(controles, text="Resolver pendiente", command=resolver).pack(side="left", padx=4)
    ttk.Button(controles, text="Actualizar", command=cargar).pack(side="left")
    generar = ttk.Button(controles, text="Ir a generar", style="Primary.TButton", command=lambda: navegar("Generar"))
    generar.pack(side="right")
    lista.bind("<Double-1>", resolver)
    cargar()
