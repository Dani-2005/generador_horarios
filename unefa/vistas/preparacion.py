from tkinter import messagebox, ttk
from mysql.connector import Error

from unefa.conexion import consultar
from unefa.distribucion import es_defensa
from unefa.vistas.interfaz import avisar_seleccion, informar_error, llenar, tabla, titulo
from unefa.datos_prueba import PERIODO
from unefa.vistas.secciones import asignaciones


def revisar(contexto):
    return consultar(
        """WITH candidatos AS (
              SELECT dm.id_materia, d.id_docente, d.requiere_planta_baja, COUNT(dd.id_bloque) AS bloques,
                     LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS carga
              FROM docentes d
              JOIN docentes_materias dm USING (id_docente) JOIN tipos_dedicacion t USING (id_dedicacion)
              JOIN estatus_docentes ed USING (id_estatus_docente)
              LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
              LEFT JOIN disponibilidad_docentes dd ON dd.id_docente=d.id_docente AND dd.id_periodo=%s
                                                  AND dd.esta_disponible=1
              JOIN materias mat ON mat.id_materia=dm.id_materia
              JOIN semestres sem ON sem.id_semestre=mat.id_semestre
              WHERE sem.id_carrera=%s AND ed.estatus='Activo' AND d.aprobado_desarrollo_docente=1
              GROUP BY dm.id_materia,d.id_docente,d.requiere_planta_baja,t.nombre,t.horas_maximas,cp.horas_lectivas
           )
           SELECT n.numero_semestre,s.id_seccion,s.codigo_grupo,m.nombre_asignatura,
                  m.horas_semanales,m.horas_laboratorio,ms.id_ms,ms.id_aula_obligatoria,
                  a.planta AS planta_fija,a.tipo_espacio AS tipo_fijo,ea.estatus AS estatus_fijo,
                  COUNT(*) OVER (PARTITION BY m.id_materia) AS secciones,
                  (SELECT SUM(a.carga) FROM candidatos a WHERE a.id_materia=m.id_materia) AS carga_total,
                  (SELECT COUNT(*) FROM candidatos a WHERE a.id_materia=m.id_materia) AS habilitados,
                  (SELECT MIN(a.requiere_planta_baja) FROM candidatos a
                   WHERE a.id_materia=m.id_materia AND a.bloques>0 AND a.carga>0) AS requiere_baja,
                  (SELECT MAX(LEAST(a.bloques,a.carga))
                   FROM candidatos a WHERE a.id_materia=m.id_materia) >= m.horas_semanales AS disponibles
           FROM secciones s JOIN semestres n USING (id_semestre)
           JOIN estatus_secciones e USING (id_estatus_seccion)
           LEFT JOIN materias m USING (id_semestre)
           LEFT JOIN materia_seccion ms ON ms.id_seccion=s.id_seccion AND ms.id_materia=m.id_materia
           LEFT JOIN espacios a ON a.id_espacio=ms.id_aula_obligatoria
           LEFT JOIN estatus_espacios ea ON ea.id_estatus_espacio=a.id_estatus_espacio
           WHERE n.id_carrera=%s AND s.id_periodo=%s AND e.estatus='Activo'
           ORDER BY n.numero_semestre DESC,s.codigo_grupo,m.nombre_asignatura""",
        (contexto.periodo, contexto.periodo, contexto.carrera, contexto.carrera, contexto.periodo),
    )


def diagnostico(contexto):
    espacios = consultar(
        """SELECT COUNT(*) AS total,
                  COUNT(CASE WHEN planta=1 THEN 1 END) AS planta_baja,
                  COUNT(CASE WHEN planta=1 AND LOWER(tipo_espacio) LIKE '%laboratorio%' THEN 1 END) AS lab_baja,
                  COUNT(CASE WHEN LOWER(tipo_espacio) LIKE '%laboratorio%' THEN 1 END) AS laboratorios
           FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
           WHERE estatus='Activo' AND TRIM(tipo_espacio) NOT IN ('Ambiente','Referencia SICEU')"""
    )[0]
    filas = revisar(contexto) if contexto.periodo is not None else []
    for f in filas:
        if not f["nombre_asignatura"]:
            estado, destino = "Falta pensum", "Pensum"
        elif not f["id_ms"]:
            estado, destino = "Asignar materia a la sección", "Asignación de materias"
        elif f.get("id_aula_obligatoria") is not None and (
            f["estatus_fijo"] != "Activo" or f["tipo_fijo"].strip() in ("Ambiente", "Referencia SICEU")
            or (f["horas_laboratorio"] and "laboratorio" not in f["tipo_fijo"].casefold())
            or (f["requiere_baja"] and f["planta_fija"] != 1)
        ):
            estado, destino = "Revisar salón obligatorio", "Asignación de materias"
        elif not f["habilitados"]:
            estado, destino = "Habilitar un docente", "Docentes"
        elif f.get("carga_total") is not None and f["carga_total"] < f["horas_semanales"]:
            estado, destino = "Revisar horas semanales", "Carga académica"
        elif (f.get("carga_total") is not None and not es_defensa(f)
              and f["carga_total"] < f["horas_semanales"] * f["secciones"]):
            necesarias = f["horas_semanales"] * f["secciones"]
            estado = f"Carga insuficiente entre secciones ({f['carga_total']} de {necesarias} h)"
            destino = "Docentes"
        elif not f["disponibles"]:
            estado, destino = "Revisar disponibilidad y carga", "Disponibilidad"
        elif f.get("requiere_baja") and not espacios["planta_baja"]:
            estado, destino = "Falta un aula en planta baja", "Aulas y laboratorios"
        elif f.get("requiere_baja") and f["horas_laboratorio"] and not espacios["lab_baja"]:
            estado, destino = "Falta laboratorio en planta baja", "Aulas y laboratorios"
        elif not espacios["total"] or (f["horas_laboratorio"] and not espacios["laboratorios"]):
            estado, destino = "Revisar aulas y laboratorios", "Aulas y laboratorios"
        else:
            estado, destino = "Datos completos", None
        f.update(estado=estado, destino=destino)
    return filas, espacios


def vista_preparacion(padre, contexto, navegar, probar):
    titulo(padre, "Validación de datos", "Revisa cada sección antes de generar el borrador.")
    def abrir_prueba():
        if messagebox.askyesno("Datos de prueba", f"¿Abrir {PERIODO}? Si es la primera vez, se crearán "
                               "dos secciones de 8.º y ocho docentes ficticios en tu base de datos.", parent=padre):
            try:
                probar(contexto)
            except (Error, ValueError) as error:
                informar_error(padre, error)

    controles = ttk.Frame(padre)
    controles.pack(fill="x", pady=(0, 8))
    ttk.Button(controles, text="Datos de prueba", command=abrir_prueba).pack(side="left", padx=(0, 6))
    if not contexto.periodo:
        ttk.Button(controles, text="Registrar período", command=lambda: navegar("Períodos académicos")).pack(side="left")
        return
    marco, lista = tabla(padre, (("sem", "Semestre", 65), ("sec", "Sección", 134),
                                 ("mat", "Materia", 200), ("estado", "Validación", 245)))
    marco.pack(fill="both", expand=True)
    resumen = ttk.Label(padre)
    resumen.pack(anchor="w", pady=8)
    acciones = {}

    def cargar():
        items = []
        acciones.clear()
        filas, _ = diagnostico(contexto)
        for i, f in enumerate(filas):
            estado, destino = f["estado"], f["destino"]
            if destino:
                acciones[str(i)] = (destino, f["id_seccion"])
            items.append((i, (f["numero_semestre"], f["codigo_grupo"], f["nombre_asignatura"], estado)))
        llenar(lista, items)
        resumen.configure(text=(f"{len(acciones)} pendientes en {len(items)} filas revisadas."
                                if items else "Crea una sección activa para comenzar."))
        generar.state(["!disabled"] if items and not acciones else ["disabled"])

    def resolver(*_):
        seleccion = lista.selection()
        if not seleccion:
            avisar_seleccion(lista, "una fila con datos pendientes")
            return
        accion = acciones.get(seleccion[0])
        if accion:
            destino, seccion = accion
            if destino == "Asignación de materias":
                asignaciones(padre, contexto, seccion, al_guardar=cargar)
            else:
                navegar(destino)
        else:
            messagebox.showinfo("Validación de datos", "La fila seleccionada ya tiene los datos completos.", parent=padre)

    ttk.Button(controles, text="Secciones", command=lambda: navegar("Secciones")).pack(side="left")
    ttk.Button(controles, text="Resolver pendiente", command=resolver).pack(side="left", padx=4)
    ttk.Button(controles, text="Actualizar", command=cargar).pack(side="left")
    generar = ttk.Button(controles, text="Ir a generar", style="Primary.TButton", command=lambda: navegar("Generar horarios"))
    generar.pack(side="right")
    lista.bind("<Double-1>", resolver)
    cargar()
