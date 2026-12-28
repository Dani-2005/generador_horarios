"""Generación de horarios a partir del modelo UNEFA."""

from collections import Counter, defaultdict
from queue import Empty, Queue
from threading import Thread
from time import monotonic
from tkinter import Listbox, MULTIPLE, messagebox, ttk

from ortools.sat.python import cp_model

from unefa.conexion import consultar
from unefa.horarios import externos, guardar_version, se_solapan
from unefa.vistas.interfaz import informar_error, titulo
from unefa.vistas.planificacion import verificar_migracion


def cargar_datos(contexto, secciones_mixtas=()):
    carrera = contexto.carrera
    if carrera is None or contexto.periodo is None:
        raise ValueError("Selecciona la carrera y el período académico.")
    verificar_migracion()
    grupos = consultar(
        """SELECT s.id_seccion, s.codigo_grupo, s.id_turno, s.id_espacio, n.numero_semestre
           FROM secciones s JOIN semestres n USING (id_semestre)
           JOIN estatus_secciones e USING (id_estatus_seccion)
           WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo'""", (carrera, contexto.periodo),
    )
    plan = consultar(
        """SELECT s.id_seccion, n.numero_semestre, s.id_turno, s.id_espacio, s.codigo_grupo,
                  m.id_materia, m.nombre_asignatura, m.horas_semanales, m.horas_laboratorio,
                  ms.id_ms, ms.id_docente AS preferido, cm.id_ms IS NOT NULL AS compartida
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
    mixtas = set(secciones_mixtas)
    if not mixtas.issubset(secciones_con_materias):
        raise ValueError("Una sección seleccionada para ambos turnos ya no está activa.")
    for materia in plan:
        materia["ambos_turnos"] = materia["id_seccion"] in mixtas

    docentes = consultar(
        """SELECT d.id_docente, dm.id_materia, t.nombre AS dedicacion,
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
        """SELECT id_espacio, tipo_espacio FROM espacios JOIN estatus_espacios USING (id_estatus_espacio)
           WHERE estatus = 'Activo' AND TRIM(tipo_espacio) NOT IN ('Ambiente', 'Referencia SICEU')
           ORDER BY id_espacio""",
    )
    franjas = consultar(
        """SELECT id_dia, id_bloque, id_turno, numero_bloque, hora_inicio, hora_fin
           FROM dias_semana CROSS JOIN bloques_horas ORDER BY id_dia, hora_inicio""",
    )
    disponibles = consultar(
        """SELECT id_docente, id_dia, id_bloque FROM disponibilidad_docentes
           WHERE id_periodo = %s AND esta_disponible = 1""", (contexto.periodo,),
    )
    from unefa.vistas.restricciones import reglas_modelo
    return plan, docentes, aulas, franjas, disponibles, externos(contexto), reglas_modelo(contexto)


def optimizar(plan, docentes, aulas, franjas, disponibles, ocupadas, reglas=()):
    inicio = monotonic()
    modelo = cp_model.CpModel()
    vars_conflictos = defaultdict(list)
    por_docente = defaultdict(list)
    por_dia_docente = defaultdict(list)
    candidatos = defaultdict(list)
    recursos = {}
    for docente in docentes:
        candidatos[docente["id_materia"]].append(docente["id_docente"])
        recursos[docente["id_docente"]] = docente
    confirmados = {(f["id_docente"], f["id_dia"], f["id_bloque"]) for f in disponibles}
    carga_externa = Counter(f["id_docente"] for f in ocupadas)
    ocupacion_externa = defaultdict(list)
    for f in ocupadas:
        for clase in ("id_docente", "id_espacio"):
            ocupacion_externa[clase, f[clase], f["id_dia"]].append((f["hora_inicio"], f["hora_fin"]))
    por_turno = defaultdict(list)
    por_dia = defaultdict(list)
    for f in franjas:
        por_turno[f["id_turno"]].append(f)
        por_dia[f["id_dia"]].append(f)

    def ocupado(clase, pk, f):
        return any(se_solapan(f["hora_inicio"], f["hora_fin"], desde, hasta)
                   for desde, hasta in ocupacion_externa[clase, pk, f["id_dia"]])

    penalizaciones = []
    preferencias = []
    decisiones = []
    variables_reglas = defaultdict(list)
    por_espacio = defaultdict(list)
    for i, materia in enumerate(plan):
        docente_asignable = candidatos[materia["id_materia"]]
        if not docente_asignable:
            raise ValueError(f"No hay docentes activos, aprobados y habilitados para {materia['nombre_asignatura']}.")
        elecciones_dia = defaultdict(list)
        elecciones = []
        responsables = {d: modelo.NewBoolVar(f"responsable_{i}_{d}") for d in docente_asignable}
        if not materia["compartida"]:
            modelo.AddExactlyOne(list(responsables.values()))
        horas_lab = []
        permitidas = franjas if materia.get("ambos_turnos") else por_turno[materia["id_turno"]]
        for f in permitidas:
            dia, bloque = f["id_dia"], f["id_bloque"]
            posibles_docentes = [
                d for d in docente_asignable if (d, dia, bloque) in confirmados
                and not ocupado("id_docente", d, f)
                and recursos[d]["horas_maximas"] > carga_externa[d]
            ]
            posibles_aulas = [a for a in aulas if not ocupado("id_espacio", a["id_espacio"], f)]
            if not posibles_docentes or not posibles_aulas:
                continue
            clase = modelo.NewBoolVar(f"c_{i}_{dia}_{bloque}")
            vars_conflictos["seccion", materia["id_seccion"], dia, bloque].append(clase)
            elecciones.append(clase)
            elecciones_dia[dia].append(clase)
            if f["id_turno"] != materia["id_turno"]:
                penalizaciones.append(2 * clase)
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
                if materia["id_espacio"]:
                    if materia["id_espacio"] == pk:
                        preferencias.append(var)
                    else:
                        penalizaciones.append((2 + materia["numero_semestre"]) * var)
            modelo.Add(sum(opciones_docente.values()) == clase)
            modelo.Add(sum(opciones_espacio.values()) == clase)
            decisiones.append((materia, f, clase, opciones_docente, opciones_espacio))

        total = materia["horas_semanales"]
        if len(elecciones) < total:
            raise ValueError(f"No hay suficientes bloques para {materia['codigo_grupo']} · {materia['nombre_asignatura']}.")
        modelo.Add(sum(elecciones) == total)
        modelo.Add(sum(horas_lab) >= materia["horas_laboratorio"])
        activos = []
        for dia, variables in elecciones_dia.items():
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
        modelo.Add(sum(variables) <= recursos[docente]["horas_maximas"] - carga_externa[docente])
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
    solver.parameters.max_time_in_seconds = 30
    solver.parameters.num_search_workers = 4
    estado = solver.Solve(modelo)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if estado == cp_model.INFEASIBLE:
            raise ValueError("No hay una solución compatible con las cargas, aulas y disponibilidades actuales.")
        raise ValueError("El motor no encontró una solución dentro del tiempo disponible.")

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


def vista_generar_horario(padre, contexto):
    titulo(padre, "Generar horario", "Crea un borrador para la carrera y el período seleccionados.")
    if contexto.carrera is not None and contexto.periodo is not None:
        verificar_migracion()
    ttk.Label(padre, text="Nombre de la versión").pack(anchor="w")
    nombre = ttk.Entry(padre, width=48)
    nombre.pack(anchor="w", pady=(4, 16))
    nombre.insert(0, "Planificación inicial")
    ttk.Label(padre, text="Secciones que pueden usar ambos turnos (opcional)").pack(anchor="w")
    mixtas = Listbox(padre, selectmode=MULTIPLE, height=6, width=42, exportselection=False,
                     font=("Segoe UI", 10), highlightthickness=1, relief="flat")
    mixtas.pack(anchor="w", pady=(4, 12))
    secciones = consultar(
        """SELECT s.id_seccion, s.codigo_grupo, n.numero_semestre FROM secciones s
           JOIN semestres n USING (id_semestre) JOIN estatus_secciones e USING (id_estatus_seccion)
           WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo'
           ORDER BY n.numero_semestre DESC, s.codigo_grupo""", (contexto.carrera, contexto.periodo),
    ) if contexto.carrera is not None and contexto.periodo is not None else []
    for seccion in secciones:
        mixtas.insert("end", f"{seccion['codigo_grupo']} · {seccion['numero_semestre']}.º semestre")
    estado = ttk.Label(padre, text="", style="Muted.TLabel", wraplength=620)
    resultado = Queue()
    progreso = ttk.Progressbar(padre, mode="indeterminate", length=240)
    pendiente = None

    def al_salir(evento):
        if evento.widget == padre and pendiente is not None:
            padre.after_cancel(pendiente)

    padre.bind("<Destroy>", al_salir, add="+")

    def terminar():
        nonlocal pendiente
        try:
            respuesta = resultado.get_nowait()
        except Empty:
            pendiente = padre.after(150, terminar)
            return
        pendiente = None
        progreso.stop()
        progreso.pack_forget()
        boton.state(["!disabled"])
        if isinstance(respuesta, Exception):
            estado.config(text="Generación pendiente")
            informar_error(padre, respuesta)
            return
        version, celdas = respuesta
        estado.config(text=f"Borrador #{version} guardado con {celdas} bloques. Puedes revisarlo en Horarios.")

    def iniciar():
        nonlocal pendiente
        descripcion = nombre.get().strip()
        if not descripcion or len(descripcion) > 100:
            messagebox.showwarning("Nombre de versión", "Introduce un nombre de 1 a 100 caracteres.", parent=padre)
            return
        boton.state(["disabled"])
        estado.config(text="Validando datos y buscando un horario compatible…")
        progreso.pack(anchor="w", before=estado, pady=(10, 0))
        progreso.start(15)
        ambas = [secciones[i]["id_seccion"] for i in mixtas.curselection()]

        def tarea():
            try:
                filas, metricas = optimizar(*cargar_datos(contexto, ambas))
                resultado.put((guardar_version(contexto, descripcion, filas, metricas), len(filas)))
            except Exception as error:
                resultado.put(error)

        Thread(target=tarea, daemon=True).start()
        pendiente = padre.after(150, terminar)

    boton = ttk.Button(padre, text="Generar borrador", style="Primary.TButton", command=iniciar)
    boton.pack(anchor="w")
    if contexto.carrera is None or contexto.periodo is None:
        boton.state(["disabled"])
        estado.config(text="Selecciona la carrera y el período académico.")
    estado.pack(anchor="w", pady=12)
