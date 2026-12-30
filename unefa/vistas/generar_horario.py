"""Generación de horarios a partir del modelo UNEFA."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic
from tkinter import StringVar, ttk

from mysql.connector import Error
from ortools.sat.python import cp_model

from unefa.asignacion_aulas import ASIGNADOS, capacidad
from unefa.conexion import cerrar_lectura, consultar
from unefa.distribucion import exigir_reparto
from unefa.distribucion import es_tarde, exigir_continuidad, exigir_jornadas, indicadores, penalizar_jornada, solo_entre_semana
from unefa.distribucion import TERRENO, consolidar_terreno, es_defensa, exigir_defensa, reservar_recursos, rotular_defensa
from unefa.horarios import guardar_version, se_solapan
from unefa.vigencias import carga_externa, externos
from unefa.vistas.interfaz import advertir, mostrar_guardado
from unefa.vistas.interfaz import dialogo, informar_error, titulo
from unefa.vistas.semana import HorarioSemanal
from unefa.vistas.planificacion import verificar_migracion
from unefa.vistas.preparacion import diagnostico

PREFERENCIAS = Path(__file__).resolve().parents[2] / ".preferencias"


def firma(datos):
    texto = json.dumps([sorted(json.dumps(f, sort_keys=True, default=str) for f in grupo)
                        for grupo in datos])
    return sha256(texto.encode()).hexdigest()


def generar(contexto, datos):
    ruta = PREFERENCIAS / f"horas-{contexto.carrera}-{contexto.periodo}.json"
    clave = firma(datos)
    horas = {}
    try:
        guardado = json.loads(ruta.read_text(encoding="utf8"))
        if guardado["firma"] == clave:
            horas = {(s, m, d, b): aula for s, m, d, b, aula in guardado["horas"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    filas, metricas = optimizar(*datos, referencia=horas)
    nuevas = [[f["id_seccion"], f["id_materia"], f["id_dia"], f["id_bloque"], f["id_espacio"]]
              for f in filas]
    try:
        ruta.parent.mkdir(exist_ok=True)
        ruta.write_text(json.dumps({"firma": clave, "horas": nuevas}), encoding="utf8")
    except OSError:
        pass
    return filas, metricas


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
                  ms.id_ms, ms.id_docente AS preferido, ms.id_aula_obligatoria, ms.reparto_bloques
           FROM secciones s JOIN estatus_secciones e USING (id_estatus_seccion)
           JOIN semestres n USING (id_semestre) JOIN materias m ON m.id_semestre = s.id_semestre
           LEFT JOIN materia_seccion ms ON ms.id_seccion = s.id_seccion AND ms.id_materia = m.id_materia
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
                  LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS horas_maximas
           FROM docentes d
           JOIN docentes_materias dm USING (id_docente)
           JOIN tipos_dedicacion t USING (id_dedicacion)
           LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
           JOIN estatus_docentes e USING (id_estatus_docente)
           JOIN materias mat ON mat.id_materia=dm.id_materia
           JOIN semestres sem ON sem.id_semestre=mat.id_semestre
           WHERE sem.id_carrera = %s AND e.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1
           ORDER BY t.horas_maximas, d.id_docente""", (contexto.periodo, carrera),
    )
    aulas = consultar(
        "SELECT id_espacio, tipo_espacio, planta, nombre_ubicacion " + ASIGNADOS + " ORDER BY id_espacio",
        (carrera, contexto.periodo),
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
    return plan, docentes, aulas, franjas, disponibles, externos(contexto)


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
            if not any(solver.Value(var) for var in aulas.values()):
                anterior = None
                continue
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


def optimizar(plan, docentes, aulas, franjas, disponibles, ocupadas, *, referencia=None):
    inicio = monotonic()
    modelo = cp_model.CpModel()
    vars_conflictos = defaultdict(list)
    materias_dia = defaultdict(list)
    unicos = defaultdict(list)
    compartidos = defaultdict(list)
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
            ocupacion_externa[clase, f[clase], f["id_dia"]].append(f)
    por_dia = defaultdict(list)
    for f in franjas:
        por_dia[f["id_dia"]].append(f)

    def ocupado(clase, pk, f):
        return any(not otra.get("terreno") and se_solapan(
            f["hora_inicio"], f["hora_fin"], otra["hora_inicio"], otra["hora_fin"])
            for otra in ocupacion_externa[clase, pk, f["id_dia"]])

    reservas_externas = set()
    for otra in ocupadas:
        if otra.get("terreno"):
            reservas_externas.add(("docente", otra["id_docente"], otra["id_dia"], otra["id_bloque"]))
    terreno_externo = {("docente", f["id_docente"], f["id_dia"], f["id_bloque"])
                       for f in ocupadas if f.get("terreno_fijo")}

    penalizaciones = []
    preferencias = []
    decisiones = []
    por_espacio = defaultdict(list)
    por_espacio_dia = defaultdict(list)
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
        modelo.AddExactlyOne(list(responsables.values()))
        horas_lab = []
        reservas = []
        sin_aula = []
        sin_sabado = solo_entre_semana(materia)
        for f in franjas:
            dia, bloque = f["id_dia"], f["id_bloque"]
            if dia == 6 and sin_sabado:
                continue
            posibles_docentes = [
                d for d in docente_asignable if (d, dia, bloque) in confirmados
                and not ocupado("id_docente", d, f)
                and (recursos[d]["horas_maximas"] > cargas[d] or ("docente", d, dia, bloque) in terreno_externo)
            ]
            posibles_aulas = [a for a in admitidas if not ocupado("id_espacio", a["id_espacio"], f)]
            candidato = es_defensa(materia) and dia in (2, 4) and (f["hora_inicio"], f["hora_fin"]) in TERRENO
            if not posibles_docentes or (not posibles_aulas and not candidato):
                continue
            clase = modelo.NewBoolVar(f"c_{i}_{dia}_{bloque}")
            vars_conflictos["seccion", materia["id_seccion"], dia, bloque].append(clase)
            elecciones.append(clase)
            elecciones_dia[dia].append((f, clase))
            if es_tarde(f):
                # Una tarde pesa más que un hueco corto o un cambio de aula.
                penalizaciones.append((1000 if dia == 6 else 100) * clase)
            if materia["horas_semanales"] == 1:
                unicos[materia["id_seccion"], dia, bloque].append(clase)
            opciones_docente = {}
            opciones_espacio = {}
            for docente in posibles_docentes:
                var = modelo.NewBoolVar(f"d_{i}_{dia}_{bloque}_{docente}")
                opciones_docente[docente] = var
                modelo.Add(var <= responsables[docente])
                reservas.append((("docente", docente, dia, bloque), var, f))
                por_dia_docente[docente, dia].append(var)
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
                por_espacio_dia[pk, dia].append(var)
                vars_conflictos["espacio", pk, dia, bloque].append(var)
                if "laboratorio" in espacio["tipo_espacio"].casefold():
                    horas_lab.append(var)
                if not materia.get("id_aula_obligatoria") and materia["id_espacio"]:
                    if materia["id_espacio"] == pk:
                        preferencias.append(var)
                    else:
                        penalizaciones.append(var)
            modelo.Add(sum(opciones_docente.values()) == clase)
            patio = 0
            if candidato:
                patio = modelo.NewBoolVar("terreno_sin_aula")
                sin_aula.append((dia, patio))
            modelo.Add(sum(opciones_espacio.values()) + patio == clase)
            necesita_baja = [var for d, var in opciones_docente.items() if recursos[d].get("requiere_planta_baja")]
            if necesita_baja:
                modelo.Add(sum(necesita_baja) <= patio + sum(var for pk, var in opciones_espacio.items() if plantas[pk] == 1))
            decisiones.append((materia, f, clase, opciones_docente, opciones_espacio))

        total = materia["horas_semanales"]
        terreno = exigir_defensa(modelo, materia, elecciones_dia)
        for dia, patio in sin_aula:
            modelo.Add(patio == terreno.get(dia, 0))
        for clave, var, franja in reservas:
            sesion = terreno.get(franja["id_dia"]) if (franja["hora_inicio"], franja["hora_fin"]) in TERRENO else None
            reservar_recursos(modelo, vars_conflictos, compartidos, clave, var, sesion)
        if len(elecciones) < total:
            raise ValueError(f"No hay suficientes bloques para {materia['codigo_grupo']} · {materia['nombre_asignatura']}.")
        modelo.Add(sum(elecciones) == total)
        modelo.Add(sum(horas_lab) >= materia["horas_laboratorio"])
        activos = []
        cantidades = []
        for dia, opciones in elecciones_dia.items():
            exigir_continuidad(modelo, opciones)
            variables = [var for _, var in opciones]
            cantidades.append(sum(variables))
            activo = modelo.NewBoolVar(f"dia_{i}_{dia}")
            modelo.AddMaxEquality(activo, variables)
            materias_dia[materia["id_seccion"], dia].append(activo)
            if total > 1:
                modelo.Add(sum(variables) >= 2 * activo)
            activos.append(activo)
            exceso = modelo.NewIntVar(0, total, f"exceso_{i}_{dia}")
            modelo.Add(exceso >= sum(variables) - (total + 1) // 2)
            penalizaciones.append(7 * exceso)
        exigir_reparto(modelo, materia, cantidades)
        dias_extra = modelo.NewIntVar(0, len(activos), f"dias_extra_{i}")
        modelo.Add(dias_extra >= sum(activos) - min(total, 2))
        penalizaciones.append(5 * dias_extra)

    # Una reserva externa de terreno excluye clases individuales en ese recurso.
    for clave in reservas_externas:
        modelo.Add(sum(vars_conflictos[clave]) == 0)
    conjuntos = consolidar_terreno(modelo, vars_conflictos, compartidos)
    for clave, variables in vars_conflictos.items():
        modelo.Add(sum(variables) <= 1)
        if clave[0] == "docente" and clave not in terreno_externo:
            por_docente[clave[1]].extend(variables)
            if clave in conjuntos:
                penalizaciones.append(3 * conjuntos[clave])
    secciones = {m["id_seccion"] for m in plan}
    exigir_jornadas(modelo, materias_dia)
    penalizaciones.append(penalizar_jornada(modelo, vars_conflictos, secciones, por_dia, unicos))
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
    # Reutilizar aulas en horas libres cuesta menos que abrir otra para cada sección.
    for espacio, variables in por_espacio.items():
        se_usa = modelo.NewBoolVar(f"espacio_utilizado_{espacio}")
        modelo.AddMaxEquality(se_usa, variables)
        penalizaciones.append(12 * se_usa)
    for (espacio, dia), variables in por_espacio_dia.items():
        abierta = modelo.NewBoolVar(f"aula_{espacio}_{dia}")
        modelo.AddMaxEquality(abierta, variables)
        penalizaciones.append(6 * abierta)
    for docente, variables in por_docente.items():
        modelo.Add(sum(variables) <= recursos[docente]["horas_maximas"] - cargas[docente])
    for (docente, dia), variables in por_dia_docente.items():
        presente = modelo.NewBoolVar(f"asistencia_{docente}_{dia}")
        modelo.AddMaxEquality(presente, variables)
        peso = 6 if recursos[docente]["dedicacion"] == "Tiempo variable" else 2
        penalizaciones.append(peso * presente)

    modelo.Minimize(sum(penalizaciones))
    solver = cp_model.CpSolver()
    # La búsqueda normal reserva parte de los 30 segundos para ajustar aulas.
    solver.parameters.max_time_in_seconds = 25
    solver.parameters.num_search_workers = 4
    estado = cp_model.UNKNOWN
    if referencia:
        # La copia permite descartar una distribución obsoleta sin restringir la búsqueda normal.
        prueba = modelo.clone()
        for materia, f, clase, _, opciones in decisiones:
            clave = (materia["id_seccion"], materia["id_materia"], f["id_dia"], f["id_bloque"])
            prueba.Add(clase == int(clave in referencia))
            if clave in referencia:
                for pk, var in opciones.items():
                    prueba.Add(var == int(pk == referencia[clave]))
        solver.parameters.max_time_in_seconds = 5
        estado = solver.Solve(prueba)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        solver.parameters.max_time_in_seconds = 25
        estado = solver.Solve(modelo)
    elif estado == cp_model.OPTIMAL:
        # Solo se probó la optimalidad con las horas de referencia.
        estado = cp_model.FEASIBLE
    if estado == cp_model.UNKNOWN:
        # Si se agotó el tiempo, cambia la estrategia sin relajar las reglas.
        solver.parameters.max_time_in_seconds = 60
        solver.parameters.symmetry_level = 0
        solver.parameters.cp_model_probing_level = 0
        solver.parameters.linearization_level = 0
        solver.parameters.stop_after_first_solution = True
        estado = solver.Solve(modelo)
    if estado not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if estado == cp_model.INFEASIBLE:
            raise ValueError("No hay una solución compatible. Revisa la distribución de horas, la disponibilidad, las aulas y la carga docente. "
                             "Cada día de clase requiere dos materias, sesiones de al menos dos bloques "
                             "(salvo materias de un bloque semanal) y pausas de máximo dos bloques. "
                             "En jornadas completas debe quedar libre 12:15–13:00 o 13:00–13:45 para almorzar.")
        raise ValueError("El motor no encontró una solución dentro del tiempo disponible.")

    solver, estado = mejorar_continuidad(modelo, solver, estado, decisiones, plantas, penalizaciones, inicio)
    filas = []
    usados_por_docente = defaultdict(set)
    huecos = 0
    for materia, f, clase, opciones_docente, opciones_espacio in decisiones:
        if not solver.Value(clase):
            continue
        docente = next(pk for pk, var in opciones_docente.items() if solver.Value(var))
        espacio = next((pk for pk, var in opciones_espacio.items() if solver.Value(var)), None)
        filas.append(dict(f, id_seccion=materia["id_seccion"], id_materia=materia["id_materia"],
                          id_docente=docente, id_espacio=espacio, nombre_asignatura=materia["nombre_asignatura"]))
        usados_por_docente[docente, f["id_dia"], f["id_turno"]].add(f["numero_bloque"])
    rotular_defensa(filas)
    for bloques in usados_por_docente.values():
        huecos += max(bloques) - min(bloques) + 1 - len(bloques)
    usos = {(f["id_espacio"], f["id_dia"], f["id_bloque"]) for f in filas if f["id_espacio"] is not None}
    capacidad_horaria = len({aula for aula, _, _ in usos}) * len(franjas)
    metricas = (monotonic() - inicio, solver.StatusName(estado),
                sum(solver.Value(var) for var in preferencias), huecos,
                100 * len(usos) / capacidad_horaria if capacidad_horaria else 0)
    return filas, metricas


def vista_previa(filas, datos):
    plan, docentes, aulas = datos[:3]
    grupos = {f["id_seccion"]: f["codigo_grupo"] for f in plan}
    materias = {f["id_materia"]: f["nombre_asignatura"] for f in plan}
    nombres = {d["id_docente"]: d["docente"] for d in docentes}
    salones = {a["id_espacio"]: a["nombre_ubicacion"] for a in aulas}
    salones[None] = "Patio"
    detalle = defaultdict(list)
    for f in sorted(filas, key=lambda f: (f["id_dia"], f["hora_inicio"])):
        grupo = grupos[f["id_seccion"]]
        detalle[grupo].append(dict(f, codigo_grupo=grupo, nombre_asignatura=materias[f["id_materia"]],
                                   docente=nombres[f["id_docente"]], nombre_ubicacion=salones[f["id_espacio"]]))
    for bloques in detalle.values():
        rotular_defensa(bloques)
    return detalle


@dataclass
class EstadoGeneracion:
    propuesta: tuple | None = None
    firma_datos: str = ""
    grupo: str = ""
    nombre: str = "Planificación inicial"
    cola: Queue | None = None


def buscar_horario(contexto, cola):
    try:
        datos = cargar_datos(contexto)
        filas, metricas = generar(contexto, datos)
        propuesta = (filas, metricas, indicadores(filas, datos[3]), vista_previa(filas, datos))
        cola.put(("horario", (firma(datos), propuesta)))
    except Exception as error:
        cola.put(("error", error))
    finally:
        cerrar_lectura()


def vista_generar_horario(padre, contexto, navegar, propuestas):
    titulo(padre, "Generar horarios", "Genera el horario de todas las secciones y revísalo antes de guardar el borrador.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    verificar_migracion()
    filas, espacios = diagnostico(contexto)
    pendientes = sum(f["destino"] is not None for f in filas)
    if not filas or pendientes:
        mensaje = (f"Hay {pendientes} filas pendientes de validación. Resuélvelas para generar un borrador."
                   if filas else "Crea al menos una sección activa para generar un borrador.")
        ttk.Label(padre, text=mensaje, wraplength=620).pack(anchor="w", pady=(0, 12))
        destino = "Validación de datos" if filas else "Secciones"
        ttk.Button(padre, text=f"Ir a {destino}", style="Primary.TButton",
                   command=lambda: navegar(destino)).pack(anchor="w")
        return
    demanda, cupos = capacidad(filas, espacios)
    if demanda > cupos:
        ttk.Label(padre, text=f"Faltan al menos {demanda - cupos} bloques de espacio por semana. "
                              "Solicita más aulas al superadministrador.", wraplength=720).pack(anchor="w")
        if contexto.usuario.administrador:
            ttk.Button(padre, text="Asignación de aulas", command=lambda: navegar("Asignación de aulas")).pack(anchor="w")
        return
    ttk.Label(padre, text=f"{espacios['total']} espacios asignados · {demanda} bloques de clase en aula "
                          f"de {cupos} posibles por semana antes de descontar otras ocupaciones.",
              style="Muted.TLabel", wraplength=820).pack(anchor="w", pady=(0, 8))
    clave = (contexto.carrera, contexto.periodo)
    memoria = propuestas.setdefault(clave, EstadoGeneracion())
    barra = ttk.Frame(padre)
    barra.pack(fill="x")
    estado = ttk.Label(padre, text="Se dará prioridad a las clases de la mañana.",
                       style="Muted.TLabel", wraplength=700)
    estado.pack(anchor="w", pady=(8, 6))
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
    texto_nombre = StringVar(pie, value=memoria.nombre)
    nombre = ttk.Entry(pie, width=25, textvariable=texto_nombre)
    nombre.pack(side="left", fill="x", expand=True)
    vista = HorarioSemanal(padre)
    vista.pack(fill="both", expand=True)
    propuesta = memoria.propuesta

    def ampliar():
        if not propuesta:
            return
        grupo = seccion.get()
        ventana, cuerpo = dialogo(padre, f"Horario semanal · {grupo}")
        ancho = min(1250, int(padre.winfo_screenwidth() * 0.92))
        alto = min(850, int(padre.winfo_screenheight() * 0.84))
        ventana.geometry(f"{ancho}x{alto}")
        semana = HorarioSemanal(cuerpo)
        semana.pack(fill="both", expand=True)
        semana.mostrar(propuesta[3][grupo])
        ventana.bind("<Escape>", lambda _: ventana.destroy())

    ampliar_vista = ttk.Button(controles, text="Ampliar", command=ampliar)
    ampliar_vista.pack(side="right", padx=4)
    ampliar_vista.state(["disabled"])
    pendiente = None

    def salir(evento):
        if evento.widget == padre:
            memoria.nombre = texto_nombre.get()
            if pendiente is not None:
                padre.after_cancel(pendiente)

    padre.bind("<Destroy>", salir, add="+")

    def mostrar(*_):
        if not propuesta:
            return
        filas, _, _, detalle = propuesta
        memoria.grupo = seccion.get()
        bloques = detalle[seccion.get()]
        vista.mostrar(bloques)
        ampliar_vista.state(["!disabled"])
        resumen.configure(text=f"{len(bloques)} de {len(filas)} bloques")

    def guardar():
        if not propuesta:
            return
        descripcion = nombre.get().strip()
        if not descripcion or len(descripcion) > 100:
            advertir("Nombre de versión", "Introduce un nombre de 1 a 100 caracteres.", parent=padre)
            return
        filas, metricas, _, _ = propuesta
        try:
            if firma(cargar_datos(contexto)) != memoria.firma_datos:
                advertir("Datos modificados", "Los datos de planificación cambiaron. Genera el horario de nuevo antes de guardarlo.", parent=padre)
                return
            guardar_version(contexto, descripcion, filas, metricas)
        except (Error, ValueError) as error:
            informar_error(padre, error)
            return
        propuestas.pop(clave, None)
        origen = padre.winfo_toplevel()
        navegar("Horarios generados")
        mostrar_guardado(origen, titulo="Borrador guardado")

    def recibir():
        nonlocal pendiente, propuesta
        pendiente = None
        try:
            tipo, dato = memoria.cola.get_nowait()
        except Empty:
            pendiente = padre.after(100, recibir)
            return
        memoria.cola = None
        progreso.stop()
        progreso.pack_forget()
        boton.state(["!disabled"])
        if tipo == "error":
            if propuesta:
                presentar()
            estado.configure(text="No se pudo generar el horario.")
            informar_error(padre, dato)
            return
        memoria.firma_datos, memoria.propuesta = dato
        propuesta = memoria.propuesta
        presentar()

    def presentar():
        huecos, manana, tarde, cambios = propuesta[2]
        grupos_por_aula = defaultdict(set)
        for fila in propuesta[0]:
            if fila["id_espacio"] is not None:
                grupos_por_aula[fila["id_espacio"]].add(fila["id_seccion"])
        compartidos = sum(len(grupos) > 1 for grupos in grupos_por_aula.values())
        estado.configure(text=f"Mañana {manana} · Tarde {tarde} · Huecos {huecos} · Cambios de salón {cambios}\n"
                              f"Espacios utilizados {len(grupos_por_aula)} · Compartidos entre secciones {compartidos}")
        seccion.configure(values=sorted(propuesta[3]))
        if memoria.grupo in propuesta[3]:
            seccion.set(memoria.grupo)
        else:
            seccion.current(0)
        mostrar()
        aceptar.state(["!disabled"])

    def iniciar():
        nonlocal pendiente
        boton.state(["disabled"])
        aceptar.state(["disabled"])
        ampliar_vista.state(["disabled"])
        seccion.configure(values=())
        seccion.set("")
        resumen.configure(text="")
        vista.mostrar([])
        estado.configure(text="Generando horario… Puedes cambiar de pestaña y volver más tarde.")
        progreso.pack(side="left", padx=12)
        progreso.start(15)
        if memoria.cola is None:
            memoria.cola = Queue()
            Thread(target=buscar_horario, args=(contexto, memoria.cola), daemon=True).start()
        pendiente = padre.after(100, recibir)

    seccion.bind("<<ComboboxSelected>>", mostrar)
    boton = ttk.Button(barra, text="Generar horario", style="Primary.TButton", command=iniciar)
    boton.pack(side="left", padx=10)
    progreso = ttk.Progressbar(barra, mode="indeterminate", length=140)
    aceptar = ttk.Button(pie, text="Guardar como borrador", style="Primary.TButton", command=guardar)
    aceptar.pack(side="right", padx=(10, 0))
    aceptar.state(["disabled"])
    if memoria.cola is not None:
        iniciar()
    elif propuesta:
        presentar()
