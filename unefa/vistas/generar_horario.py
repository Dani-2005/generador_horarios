"""Generación de horarios a partir del modelo UNEFA."""

from collections import defaultdict
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic
from tkinter import messagebox, ttk

from mysql.connector import Error
from ortools.sat.python import cp_model

from unefa.conexion import cerrar_lectura, consultar
from unefa.distribucion import clave_bloque, es_tarde, exigir_continuidad, indicadores, penalizar_huecos
from unefa.horarios import guardar_version, se_solapan
from unefa.vigencias import carga_externa, externos
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, tabla, titulo
from unefa.vistas.visor_horarios import hora
from unefa.vistas.planificacion import verificar_migracion
from unefa.vistas.preparacion import diagnostico


def cargar_datos(contexto):
    carrera = contexto.carrera
    contexto.validar_planificacion()
    verificar_migracion()
    grupos = consultar(
        """SELECT s.id_seccion, s.codigo_grupo
           FROM secciones s JOIN semestres n USING (id_semestre)
           JOIN estatus_secciones e USING (id_estatus_seccion)
           WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo'""", (carrera, contexto.periodo),
    )
    plan = consultar(
        """SELECT s.id_seccion, n.numero_semestre, s.id_espacio, s.codigo_grupo,
                  m.id_materia, m.nombre_asignatura, m.horas_semanales, m.horas_laboratorio,
                  ms.id_ms, ms.id_docente AS preferido, ms.id_aula_obligatoria, cm.id_ms IS NOT NULL AS compartida
           FROM secciones s JOIN estatus_secciones e USING (id_estatus_seccion)
           JOIN semestres n USING (id_semestre) JOIN materias m ON m.id_semestre = s.id_semestre
           LEFT JOIN materia_seccion ms ON ms.id_seccion = s.id_seccion AND ms.id_materia = m.id_materia
           LEFT JOIN docencia_compartida cm ON cm.id_ms=ms.id_ms
           WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo'
           ORDER BY n.numero_semestre DESC, s.codigo_grupo, m.nombre_asignatura""", (carrera, contexto.periodo),
    )
    secciones_con_materias = {f["id_seccion"] for f in plan}
    vacias = [g["codigo_grupo"] for g in grupos if g["id_seccion"] not in secciones_con_materias]
    if not grupos or vacias:
        raise ValueError("Registra secciones activas con pensum." + (f" Sin pensum: {', '.join(vacias)}." if vacias else ""))
    faltantes = [f"{f['codigo_grupo']} · {f['nombre_asignatura']}" for f in plan if f["id_ms"] is None]
    if faltantes:
        ejemplo = "\n".join(faltantes[:8])
        raise ValueError(f"Faltan {len(faltantes)} asignaciones de materias a secciones.\n{ejemplo}")

    docentes = consultar(
        """SELECT d.id_docente, dm.id_materia, t.nombre AS dedicacion, d.requiere_planta_baja,
                  CONCAT_WS(' ',d.primer_nombre,d.primer_apellido) AS docente,
                  LEAST(t.horas_maximas, COALESCE(cp.horas_lectivas,t.horas_maximas)) AS horas_maximas
           FROM docentes d JOIN docentes_carreras dc USING (id_docente)
           JOIN docentes_materias dm USING (id_docente)
           JOIN tipos_dedicacion t USING (id_dedicacion)
           LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
           JOIN estatus_docentes e USING (id_estatus_docente)
           WHERE dc.id_carrera = %s AND e.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1
           ORDER BY t.horas_maximas, d.id_docente""", (contexto.periodo, carrera),
    )
    aulas = consultar(
        """SELECT id_espacio, tipo_espacio, planta, nombre_ubicacion FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
           WHERE estatus = 'Activo' AND TRIM(tipo_espacio) NOT IN ('Ambiente', 'Referencia SICEU')
           ORDER BY id_espacio""",
    )
    franjas = consultar(
        """SELECT id_dia, nombre_dia, b.id_bloque, b.id_turno, b.numero_bloque, b.hora_inicio, b.hora_fin,
                  t.nombre_turno='Vespertino' AS tarde
           FROM dias_semana CROSS JOIN bloques_horas b JOIN turnos_academicos t USING (id_turno)
           WHERE t.nombre_turno IN ('Diurno','Vespertino') ORDER BY id_dia, b.hora_inicio""",
    )
    disponibles = consultar(
        """SELECT id_docente, id_dia, id_bloque FROM disponibilidad_docentes
           WHERE id_periodo = %s AND esta_disponible = 1""", (contexto.periodo,),
    )
    from unefa.vistas.restricciones import reglas_modelo
    return plan, docentes, aulas, franjas, disponibles, externos(contexto), reglas_modelo(contexto)


def mejorar_continuidad(modelo, solver, estado, decisiones, plantas, penalizaciones, inicio):
    """Conserva docentes y horas. Optimiza los espacios de las clases ya programadas."""
    grupos = defaultdict(list)
    for materia, f, clase, docentes, aulas in decisiones:
        if solver.Value(clase):
            grupos[materia["id_seccion"], f["id_dia"]].append((f, docentes, aulas))

    costos = []
    for bloques in grupos.values():
        bloques.sort(key=lambda b: b[0]["hora_inicio"])
        anterior = None
        for f, docentes, aulas in bloques:
            # Fijar el docente fija también la clase. El total semanal impide crear otras.
            elegido = next(var for var in docentes.values() if solver.Value(var))
            modelo.Add(elegido == 1)
            for var in aulas.values():
                modelo.AddHint(var, solver.Value(var))
            aula = sum(pk * var for pk, var in aulas.items())
            # Una ubicación desconocida no da por hecho que se comparte planta.
            planta = sum((plantas[pk] or pk + 2) * var for pk, var in aulas.items())
            if anterior and anterior[0] == f["hora_inicio"]:
                cambio = modelo.NewBoolVar("cambio_aula")
                traslado = modelo.NewBoolVar("cambio_planta")
                modelo.Add(aula == anterior[1]).OnlyEnforceIf(cambio.Not())
                modelo.Add(planta == anterior[2]).OnlyEnforceIf(traslado.Not())
                costos.extend((16 * cambio, 20 * traslado))
            anterior = f["hora_fin"], aula, planta

    restante = 30 - (monotonic() - inicio)
    if not costos or restante <= 0:
        return solver, estado
    modelo.Minimize(sum(penalizaciones) + sum(costos))
    ajuste = cp_model.CpSolver()
    ajuste.parameters.max_time_in_seconds = min(4, restante)
    ajuste.parameters.num_search_workers = 4
    resultado = ajuste.Solve(modelo)
    if resultado not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        return solver, estado
    return ajuste, cp_model.OPTIMAL if estado == resultado == cp_model.OPTIMAL else cp_model.FEASIBLE


class SinAlternativa(ValueError):
    """Se agotaron las distribuciones o el tiempo para buscar otra."""


def optimizar(plan, docentes, aulas, franjas, disponibles, ocupadas, reglas=(), *, anteriores=()):
    inicio = monotonic()
    modelo = cp_model.CpModel()
    vars_conflictos = defaultdict(list)
    por_docente = defaultdict(list)
    por_dia_docente = defaultdict(list)
    candidatos = defaultdict(list)
    recursos = {}
    plantas = {a["id_espacio"]: a.get("planta") for a in aulas}
    for docente in docentes:
        candidatos[docente["id_materia"]].append(docente["id_docente"])
        recursos[docente["id_docente"]] = docente
    confirmados = {(f["id_docente"], f["id_dia"], f["id_bloque"]) for f in disponibles}
    cargas = carga_externa(ocupadas)
    ocupacion_externa = defaultdict(list)
    for f in ocupadas:
        for clase in ("id_docente", "id_espacio"):
            ocupacion_externa[clase, f[clase], f["id_dia"]].append((f["hora_inicio"], f["hora_fin"]))
    por_dia = defaultdict(list)
    for f in franjas:
        por_dia[f["id_dia"]].append(f)

    def ocupado(clase, pk, f):
        return any(se_solapan(f["hora_inicio"], f["hora_fin"], desde, hasta)
                   for desde, hasta in ocupacion_externa[clase, pk, f["id_dia"]])

    penalizaciones = []
    preferencias = []
    decisiones = []
    posiciones = {}
    variables_reglas = defaultdict(list)
    por_espacio = defaultdict(list)
    for i, materia in enumerate(plan):
        docente_asignable = candidatos[materia["id_materia"]]
        if not docente_asignable:
            raise ValueError(f"No hay docentes activos, aprobados y habilitados para {materia['nombre_asignatura']}.")
        fija = materia.get("id_aula_obligatoria")
        admitidas = [a for a in aulas if a["id_espacio"] == fija] if fija is not None else aulas
        if not admitidas:
            raise ValueError(f"No hay un salón habilitado para {materia['codigo_grupo']} · {materia['nombre_asignatura']}.")
        if all(recursos[d].get("requiere_planta_baja") for d in docente_asignable):
            if not any(a.get("planta") == 1 for a in admitidas):
                raise ValueError(f"Falta un aula en planta baja para {materia['nombre_asignatura']}.")
            if materia["horas_laboratorio"] and not any(
                a.get("planta") == 1 and "laboratorio" in a["tipo_espacio"].casefold() for a in admitidas
            ):
                raise ValueError(f"Falta un laboratorio en planta baja para {materia['nombre_asignatura']}.")
        elecciones_dia = defaultdict(list)
        elecciones = []
        responsables = {d: modelo.NewBoolVar(f"responsable_{i}_{d}") for d in docente_asignable}
        if not materia["compartida"]:
            modelo.AddExactlyOne(list(responsables.values()))
        horas_lab = []
        for f in franjas:
            dia, bloque = f["id_dia"], f["id_bloque"]
            posibles_docentes = [
                d for d in docente_asignable if (d, dia, bloque) in confirmados
                and not ocupado("id_docente", d, f)
                and recursos[d]["horas_maximas"] > cargas[d]
            ]
            posibles_aulas = [a for a in admitidas if not ocupado("id_espacio", a["id_espacio"], f)]
            if not posibles_docentes or not posibles_aulas:
                continue
            clase = modelo.NewBoolVar(f"c_{i}_{dia}_{bloque}")
            vars_conflictos["seccion", materia["id_seccion"], dia, bloque].append(clase)
            elecciones.append(clase)
            elecciones_dia[dia].append((f, clase))
            posiciones[materia["id_seccion"], materia["id_materia"], dia, bloque] = clase
            if es_tarde(f):
                penalizaciones.append(clase)
            opciones_docente = {}
            opciones_espacio = {}
            for docente in posibles_docentes:
                var = modelo.NewBoolVar(f"d_{i}_{dia}_{bloque}_{docente}")
                opciones_docente[docente] = var
                modelo.Add(var <= responsables[docente])
                vars_conflictos["docente", docente, dia, bloque].append(var)
                por_docente[docente].append(var)
                por_dia_docente[docente, dia].append(var)
                variables_reglas["id_docente", docente, dia, bloque].append(var)
                if materia["preferido"]:
                    if materia["preferido"] == docente:
                        preferencias.append(var)
                    else:
                        penalizaciones.append(8 * var)
                elif recursos[docente]["dedicacion"] != "Tiempo variable":
                    penalizaciones.append(var)
            for espacio in posibles_aulas:
                pk = espacio["id_espacio"]
                var = modelo.NewBoolVar(f"e_{i}_{dia}_{bloque}_{pk}")
                opciones_espacio[pk] = var
                por_espacio[pk].append(var)
                vars_conflictos["espacio", pk, dia, bloque].append(var)
                variables_reglas["id_espacio", pk, dia, bloque].append(var)
                if "laboratorio" in espacio["tipo_espacio"].casefold():
                    horas_lab.append(var)
                if fija is None and materia["id_espacio"]:
                    if materia["id_espacio"] == pk:
                        preferencias.append(var)
                    else:
                        penalizaciones.append(4 * var)
            modelo.Add(sum(opciones_docente.values()) == clase)
            modelo.Add(sum(opciones_espacio.values()) == clase)
            necesita_baja = [var for d, var in opciones_docente.items() if recursos[d].get("requiere_planta_baja")]
            if necesita_baja:
                modelo.Add(sum(necesita_baja) <= sum(var for pk, var in opciones_espacio.items() if plantas[pk] == 1))
            decisiones.append((materia, f, clase, opciones_docente, opciones_espacio))

        total = materia["horas_semanales"]
        if len(elecciones) < total:
            raise ValueError(f"No hay suficientes bloques para {materia['codigo_grupo']} · {materia['nombre_asignatura']}.")
        modelo.Add(sum(elecciones) == total)
        modelo.Add(sum(horas_lab) >= materia["horas_laboratorio"])
        activos = []
        for dia, opciones in elecciones_dia.items():
            exigir_continuidad(modelo, opciones)
            variables = [var for _, var in opciones]
            activo = modelo.NewBoolVar(f"dia_{i}_{dia}")
            modelo.AddMaxEquality(activo, variables)
            activos.append(activo)
            exceso = modelo.NewIntVar(0, total, f"exceso_{i}_{dia}")
            modelo.Add(exceso >= sum(variables) - (total + 1) // 2)
            penalizaciones.append(7 * exceso)
        dias_extra = modelo.NewIntVar(0, len(activos), f"dias_extra_{i}")
        modelo.Add(dias_extra >= sum(activos) - min(total, 2))
        penalizaciones.append(5 * dias_extra)

    for variables in vars_conflictos.values():
        modelo.Add(sum(variables) <= 1)
    secciones = {m["id_seccion"] for m in plan}
    penalizaciones.append(14 * penalizar_huecos(modelo, vars_conflictos, secciones, por_dia))
    # Una alternativa debe cambiar la distribución de las materias, no solo el aula.
    for anterior in anteriores:
        modelo.Add(sum(posiciones[clave_bloque(f)] for f in anterior) <= len(anterior) - 1)
    franjas_cruzadas = {
        (dia, f["id_bloque"]): [otra["id_bloque"] for otra in opciones
                               if otra["id_bloque"] > f["id_bloque"]
                               and se_solapan(f["hora_inicio"], f["hora_fin"], otra["hora_inicio"], otra["hora_fin"])]
        for dia, opciones in por_dia.items() for f in opciones
    }
    for clave, variables in list(vars_conflictos.items()):
        tipo, recurso, dia, bloque = clave
        for otro_bloque in franjas_cruzadas[dia, bloque]:
            otras = vars_conflictos.get((tipo, recurso, dia, otro_bloque))
            if otras:
                modelo.Add(sum(variables) + sum(otras) <= 1)
    for espacio, variables in por_espacio.items():
        se_usa = modelo.NewBoolVar(f"espacio_utilizado_{espacio}")
        modelo.AddMaxEquality(se_usa, variables)
        penalizaciones.append(3 * se_usa)
    for docente, variables in por_docente.items():
        modelo.Add(sum(variables) <= recursos[docente]["horas_maximas"] - cargas[docente])
    for (docente, dia), variables in por_dia_docente.items():
        presente = modelo.NewBoolVar(f"asistencia_{docente}_{dia}")
        modelo.AddMaxEquality(presente, variables)
        peso = 6 if recursos[docente]["dedicacion"] == "Tiempo variable" else 2
        penalizaciones.append(peso * presente)
    for regla in reglas:
        for (clase, recurso, dia, bloque), variables in variables_reglas.items():
            coincide = (regla[clase] == recurso and regla["dia"] in (None, dia)
                        and regla["bloque"] in (None, bloque))
            if coincide and regla["tipo_restriccion"] == "Dura":
                modelo.Add(sum(variables) == 0)
            elif coincide:
                penalizaciones.extend(12 * variable for variable in variables)

    modelo.Minimize(sum(penalizaciones))
    solver = cp_model.CpSolver()
    # Reserva tiempo para optimizar la continuidad dentro del límite de 30 segundos.
    solver.parameters.max_time_in_seconds = 12 if anteriores else 25
    solver.parameters.num_search_workers = 4
    estado = solver.Solve(modelo)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if anteriores and estado in (cp_model.INFEASIBLE, cp_model.UNKNOWN):
            raise SinAlternativa("No hay más distribuciones compatibles." if estado == cp_model.INFEASIBLE
                                 else "Se agotó el tiempo para encontrar otra distribución.")
        if estado == cp_model.INFEASIBLE:
            raise ValueError("No hay una solución compatible. Revisa bloques consecutivos, salones obligatorios, "
                             "cargas y disponibilidad docente.")
        raise ValueError("El motor no encontró una solución dentro del tiempo disponible.")

    solver, estado = mejorar_continuidad(modelo, solver, estado, decisiones, plantas, penalizaciones, inicio)
    filas = []
    usados_por_docente = defaultdict(set)
    huecos = 0
    for materia, f, clase, opciones_docente, opciones_espacio in decisiones:
        if not solver.Value(clase):
            continue
        docente = next(pk for pk, var in opciones_docente.items() if solver.Value(var))
        espacio = next(pk for pk, var in opciones_espacio.items() if solver.Value(var))
        filas.append(dict(f, id_seccion=materia["id_seccion"], id_materia=materia["id_materia"],
                          id_docente=docente, id_espacio=espacio))
        usados_por_docente[docente, f["id_dia"], f["id_turno"]].add(f["numero_bloque"])
    for bloques in usados_por_docente.values():
        huecos += max(bloques) - min(bloques) + 1 - len(bloques)
    capacidad_horaria = len({f["id_espacio"] for f in filas}) * len(franjas)
    metricas = (monotonic() - inicio, solver.StatusName(estado),
                sum(solver.Value(var) for var in preferencias), huecos,
                100 * len(filas) / capacidad_horaria)
    return filas, metricas


def vista_previa(filas, datos):
    plan, docentes, aulas = datos[:3]
    grupos = {f["id_seccion"]: f["codigo_grupo"] for f in plan}
    materias = {f["id_materia"]: f["nombre_asignatura"] for f in plan}
    nombres = {d["id_docente"]: d["docente"] for d in docentes}
    salones = {a["id_espacio"]: a["nombre_ubicacion"] for a in aulas}
    detalle = defaultdict(list)
    for f in sorted(filas, key=lambda f: (f["id_dia"], f["hora_inicio"])):
        detalle[grupos[f["id_seccion"]]].append((
            f["nombre_dia"], f"{hora(f['hora_inicio'])}–{hora(f['hora_fin'])}",
            materias[f["id_materia"]], nombres[f["id_docente"]], salones[f["id_espacio"]],
        ))
    return detalle


def comparar_seccion(padre, grupo, propuestas, elegir):
    ventana, cuerpo = dialogo(padre, f"Comparar horarios · {grupo}")
    ttk.Label(cuerpo, text="Las filas resaltadas cambian entre propuestas. Selecciona una fila para ver el detalle.",
              wraplength=760).pack(anchor="w", pady=(0, 8))
    columnas = [("dia", "Día", 90), ("hora", "Horario", 115)]
    columnas.extend((str(i), f"Opción {i+1}", 213) for i in range(len(propuestas)))
    marco, lista = tabla(cuerpo, columnas, altura=9)
    marco.pack(fill="both", expand=True)
    lista.tag_configure("distinta", background="#FFF2D3")
    dias = {f["nombre_dia"]: f["id_dia"] for f in propuestas[0][0]}
    por_hora = defaultdict(lambda: [None] * len(propuestas))
    for i, (_, _, _, detalle) in enumerate(propuestas):
        for dia, bloque, materia, docente, aula in detalle[grupo]:
            por_hora[dia, bloque][i] = (materia, docente, aula)
    horarios = sorted(por_hora, key=lambda clave: (dias[clave[0]], clave[1]))
    for i, clave in enumerate(horarios):
        opciones = por_hora[clave]
        textos = [f"{f[0]} · {f[2]}" if f else "Libre" for f in opciones]
        lista.insert("", "end", iid=str(i), values=(*clave, *textos),
                     tags=("distinta",) if len(set(opciones)) > 1 else ())
    info = ttk.Label(cuerpo, wraplength=780, style="Muted.TLabel")
    info.pack(anchor="w", pady=8)

    def mostrar(*_):
        if lista.selection():
            opciones = por_hora[horarios[int(lista.selection()[0])]]
            info.configure(text="\n".join(f"{i+1}. " + (" · ".join(f) if f else "Libre")
                                          for i, f in enumerate(opciones)))

    def seleccionar(i):
        ventana.destroy()
        elegir(str(i))

    lista.bind("<<TreeviewSelect>>", mostrar)
    for i in range(len(propuestas)):
        ttk.Button(cuerpo, text=f"Elegir opción {i+1}", command=lambda i=i: seleccionar(i)).pack(side="left", padx=4)
    ttk.Button(cuerpo, text="Cerrar", command=ventana.destroy).pack(side="right")
    ventana.bind("<Escape>", lambda _: ventana.destroy())


def vista_generar_horario(padre, contexto, navegar):
    titulo(padre, "Generar horarios", "Compara los totales de todas las secciones y guarda solo la propuesta que elijas.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    verificar_migracion()
    filas, _ = diagnostico(contexto)
    pendientes = sum(f["destino"] is not None for f in filas)
    if not filas or pendientes:
        mensaje = (f"Hay {pendientes} filas pendientes de validación. Resuélvelas para generar un borrador."
                   if filas else "Crea al menos una sección activa para generar un borrador.")
        ttk.Label(padre, text=mensaje, wraplength=620).pack(anchor="w", pady=(0, 12))
        destino = "Validación de datos" if filas else "Secciones"
        ttk.Button(padre, text=f"Ir a {destino}", style="Primary.TButton",
                   command=lambda: navegar(destino)).pack(anchor="w")
        return
    barra = ttk.Frame(padre)
    barra.pack(fill="x")
    ttk.Label(barra, text="Alternativas").pack(side="left", padx=(0, 8))
    cantidad = ttk.Combobox(barra, values=(1, 2, 3), state="readonly", width=3)
    cantidad.current(2)
    cantidad.pack(side="left")
    estado = ttk.Label(padre, text="Los huecos se cuentan en bloques de 45 minutos, sin incluir el receso.",
                       style="Muted.TLabel", wraplength=700)
    estado.pack(anchor="w", pady=(8, 6))
    marco, propuestas = tabla(padre, (("numero", "Opción", 88), ("huecos", "Huecos", 98),
                                    ("manana", "Mañana", 100), ("tarde", "Tarde", 100),
                                    ("cambios", "Cambios de salón", 164)), altura=3)
    marco.pack(fill="x")
    controles = ttk.Frame(padre)
    controles.pack(fill="x", pady=6)
    ttk.Label(controles, text="Vista previa por sección").pack(side="left", padx=(0, 8))
    seccion = ttk.Combobox(controles, state="readonly", width=21)
    seccion.pack(side="left")
    resumen = ttk.Label(controles, style="Muted.TLabel")
    resumen.pack(side="left", padx=10)
    pie = ttk.Frame(padre)
    pie.pack(side="bottom", fill="x", pady=(8, 0))
    ttk.Label(pie, text="Nombre del borrador").pack(side="left", padx=(0, 8))
    nombre = ttk.Entry(pie, width=25)
    nombre.insert(0, "Planificación inicial")
    nombre.pack(side="left", fill="x", expand=True)
    marco, vista = tabla(padre, (("dia", "Día", 94), ("hora", "Horario", 123), ("materia", "Materia", 212),
                                ("docente", "Docente", 150), ("aula", "Salón", 96)), altura=5)
    marco.pack(fill="both", expand=True)
    alternativas = []
    comparar = ttk.Button(controles, text="Comparar", command=lambda: comparar_seccion(
        padre, seccion.get(), list(alternativas), propuestas.selection_set))
    comparar.pack(side="right")
    comparar.state(["disabled"])
    cola = Queue()
    pendiente = None
    cancelar = Event()

    def salir(evento):
        if evento.widget == padre:
            cancelar.set()
            if pendiente is not None:
                padre.after_cancel(pendiente)

    padre.bind("<Destroy>", salir, add="+")

    def seleccion():
        ids = propuestas.selection()
        return alternativas[int(ids[0])] if ids else None

    def mostrar(*_):
        propuesta = seleccion()
        if not propuesta:
            return
        filas, _, _, detalle = propuesta
        bloques = detalle[seccion.get()]
        llenar(vista, enumerate(bloques))
        resumen.configure(text=f"{len(bloques)} de {len(filas)} bloques")

    def guardar():
        propuesta = seleccion()
        if not propuesta:
            avisar_seleccion(propuestas, "una alternativa de horario")
            return
        descripcion = nombre.get().strip()
        if not descripcion or len(descripcion) > 100:
            messagebox.showwarning("Nombre de versión", "Introduce un nombre de 1 a 100 caracteres.", parent=padre)
            return
        filas, metricas, _, _ = propuesta
        try:
            guardar_version(contexto, descripcion, filas, metricas)
        except (Error, ValueError) as error:
            informar_error(padre, error)
            return
        navegar("Horarios generados")

    def recibir():
        nonlocal pendiente
        pendiente = None
        try:
            tipo, dato = cola.get_nowait()
        except Empty:
            pendiente = padre.after(100, recibir)
            return
        if tipo == "propuesta":
            indice = len(alternativas)
            alternativas.append(dato)
            propuestas.insert("", "end", iid=str(indice), values=(indice + 1, *dato[2]))
            if not indice:
                seccion.configure(values=sorted(dato[3]))
                seccion.current(0)
                propuestas.selection_set("0")
                mostrar()
            else:
                comparar.state(["!disabled"])
            estado.configure(text=f"{indice+1} de {cantidad.get()} propuestas encontradas. Puedes revisar las secciones.")
            pendiente = padre.after(100, recibir)
            return
        progreso.stop()
        progreso.pack_forget()
        boton.state(["!disabled"])
        cantidad.state(["!disabled"])
        if alternativas:
            aceptar.state(["!disabled"])
        if tipo == "error":
            estado.configure(text="La búsqueda se interrumpió.")
            informar_error(padre, dato)
        else:
            estado.configure(text=dato + " Selecciona una opción y guarda el borrador antes de salir.")

    def buscar(limite):
        try:
            datos = cargar_datos(contexto)
            anteriores = []
            for _ in range(limite):
                if cancelar.is_set():
                    return
                filas, metricas = optimizar(*datos, anteriores=anteriores)
                anteriores.append(filas)
                cola.put(("propuesta", (filas, metricas, indicadores(filas, datos[3]), vista_previa(filas, datos))))
            cola.put(("fin", "Búsqueda completa."))
        except SinAlternativa as aviso:
            cola.put(("fin", str(aviso)))
        except Exception as error:
            cola.put(("error", error))
        finally:
            cerrar_lectura()

    def iniciar():
        nonlocal pendiente
        boton.state(["disabled"])
        cantidad.state(["disabled"])
        aceptar.state(["disabled"])
        comparar.state(["disabled"])
        alternativas.clear()
        propuestas.delete(*propuestas.get_children())
        seccion.configure(values=())
        seccion.set("")
        resumen.configure(text="")
        llenar(vista, [])
        estado.configure(text="Buscando horarios con pocos huecos y preferencia por la mañana…")
        progreso.pack(side="left", padx=12)
        progreso.start(15)
        Thread(target=buscar, args=(int(cantidad.get()),), daemon=True).start()
        pendiente = padre.after(100, recibir)

    propuestas.bind("<<TreeviewSelect>>", mostrar)
    seccion.bind("<<ComboboxSelected>>", mostrar)
    boton = ttk.Button(barra, text="Generar alternativas", style="Primary.TButton", command=iniciar)
    boton.pack(side="left", padx=10)
    progreso = ttk.Progressbar(barra, mode="indeterminate", length=140)
    aceptar = ttk.Button(pie, text="Guardar como borrador", style="Primary.TButton", command=guardar)
    aceptar.pack(side="right", padx=(10, 0))
    aceptar.state(["disabled"])
