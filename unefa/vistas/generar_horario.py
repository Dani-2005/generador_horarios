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

from unefa.asignacion_aulas import AULA_FIJA, ASIGNADOS, capacidad
from unefa.conexion import cerrar_lectura, consultar
from unefa.diagnostico_reparto import ConflictoReparto, comprobar_sesiones, explicar_reparto
from unefa.distribucion import exigir_reparto, exigir_salon_unico
from unefa.distribucion import es_tarde, exigir_continuidad, exigir_jornadas, indicadores, penalizar_jornada, solo_entre_semana
from unefa.distribucion import TERRENO, consolidar_terreno, es_defensa, exigir_defensa, reservar_recursos, rotular_defensa
from unefa.horarios import guardar_version, se_solapan, versiones
from unefa.vigencias import carga_externa, externos
from unefa.vistas.coordinacion import AvisoLaboratorio
from unefa.vistas.interfaz import advertir, mostrar_guardado
from unefa.vistas.interfaz import dialogo, informar_error, titulo
from unefa.vistas.semana import HorarioSemanal
from unefa.vistas.planificacion import verificar_migracion
from unefa.vistas.preparacion import diagnostico, resumen_espacios

PREFERENCIAS = Path(__file__).resolve().parents[2] / ".preferencias"


def firma(datos):
    texto = json.dumps([sorted(json.dumps(f, sort_keys=True, default=str) for f in grupo)
                        for grupo in datos])
    return sha256(("dias-libres-v3:" + texto).encode()).hexdigest()


def distribucion(filas):
    return {(f["id_seccion"], f["id_materia"], f["id_dia"], f["id_bloque"]): f["id_espacio"]
            for f in filas}


def anteriores(contexto, previa):
    guardadas = defaultdict(list)
    for fila in consultar(
        """SELECT c.id_horario_maestro, c.id_seccion, c.id_materia, c.id_dia, c.id_bloque, c.id_espacio
           FROM celdas_horario c JOIN horarios_maestros h USING(id_horario_maestro)
           WHERE h.id_carrera=%s AND h.id_periodo=%s ORDER BY c.id_horario_maestro DESC""",
        (contexto.carrera, contexto.periodo),
    ):
        guardadas[fila["id_horario_maestro"]].append(fila)
    return ([distribucion(previa)] if previa else []) + [distribucion(fs) for fs in guardadas.values()]


def generar(contexto, datos, *, evitar=()):
    plan, docentes, _, franjas, disponibles, ocupadas = datos
    comprobar_sesiones(plan, docentes, franjas, disponibles, ocupadas)
    ruta = PREFERENCIAS / f"horas-{contexto.carrera}-{contexto.periodo}.json"
    clave = firma(datos)
    horas = {}
    anterior = {}
    try:
        guardado = json.loads(ruta.read_text(encoding="utf8"))
        anterior = {(s, m, d, b): aula for s, m, d, b, aula in guardado["horas"]}
        if guardado["firma"] == clave:
            horas = anterior
    except (OSError, ValueError, KeyError, TypeError):
        pass
    filas, metricas = optimizar(*datos, referencia=evitar[0] if evitar else horas, evitar=evitar,
                               anterior=anterior)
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
        f"""SELECT s.id_seccion, n.numero_semestre, base.id_espacio, s.codigo_grupo,
                  m.id_materia, m.nombre_asignatura, m.horas_semanales, m.requiere_laboratorio,
                  ms.id_ms, ms.id_docente AS preferido, a.id_espacio AS id_aula_obligatoria, m.reparto_bloques
           FROM secciones s JOIN estatus_secciones e USING (id_estatus_seccion)
           JOIN semestres n USING (id_semestre) JOIN materias m ON m.id_semestre = s.id_semestre
           LEFT JOIN materia_seccion ms ON ms.id_seccion = s.id_seccion AND ms.id_materia = m.id_materia
           LEFT JOIN espacios base ON base.id_espacio=s.id_espacio AND LOWER(base.tipo_espacio) NOT LIKE '%laboratorio%'
           {AULA_FIJA}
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
        """SELECT d.id_docente, dm.id_materia, t.nombre AS dedicacion, d.requiere_planta_baja, t.horas_maximas AS tope_semanal,
                  CONCAT_WS(' ',d.primer_nombre,d.primer_apellido) AS docente,
                  LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS horas_maximas
           FROM docentes d
           JOIN docentes_materias dm USING (id_docente)
           JOIN tipos_dedicacion t USING (id_dedicacion)
           LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
           JOIN estatus_docentes e USING (id_estatus_docente)
           JOIN materias mat ON mat.id_materia=dm.id_materia
           JOIN semestres sem ON sem.id_semestre=mat.id_semestre
           WHERE sem.id_carrera = %s AND e.estatus = 'Activo'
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


def mejorar_continuidad(completo, solver, estado, decisiones, plantas, recursos):
    """Conserva docentes y horas. Optimiza los espacios de las clases ya programadas."""
    grupos = defaultdict(list)
    semana = defaultdict(lambda: defaultdict(list))
    semestres = {}
    bases = {}
    sesiones = defaultdict(list)
    prioridad = defaultdict(list)
    modelo = cp_model.CpModel()
    for materia, f, clase, docentes, aulas in decisiones:
        if not solver.Value(clase):
            continue
        seccion = materia["id_seccion"]
        docente, elegido = next((pk, var) for pk, var in docentes.items() if solver.Value(var))
        completo.Add(elegido == 1)
        baja = recursos[docente].get("requiere_planta_baja", False)
        actual = next((pk for pk, var in aulas.items() if solver.Value(var)), None)
        semestres[seccion] = materia.get("numero_semestre", 1)
        bases[seccion] = materia.get("id_espacio")
        if actual is None:
            grupos[seccion, f["id_dia"]].append((f, baja, {}, materia))
            continue
        sesiones[seccion, f["id_dia"], materia["id_materia"]].append((f, baja, aulas, materia, actual))

    # Solo las aulas disponibles durante la sesión completa son candidatas.
    reservas = defaultdict(list)
    vinculos = []
    for (seccion, dia, _), bloques in sesiones.items():
        comunes = set.intersection(*(set(aulas) for _, _, aulas, _, _ in bloques))
        if any(baja for _, baja, _, _, _ in bloques):
            comunes = {pk for pk in comunes if plantas[pk] == 1}
        opciones = {pk: modelo.NewBoolVar("aula_sesion") for pk in sorted(comunes)}
        modelo.AddExactlyOne(opciones.values())
        inicio_clase = min(f["hora_inicio"] for f, *_ in bloques)
        fin_clase = max(f["hora_fin"] for f, *_ in bloques)
        for pk, var in opciones.items():
            modelo.AddHint(var, int(pk == bloques[0][4]))
            for desde, hasta, otra in reservas[pk, dia]:
                if se_solapan(inicio_clase, fin_clase, desde, hasta):
                    modelo.AddAtMostOne(var, otra)
            reservas[pk, dia].append((inicio_clase, fin_clase, var))
            vinculos.append((var, bloques[0][2][pk]))
        for f, baja, _, materia, _ in bloques:
            grupos[seccion, dia].append((f, baja, opciones, materia))

    costos = []
    for (seccion, _), bloques in grupos.items():
        bloques.sort(key=lambda b: b[0]["hora_inicio"])
        base = bases[seccion]
        # Flexibilizar la sesión contigua completa, no solo su primer bloque.
        # Una pausa o el patio interrumpen la continuidad entre salones.
        flexibles = set()
        if plantas.get(base) != 1:
            for (a, baja_a, salas_a, ma), (b, baja_b, salas_b, mb) in zip(bloques, bloques[1:]):
                if salas_a and salas_b and a["hora_fin"] == b["hora_inicio"] and (baja_a or baja_b):
                    flexibles.update((ma["id_materia"], mb["id_materia"]))
        anterior = None
        for f, baja, aulas, materia in bloques:
            if not aulas:
                anterior = None
                continue
            priorizar = semestres[seccion] >= 3 and materia["id_materia"] not in flexibles
            if base in aulas and not priorizar:
                costos.append(1 - aulas[base])
            if priorizar and base in aulas:
                prioridad[semestres[seccion]].append(aulas[base])
            for pk, var in aulas.items():
                if priorizar:
                    semana[seccion][pk].append(var)
            aula = sum(pk * var for pk, var in aulas.items())
            # Una ubicación desconocida no da por hecho que se comparte planta.
            planta = sum((plantas[pk] or pk + 2) * var for pk, var in aulas.items())
            if anterior and anterior[0] == f["hora_inicio"]:
                cambio = modelo.NewBoolVar("cambio_aula")
                traslado = modelo.NewBoolVar("cambio_planta")
                modelo.Add(aula == anterior[1]).OnlyEnforceIf(cambio.Not())
                modelo.Add(planta == anterior[2]).OnlyEnforceIf(traslado.Not())
                peso_movilidad = 2 if baja or anterior[3] else 1
                costos.extend((16 * peso_movilidad * cambio, 20 * peso_movilidad * traslado))
            anterior = f["hora_fin"], aula, planta, baja

    # Priorizar el aula base asignada. Si falta, concentrar la semana en un salón.
    # La accesibilidad sigue siendo obligatoria.
    for seccion, salas in semana.items():
        peso = 24 * (semestres[seccion] - 2)
        if bases[seccion] in salas:
            costos.extend(peso * var for pk, variables in salas.items()
                          if pk != bases[seccion] for var in variables)
            continue
        cantidades = [sum(variables) for variables in salas.values()]
        principal = modelo.NewIntVar(0, max(map(len, salas.values())), "bloques_aula_principal")
        modelo.AddMaxEquality(principal, cantidades)
        costos.append(peso * (sum(cantidades) - principal))

    if not costos and not prioridad:
        return solver, estado
    # Mantener la reutilización de salones y el aula base de los primeros semestres.
    por_aula = defaultdict(list)
    for (pk, dia), franjas in reservas.items():
        abierta = modelo.NewBoolVar("abierta")
        modelo.AddMaxEquality(abierta, [var for _, _, var in franjas])
        costos.append(6 * abierta)
        por_aula[pk].append(abierta)
    for dias in por_aula.values():
        usada = modelo.NewBoolVar("usada")
        modelo.AddMaxEquality(usada, dias)
        costos.append(12 * usada)

    # Maximizar primero los bloques en aula base del semestre más avanzado.
    # Cada nivel conserva lo conseguido para los anteriores.
    mejor = None
    for nivel in [*sorted(prioridad, reverse=True), None]:
        if nivel is None:
            modelo.Minimize(sum(costos))
        else:
            objetivo = sum(prioridad[nivel])
            modelo.Maximize(objetivo)
        ajuste = cp_model.CpSolver()
        ajuste.parameters.num_search_workers = 4
        ajuste.parameters.max_time_in_seconds = 2 if nivel is None else 0.8
        if ajuste.Solve(modelo) not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            break
        mejor = ajuste
        if nivel is not None:
            modelo.Add(objetivo >= ajuste.Value(objetivo))
            modelo.ClearHints()
            for var, _ in vinculos:
                modelo.AddHint(var, ajuste.Value(var))
    if mejor is None:
        return solver, estado
    # Revalidar la propuesta con todas las restricciones del modelo original.
    for var, original in vinculos:
        if mejor.Value(var):
            completo.Add(original == 1)
    verificador = cp_model.CpSolver()
    verificador.parameters.max_time_in_seconds = 5
    verificador.parameters.num_search_workers = 4
    if verificador.Solve(completo) in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        return verificador, cp_model.FEASIBLE
    return solver, estado


def penalizar_coincidencias(modelo, decisiones):
    """Cuenta cada par simultáneo sin decidir cuándo se usa el laboratorio."""
    por_bloque = defaultdict(list)
    for materia, franja, clase, _, _ in decisiones:
        if materia.get("requiere_laboratorio"):
            por_bloque[franja["id_dia"], franja["id_bloque"]].append(clase)
    costos = []
    for variables in por_bloque.values():
        if len(variables) < 2:
            continue
        # Para n clases, el máximo de estas rectas es n*(n-1)/2.
        n = sum(variables)
        pares = modelo.NewIntVar(0, len(variables) * (len(variables) - 1) // 2, "pares_laboratorio")
        for k in range(1, len(variables)):
            modelo.Add(pares >= k * n - k * (k + 1) // 2)
        costos.append(150 * pares)
    return costos


def optimizar(plan, docentes, aulas, franjas, disponibles, ocupadas, *, referencia=None, evitar=(),
              anterior=(), _sondeo=None):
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
    solicitudes = []
    for i, materia in enumerate(plan):
        docente_asignable = candidatos[materia["id_materia"]]
        if not docente_asignable:
            raise ValueError(f"No hay docentes activos y habilitados para {materia['nombre_asignatura']}.")
        fija = materia.get("id_aula_obligatoria")
        admitidas = [a for a in aulas if a["id_espacio"] == fija] if fija is not None else aulas
        if not admitidas:
            raise ValueError(f"No hay un salón habilitado para {materia['codigo_grupo']} · {materia['nombre_asignatura']}.")
        if all(recursos[d].get("requiere_planta_baja") for d in docente_asignable):
            if not any(a.get("planta") == 1 for a in admitidas):
                raise ValueError(f"Falta un aula en planta baja para {materia['nombre_asignatura']}.")
        elecciones_dia = defaultdict(list)
        elecciones = []
        responsables = {d: modelo.NewBoolVar(f"responsable_{i}_{d}") for d in docente_asignable}
        modelo.AddExactlyOne(list(responsables.values()))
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
            modelo.Add(sum(opciones_docente.values()) == clase)
            patio = 0
            if candidato:
                patio = modelo.NewBoolVar("terreno_sin_aula")
                sin_aula.append((dia, patio))
            solicitudes.append((posibles_aulas, patio))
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

    def evitar_cruces(conflictos):
        for (tipo, recurso, dia, bloque), variables in conflictos.items():
            modelo.Add(sum(variables) <= 1)
            for otro in franjas_cruzadas[dia, bloque]:
                otras = conflictos.get((tipo, recurso, dia, otro))
                if otras:
                    modelo.Add(sum(variables) + sum(otras) <= 1)

    evitar_cruces(vars_conflictos)
    for docente, variables in por_docente.items():
        modelo.Add(sum(variables) <= recursos[docente]["horas_maximas"] - cargas[docente])
    for (docente, dia), variables in por_dia_docente.items():
        presente = modelo.NewBoolVar(f"asistencia_{docente}_{dia}")
        modelo.AddMaxEquality(presente, variables)
        peso = 6 if recursos[docente]["dedicacion"] == "Tiempo variable" else 2
        penalizaciones.append(peso * presente)

    penalizaciones.extend(penalizar_coincidencias(modelo, decisiones))
    if evitar:
        # El número de bloques semanales está fijado. Cambiar solo el aula o el docente no basta.
        clases = {(m["id_seccion"], m["id_materia"], f["id_dia"], f["id_bloque"]): var
                  for m, f, var, _, _ in decisiones}
        total = sum(m["horas_semanales"] for m in plan)
        # Favorece mover varios bloques sin exigir un porcentaje mínimo de cambios.
        penalizaciones.extend(25 * clases[k] for k in evitar[0] if k in clases)
        for anterior in {frozenset(horario) for horario in evitar}:
            if len(anterior) == total and anterior <= clases.keys():
                modelo.Add(sum(clases[k] for k in anterior) < total)

    # Primero busca horas sin multiplicar cada posibilidad por todas las aulas.
    # En esta pasada solo cuentan los cupos libres. El modelo completo verifica
    # luego cada aula obligatoria, la accesibilidad y las reservas externas.
    if _sondeo is None and not referencia and len(secciones) > 1:
        cupos = defaultdict(list)
        for (_, f, clase, _, _), (_, patio) in zip(decisiones, solicitudes):
            cupos[f["id_dia"], f["id_bloque"]].append(clase - patio)
        for f in franjas:
            libres = sum(not ocupado("id_espacio", pk, f) for pk in plantas)
            modelo.Add(sum(cupos[f["id_dia"], f["id_bloque"]]) <= libres)
        modelo.Minimize(sum(penalizaciones))
        inicial = cp_model.CpSolver()
        inicial.parameters.max_time_in_seconds = 16
        inicial.parameters.num_search_workers = 4
        if inicial.Solve(modelo) in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            referencia = {(m["id_seccion"], m["id_materia"], f["id_dia"], f["id_bloque"]): None
                          for m, f, clase, _, _ in decisiones if inicial.Value(clase)}

    por_espacio = defaultdict(list)
    por_espacio_dia = defaultdict(list)
    aulas_por_bloque = defaultdict(list)
    salas_sesion = defaultdict(lambda: defaultdict(list))
    for i, (decision, solicitud) in enumerate(zip(decisiones, solicitudes)):
        materia, f, clase, opciones_docente, opciones_espacio = decision
        posibles_aulas, patio = solicitud
        dia, bloque = f["id_dia"], f["id_bloque"]
        for espacio in posibles_aulas:
            pk = espacio["id_espacio"]
            var = modelo.NewBoolVar(f"e_{i}_{dia}_{bloque}_{pk}")
            opciones_espacio[pk] = var
            salas_sesion[materia["id_seccion"], materia["id_materia"], dia][pk].append(var)
            por_espacio[pk].append(var)
            por_espacio_dia[pk, dia].append(var)
            aulas_por_bloque["espacio", pk, dia, bloque].append(var)
            if not materia.get("id_aula_obligatoria") and materia["id_espacio"]:
                if materia["id_espacio"] == pk:
                    preferencias.append(var)
                else:
                    penalizaciones.append(var)
        modelo.Add(sum(opciones_espacio.values()) + patio == clase)
        necesita_baja = [var for d, var in opciones_docente.items() if recursos[d].get("requiere_planta_baja")]
        if necesita_baja:
            modelo.Add(sum(necesita_baja) <= patio + sum(var for pk, var in opciones_espacio.items() if plantas[pk] == 1))
    exigir_salon_unico(modelo, salas_sesion)
    evitar_cruces(aulas_por_bloque)
    # Reutilizar aulas en horas libres cuesta menos que abrir otra para cada sección.
    for espacio, variables in por_espacio.items():
        se_usa = modelo.NewBoolVar(f"espacio_utilizado_{espacio}")
        modelo.AddMaxEquality(se_usa, variables)
        penalizaciones.append(12 * se_usa)
    for (espacio, dia), variables in por_espacio_dia.items():
        abierta = modelo.NewBoolVar(f"aula_{espacio}_{dia}")
        modelo.AddMaxEquality(abierta, variables)
        penalizaciones.append(6 * abierta)
    if _sondeo is not None:
        # Mismo modelo completo, sin optimizar ni volver a diagnosticar.
        prueba = cp_model.CpSolver()
        prueba.parameters.num_search_workers = 2
        prueba.parameters.max_time_in_seconds = max(0, min(1.5, _sondeo - monotonic()))
        resultado = prueba.Solve(modelo)
        if resultado == cp_model.INFEASIBLE:
            return False
        return True if resultado in (cp_model.FEASIBLE, cp_model.OPTIMAL) else None

    modelo.Minimize(sum(penalizaciones))
    solver = cp_model.CpSolver()
    # La búsqueda normal reserva parte de los 30 segundos para ajustar aulas.
    solver.parameters.num_search_workers = 4
    estado = cp_model.UNKNOWN
    if referencia:
        # La copia permite descartar una distribución obsoleta sin restringir la búsqueda normal.
        prueba = modelo.clone()
        # Para una alternativa prueba primero a reorganizar parte de las secciones.
        libres = set(sorted(secciones)[::2]) if evitar else set()
        for materia, f, clase, _, opciones in decisiones:
            if materia["id_seccion"] in libres:
                continue
            clave = (materia["id_seccion"], materia["id_materia"], f["id_dia"], f["id_bloque"])
            prueba.Add(clase == int(clave in referencia))
            if referencia.get(clave) in opciones:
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
            if evitar:
                raise ValueError("No hay otra distribución de días y horas que cumpla las reglas actuales.")
            def probar(grupo, disponibilidad, limite):
                return optimizar(grupo, docentes, aulas, franjas, disponibilidad, ocupadas, _sondeo=limite)

            detalle = explicar_reparto(plan, docentes, franjas, disponibles, probar, anterior)
            if detalle:
                raise ConflictoReparto(detalle)
            raise ValueError("No hay una solución compatible. No se pudo aislar una causa única. "
                             "Revisa las cargas y las aulas en Validación de datos. Comprueba si la disponibilidad "
                             "permite reunir dos materias por día, dejar un día libre y reservar un bloque "
                             "para almorzar entre las 12:15 y las 13:45 en jornadas completas.")
        raise ValueError("El motor no encontró una solución dentro del tiempo disponible.")

    solver, estado = mejorar_continuidad(modelo, solver, estado, decisiones, plantas, recursos)
    filas = []
    usados_por_docente = defaultdict(set)
    huecos = 0
    for materia, f, clase, opciones_docente, opciones_espacio in decisiones:
        if not solver.Value(clase):
            continue
        docente = next(pk for pk, var in opciones_docente.items() if solver.Value(var))
        espacio = next((pk for pk, var in opciones_espacio.items() if solver.Value(var)), None)
        filas.append(dict(f, id_seccion=materia["id_seccion"], id_materia=materia["id_materia"],
                          id_docente=docente, id_espacio=espacio, nombre_asignatura=materia["nombre_asignatura"],
                          requiere_laboratorio=materia.get("requiere_laboratorio", False)))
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


def buscar_horario(contexto, cola, otro=False, previa=None):
    try:
        datos = cargar_datos(contexto)
        evitar = anteriores(contexto, previa) if otro else ()
        filas, metricas = generar(contexto, datos, evitar=evitar)
        propuesta = (filas, metricas, indicadores(filas, datos[3]), vista_previa(filas, datos))
        cola.put(("horario", (firma(datos), propuesta)))
    except Exception as error:
        cola.put(("error", error))
    finally:
        cerrar_lectura()


def vista_generar_horario(padre, contexto, navegar, propuestas, ajustes=None):
    titulo(padre, "Generar horarios", "Genera los horarios de todas las secciones y revísalos antes de guardarlos.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    verificar_migracion()
    filas, espacios = diagnostico(contexto)
    pendientes = sum(f["destino"] is not None for f in filas)
    if not filas or pendientes:
        mensaje = (f"Hay {pendientes} filas pendientes de validación.\n{resumen_espacios(filas, espacios)}"
                   if filas else "Crea al menos una sección activa para generar los horarios.")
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
    ttk.Label(pie, text="Nombre del horario").pack(side="left", padx=(0, 8))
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
        libres = 6 - len({b["id_dia"] for b in bloques})
        descanso = "1 día libre" if libres == 1 else f"{libres} días libres"
        resumen.configure(text=f"{len(bloques)} de {len(filas)} bloques · {descanso}")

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
        mostrar_guardado(origen, titulo="Horarios guardados")

    def recibir():
        nonlocal pendiente, propuesta
        pendiente = None
        try:
            tipo, dato = memoria.cola.get_nowait()
        except Empty:
            progreso.step(2)
            pendiente = padre.after(30, recibir)
            return
        memoria.cola = None
        progreso.pack_forget()
        boton.state(["!disabled"])
        if alternativo is not None:
            alternativo.state(["!disabled"])
        if tipo == "error":
            if propuesta:
                presentar()
            estado.configure(text="No se pudo generar el horario.")
            if isinstance(dato, ConflictoReparto):
                advertir("Conflicto en el reparto de horas", str(dato), parent=padre)
            else:
                informar_error(padre, dato)
            return
        memoria.firma_datos, memoria.propuesta = dato
        propuesta = memoria.propuesta
        presentar()

    def presentar():
        if alternativo is not None and not alternativo.winfo_manager():
            alternativo.pack(side="left", padx=(0, 10))
        huecos, manana, tarde, cambios = propuesta[2]
        grupos_por_aula = defaultdict(set)
        for fila in propuesta[0]:
            if fila["id_espacio"] is not None:
                grupos_por_aula[fila["id_espacio"]].add(fila["id_seccion"])
        compartidos = sum(len(grupos) > 1 for grupos in grupos_por_aula.values())
        aviso_lab.actualizar(f for grupo in propuesta[3].values() for f in grupo)
        estado.configure(text=f"Mañana {manana} · Tarde {tarde} · Huecos {huecos} · Cambios de salón {cambios}\n"
                              f"Espacios utilizados {len(grupos_por_aula)} · Compartidos entre secciones {compartidos}")
        seccion.configure(values=sorted(propuesta[3]))
        if memoria.grupo in propuesta[3]:
            seccion.set(memoria.grupo)
        else:
            seccion.current(0)
        mostrar()
        aceptar.state(["!disabled"])

    def iniciar(otro=False):
        nonlocal pendiente
        boton.state(["disabled"])
        if alternativo is not None:
            alternativo.state(["disabled"])
        aceptar.state(["disabled"])
        ampliar_vista.state(["disabled"])
        seccion.configure(values=())
        seccion.set("")
        resumen.configure(text="")
        vista.mostrar([])
        aviso_lab.pack_forget()
        estado.configure(text="Generando horario… Puedes cambiar de pestaña y volver más tarde.")
        progreso.pack(side="left", padx=12)
        if memoria.cola is None:
            memoria.cola = Queue()
            previa = propuesta[0] if otro and propuesta else None
            Thread(target=buscar_horario, args=(contexto, memoria.cola, otro, previa), daemon=True).start()
        pendiente = padre.after(100, recibir)

    seccion.bind("<<ComboboxSelected>>", mostrar)
    boton = ttk.Button(barra, text="Generar horario", style="Primary.TButton", command=iniciar)
    boton.pack(side="left", padx=10)
    alternativo = None
    if contexto.usuario.administrador and ajustes and ajustes.get("otro_horario"):
        alternativo = ttk.Button(barra, text="Generar otro horario", command=lambda: iniciar(True))
        if propuesta or versiones(contexto):
            alternativo.pack(side="left", padx=(0, 10))
    progreso = ttk.Progressbar(barra, mode="indeterminate", length=140)
    aviso_lab = AvisoLaboratorio(barra)
    aceptar = ttk.Button(pie, text="Guardar horarios", style="Primary.TButton", command=guardar)
    aceptar.pack(side="right", padx=(10, 0))
    aceptar.state(["disabled"])
    if memoria.cola is not None:
        iniciar()
    elif propuesta:
        presentar()
