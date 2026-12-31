from tkinter import ttk
from mysql.connector import Error

from unefa.asignacion_aulas import AULA_FIJA, ASIGNADOS
from unefa.conexion import consultar
from unefa.distribucion import PATRON_MATEMATICA, es_defensa, solo_entre_semana, leer_reparto
from unefa.vistas.interfaz import confirmar_accion, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, informar_error, llenar, tabla, titulo
from unefa.datos_prueba import PERIODO
from unefa.vistas.secciones import asignaciones


def revisar(contexto):
    return consultar(
        f"""WITH candidatos AS (
              SELECT dm.id_materia, d.id_docente, d.requiere_planta_baja, COUNT(dd.id_bloque) AS bloques,
                     CONCAT_WS(' ',d.primer_nombre,d.primer_apellido) AS docente,
                     LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS carga
              FROM docentes d
              JOIN docentes_materias dm USING (id_docente) JOIN tipos_dedicacion t USING (id_dedicacion)
              JOIN estatus_docentes ed USING (id_estatus_docente)
              LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
              JOIN materias mat ON mat.id_materia=dm.id_materia
              LEFT JOIN disponibilidad_docentes dd ON dd.id_docente=d.id_docente AND dd.id_periodo=%s
                  AND dd.esta_disponible=1
                  AND (dd.id_dia<>6 OR (LOWER(TRIM(mat.nombre_asignatura)) NOT REGEXP %s
                       AND LOWER(TRIM(mat.nombre_asignatura)) NOT LIKE 'defensa integral%'))
              JOIN semestres sem ON sem.id_semestre=mat.id_semestre
              WHERE sem.id_carrera=%s AND ed.estatus='Activo' AND d.aprobado_desarrollo_docente=1
              GROUP BY dm.id_materia,d.id_docente,d.requiere_planta_baja,t.nombre,t.horas_maximas,cp.horas_lectivas
           )
           SELECT n.numero_semestre,s.id_seccion,s.codigo_grupo,m.id_materia,m.nombre_asignatura,
                  m.horas_semanales,m.horas_laboratorio,ms.id_ms,a.id_espacio AS id_aula_obligatoria,ms.reparto_bloques,
                  a.planta AS planta_fija,a.tipo_espacio AS tipo_fijo,ea.estatus AS estatus_fijo,
                  CONCAT(a.nombre_ubicacion,' (',a.codigo_aula,')') AS aula_fija,
                  EXISTS(SELECT 1 FROM espacios_carrera_periodo ep WHERE ep.id_periodo=s.id_periodo
                         AND ep.id_carrera=n.id_carrera AND ep.id_espacio=ms.id_aula_obligatoria) AS asignada,
                  COUNT(*) OVER (PARTITION BY m.id_materia) AS secciones,
                  (SELECT SUM(a.carga) FROM candidatos a WHERE a.id_materia=m.id_materia) AS carga_total,
                  (SELECT SUM(GREATEST(0,FLOOR(LEAST(a.bloques,a.carga)/2)-1))
                   FROM candidatos a WHERE a.id_materia=m.id_materia) AS capacidad_teoria,
                  (SELECT SUM(FLOOR(LEAST(a.bloques,a.carga)/NULLIF(m.horas_semanales,0)))
                   FROM candidatos a WHERE a.id_materia=m.id_materia) AS capacidad_secciones,
                  (SELECT COUNT(*) FROM candidatos a WHERE a.id_materia=m.id_materia) AS habilitados,
                  (SELECT GROUP_CONCAT(CONCAT(a.docente,' (',a.bloques,' disponibles, carga ',a.carga,')')
                           ORDER BY LEAST(a.bloques,a.carga) DESC SEPARATOR ' · ')
                   FROM candidatos a WHERE a.id_materia=m.id_materia) AS detalle_docentes,
                  (SELECT MIN(a.requiere_planta_baja) FROM candidatos a
                   WHERE a.id_materia=m.id_materia AND a.bloques>0 AND a.carga>0) AS requiere_baja,
                  (SELECT MAX(LEAST(a.bloques,a.carga))
                   FROM candidatos a WHERE a.id_materia=m.id_materia) >= m.horas_semanales AS disponibles
           FROM secciones s JOIN semestres n USING (id_semestre)
           JOIN estatus_secciones e USING (id_estatus_seccion)
           LEFT JOIN materias m USING (id_semestre)
           LEFT JOIN materia_seccion ms ON ms.id_seccion=s.id_seccion AND ms.id_materia=m.id_materia
           {AULA_FIJA}
           LEFT JOIN estatus_espacios ea ON ea.id_estatus_espacio=a.id_estatus_espacio
           WHERE n.id_carrera=%s AND s.id_periodo=%s AND e.estatus='Activo'
           ORDER BY n.numero_semestre DESC,s.codigo_grupo,m.nombre_asignatura""",
        (contexto.periodo, contexto.periodo, PATRON_MATEMATICA, contexto.carrera, contexto.carrera, contexto.periodo),
    )


def problema_salon(f):
    if f.get("id_aula_obligatoria") is None:
        return None
    aula = f.get("aula_fija") or "sin identificar"
    tipo = (f.get("tipo_fijo") or "").strip().casefold()
    if f.get("estatus_fijo") != "Activo":
        return f"{aula} no está activo", "Asignación de materias"
    if tipo in ("ambiente", "referencia siceu"):
        return f"{aula} no es un espacio de clase", "Asignación de materias"
    if f.get("requiere_baja") and f.get("planta_fija") != 1:
        return f"{aula} no tiene planta baja confirmada", "Asignación de materias"
    if not f.get("asignada", True):
        return f"{aula} sin asignar a la carrera", "Aulas"
    return None


def resumen_espacios(filas, espacios):
    texto = f"{espacios['total']} espacios asignados"
    faltantes = sorted({f["aula_fija"] for f in filas if f.get("aula_fija")
                        and not f.get("asignada", True) and f.get("estatus_fijo") == "Activo"})
    if faltantes:
        texto += "\nEspacios obligatorios sin asignar al período · " + ", ".join(faltantes)
    return texto


def diagnostico(contexto):
    espacios = consultar(
        """SELECT COUNT(*) AS total, COUNT(CASE WHEN planta=1 THEN 1 END) AS planta_baja,
                  (SELECT COUNT(*) FROM dias_semana CROSS JOIN bloques_horas JOIN turnos_academicos USING(id_turno)
              WHERE nombre_turno IN ('Diurno','Vespertino')) AS franjas
           """ + ASIGNADOS, (contexto.carrera, contexto.periodo)
    )[0]
    filas = revisar(contexto) if contexto.periodo is not None else []
    for f in filas:
        detalle = ""
        horas = f.get("horas_semanales", 0)
        if not f["nombre_asignatura"]:
            estado, destino = "Falta pensum", "Pensum"
            detalle = "Registra las materias del semestre en el pénsum de la carrera."
        elif not espacios["total"]:
            estado, destino = "Sin espacios asignados", "Aulas"
            detalle = "Asigna espacios activos a esta carrera y período."
        elif not f["id_ms"]:
            estado, destino = "Materia sin asignar", "Asignación de materias"
            detalle = "Elige la materia y guarda su asignación en esta sección."
        elif leer_reparto(f, f.get("reparto_bloques")) is None:
            estado, destino = "Reparto de horas inválido", "Asignación de materias"
            detalle = (f"El reparto «{f['reparto_bloques']}» no es válido para {horas} bloques semanales. "
                       "Corrige la suma y el mínimo por sesión o deja las casillas vacías para usar el reparto automático.")
        elif problema := problema_salon(f):
            estado, destino = problema
            detalle = "Este salón es obligatorio para la materia. "
            if destino == "Aulas":
                detalle += "Asigna ese espacio en este período o cambia el salón obligatorio en Asignación de materias."
            else:
                detalle += "Cambia el salón obligatorio por uno compatible o elige Automático."
        elif not f["habilitados"]:
            estado, destino = "Sin docente habilitado", "Docentes"
            detalle = "Habilita la materia para un docente activo y aprobado. Revisa también su disponibilidad en este período."
        elif f.get("carga_total") is not None and f["carga_total"] < f["horas_semanales"]:
            estado, destino = f"Carga de {f['carga_total']} de {horas} bloques", "Disponibilidad y carga"
        elif (f.get("carga_total") is not None and not es_defensa(f)
              and f["carga_total"] < f["horas_semanales"] * f["secciones"]):
            necesarias = f["horas_semanales"] * f["secciones"]
            estado = f"Carga insuficiente entre secciones ({f['carga_total']} de {necesarias} h)"
            destino = "Docentes"
        elif not f["disponibles"]:
            estado, destino = "Ningún docente cubre la materia", "Disponibilidad y carga"
        elif (es_defensa(f) and f.get("capacidad_teoria") is not None
              and f["capacidad_teoria"] < f["secciones"]):
            estado = f"Teoría insuficiente ({int(f['capacidad_teoria'])} de {f['secciones']} secciones)"
            destino = "Disponibilidad y carga"
        elif (f.get("capacidad_secciones") is not None and not es_defensa(f)
              and f["capacidad_secciones"] < f["secciones"]):
            estado = f"Cobertura insuficiente ({int(f['capacidad_secciones'])} de {f['secciones']} secciones)"
            destino = "Disponibilidad y carga"
        elif f.get("requiere_baja") and not espacios["planta_baja"]:
            estado, destino = "Falta un aula en planta baja", "Aulas"
            detalle = ("Los docentes con carga y disponibilidad requieren planta baja. "
                       "Asigna un aula con planta baja confirmada.")
        else:
            estado, destino = "Datos completos", None
        if destino == "Aulas":
            if contexto.usuario.administrador:
                destino = "Asignación de aulas"
            else:
                detalle += " Solicita la asignación al superadministrador."
        if destino == "Disponibilidad y carga" or (destino == "Docentes" and f.get("habilitados")):
            detalle = (f"{horas} bloques por sección. Un solo docente debe cubrir la materia en cada sección. "
                       "Revisa la carga y los bloques disponibles o habilita otro docente.")
            if solo_entre_semana(f):
                estado += " · Solo lunes a viernes"
            if f.get("detalle_docentes"):
                detalle += " " + f["detalle_docentes"]
        f.update(estado=estado, destino=destino, detalle=detalle)
    return filas, espacios


def vista_preparacion(padre, contexto, navegar, probar):
    titulo(padre, "Validación de datos")
    def abrir_prueba():
        if confirmar_accion("Datos de prueba", f"¿Abrir {PERIODO}? Si es la primera vez, se crearán "
                               "dos secciones de 8.º y ocho docentes ficticios en tu base de datos.", parent=padre):
            try:
                origen = padre.winfo_toplevel()
                probar(contexto)
                mostrar_guardado(origen, titulo="Datos de prueba listos")
            except (Error, ValueError) as error:
                informar_error(padre, error)

    controles = ttk.Frame(padre)
    controles.pack(fill="x", pady=(0, 8))
    ttk.Button(controles, text="Datos de prueba", command=abrir_prueba).pack(side="left", padx=(0, 6))
    if not contexto.periodo:
        ttk.Button(controles, text="Registrar período", command=lambda: navegar("Períodos académicos")).pack(side="left")
        return
    resumen = ttk.Label(padre, style="Muted.TLabel", wraplength=790, justify="left")
    resumen.pack(fill="x", pady=(0, 6))
    resumen.bind("<Configure>", lambda e: resumen.configure(wraplength=max(260, e.width-12)))
    filtro = ttk.Frame(padre)
    filtro.pack(fill="x", pady=(0, 6))
    modo = ttk.Combobox(filtro, state="readonly", values=("Solo pendientes", "Todas las filas"), width=18)
    modo.pack(side="left")
    ttk.Label(filtro, text="Buscar sección o materia").pack(side="left", padx=8)
    buscar = ttk.Entry(filtro, width=28)
    buscar.pack(side="left")

    panel = ttk.Frame(padre)
    panel.pack(side="bottom", fill="x", pady=(8, 0))
    encabezado = ttk.Label(panel, style="CardTitle.TLabel", wraplength=760)
    encabezado.pack(fill="x")
    detalle = ttk.Label(panel, justify="left", wraplength=760)
    detalle.pack(anchor="w", pady=4)
    def ajustar_ancho(evento):
        for etiqueta in (encabezado, detalle):
            etiqueta.configure(wraplength=max(260, evento.width-12))

    panel.bind("<Configure>", ajustar_ancho)
    marco, lista = tabla(padre, (("sem", "Sem.", 55), ("sec", "Sección", 135),
                                 ("mat", "Materia", 235), ("estado", "Validación", 310)), altura=7)
    marco.pack(fill="both", expand=True)
    registros = {}

    def seleccion():
        ids = lista.selection()
        return registros.get(ids[0]) if ids else None

    def mostrar(*_):
        fila = seleccion()
        destino = fila["destino"] if fila else None
        resolver_btn.configure(text=f"Abrir {destino}" if destino else "Resolver pendiente")
        resolver_btn.state(["!disabled"] if destino else ["disabled"])
        cambiar.pack_forget()
        if not fila:
            encabezado.configure(text="Selecciona una fila" if lista.get_children() else "Sin coincidencias")
            detalle.configure(text="")
            return
        encabezado.configure(text=f"{fila['codigo_grupo']} · {fila['nombre_asignatura'] or 'Sin materias'}")
        detalle.configure(text=f"{fila['estado']}. {fila['detalle']}")
        if destino in ("Asignación de aulas", "Aulas") and fila.get("id_aula_obligatoria"):
            cambiar.pack(side="left", padx=6)

    def filtrar(*_):
        texto = buscar.get().strip().casefold()
        items = [(i, (f["numero_semestre"], f["codigo_grupo"], f["nombre_asignatura"], f["estado"]))
                 for i, f in registros.items() if (modo.current() or f["destino"])
                 and texto in f"{f['codigo_grupo']} {f['nombre_asignatura']} {f['estado']}".casefold()]
        llenar(lista, items)
        if items:
            lista.selection_set(items[0][0])
            lista.focus(items[0][0])
            lista.see(items[0][0])
        mostrar()

    def cargar():
        filas, espacios = diagnostico(contexto)
        pendientes = sum(bool(f["destino"]) for f in filas)
        registros.clear()
        registros.update((str(i), f) for i, f in enumerate(filas))
        resumen.configure(text=(f"{pendientes} pendientes de {len(filas)} · {resumen_espacios(filas, espacios)}"
                                if filas else "Crea una sección activa para comenzar."))
        if modo.current() == -1 or not pendientes:
            modo.current(0 if pendientes else 1)
        generar.state(["!disabled"] if filas and not pendientes else ["disabled"])
        filtrar()

    def editar_materia():
        fila = seleccion()
        if fila:
            asignaciones(padre, contexto, fila["id_seccion"], al_guardar=cargar,
                         materia_inicial=fila["id_materia"])

    def resolver(*_):
        fila = seleccion()
        if not fila:
            avisar_seleccion(lista, "una fila con datos pendientes")
        elif fila["destino"] == "Asignación de materias":
            editar_materia()
        elif fila["destino"]:
            navegar(fila["destino"])

    ttk.Button(controles, text="Secciones", command=lambda: navegar("Secciones")).pack(side="left")
    ttk.Button(controles, text="Actualizar", command=cargar).pack(side="left", padx=4)
    generar = ttk.Button(controles, text="Ir a generar", style="Primary.TButton", command=lambda: navegar("Generar horarios"))
    generar.pack(side="right")
    resolver_btn = ttk.Button(panel, text="Resolver pendiente", command=resolver, style="Primary.TButton")
    resolver_btn.pack(side="left")
    cambiar = ttk.Button(panel, text="Cambiar salón obligatorio", command=editar_materia)
    lista.bind("<<TreeviewSelect>>", mostrar)
    lista.bind("<Double-1>", resolver)
    lista.bind("<Return>", resolver)
    modo.bind("<<ComboboxSelected>>", filtrar)
    buscar.bind("<KeyRelease>", filtrar)
    cargar()
