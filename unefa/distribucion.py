"""Reglas de jornada y métricas del horario."""
import re
from collections import defaultdict
from datetime import timedelta


MAX_HUECO = 2
MAX_DIAS_CLASE = 5
MAX_BLOQUES_MATERIA_DIA = 4
PATRON_MATEMATICA = r"^matem[áa]ticas? +(i{1,3}|[123])$"


def es_matematica(fila):
    nombre = (fila.get("nombre_asignatura") or "").strip().casefold()
    return bool(re.match(PATRON_MATEMATICA, nombre))


def exigir_jornadas(modelo, materias_dia):
    """Por sección, cada día libre tiene cero materias y cada día lectivo al menos dos."""
    for activas in materias_dia.values():
        modelo.Add(sum(activas) != 1)


def costo_semana(modelo, dias):
    """De lunes a sábado, reserva un día libre y favorece un segundo."""
    if len(dias) < MAX_DIAS_CLASE:
        return 0
    quinto = modelo.NewBoolVar("quinto_dia")
    modelo.Add(sum(dias) <= MAX_DIAS_CLASE - 1 + quinto)
    return 800 * quinto


def verificar_jornadas(filas):
    jornadas = defaultdict(list)
    totales = defaultdict(int)
    for f in filas:
        jornadas[f["id_seccion"], f["id_dia"]].append(f)
        totales[f["id_seccion"], f["id_materia"]] += 1
    for seccion in {s for s, _ in jornadas}:
        if sum(s == seccion for s, _ in jornadas) > MAX_DIAS_CLASE:
            raise ValueError("Cada sección necesita al menos un día libre de lunes a sábado.")
    for (seccion, _), clases in jornadas.items():
        verificar_almuerzo(clases)
        clases.sort(key=lambda f: f["hora_inicio"])
        materias = defaultdict(int)
        for f in clases:
            materias[f["id_materia"]] += 1
        if len(materias) < 2:
            raise ValueError("Cada sección necesita al menos dos materias distintas por día de clase.")
        for i, f in enumerate(clases):
            materia = f["id_materia"]
            if materias[materia] == 1:
                if totales[seccion, materia] > 1:
                    raise ValueError("Cada materia necesita al menos dos bloques consecutivos por día.")
                if not ((i and clases[i-1]["hora_fin"] == f["hora_inicio"]) or
                        (i+1 < len(clases) and clases[i+1]["hora_inicio"] == f["hora_fin"])):
                    raise ValueError("Una materia de un bloque semanal debe ir pegada a otra clase.")
            if i:
                pausa = f["hora_inicio"] - clases[i-1]["hora_fin"]
                minutos = pausa.total_seconds() / 60 if isinstance(pausa, timedelta) else pausa
                if minutos > 45 * MAX_HUECO:
                    raise ValueError("Una sección no puede tener más de dos bloques libres consecutivos.")


TERRENO = {(timedelta(minutes=m), timedelta(minutes=m+45)) for m in (420, 465)}
AVISO_DEFENSA = ("Defensa Integral requiere dos bloques consecutivos de terreno el martes o jueves "
                 "de 07:00 a 08:30 y dos de teoría en otro día de lunes a sábado.")


def es_defensa(fila):
    return fila.get("nombre_asignatura", "").strip().casefold().startswith("defensa integral")


def solo_entre_semana(fila):
    return es_matematica(fila)


def leer_reparto(materia, texto):
    """Devuelve las cantidades escritas, () para automático y None si no son válidas."""
    if not texto:
        return ()
    if es_defensa(materia) or not re.fullmatch(r"[0-9]{1,2}(?:[+][0-9]{1,2}){0,5}", texto):
        return None
    partes = tuple(map(int, texto.split("+")))
    if len(partes) > MAX_DIAS_CLASE:
        return None
    if sum(partes) != materia["horas_semanales"] or any(not 2 <= n <= MAX_BLOQUES_MATERIA_DIA for n in partes):
        return None
    return partes


def exigir_reparto(modelo, materia, cantidades):
    clave = materia.get("reparto_bloques")
    if not clave:
        return
    partes = leer_reparto(materia, clave)
    if not partes or len(partes) > len(cantidades):
        raise ValueError(f"{materia['codigo_grupo']} · {materia['nombre_asignatura']}. "
                         f"Revisa el reparto {clave} y los días disponibles.")
    # Cada sesión ocupa un día distinto. El motor decide el orden.
    opciones = []
    for bloques in partes:
        dias = [modelo.NewBoolVar("") for _ in cantidades]
        modelo.AddExactlyOne(dias)
        opciones.append(dias)
    for cantidad, sesiones in zip(cantidades, zip(*opciones)):
        modelo.AddAtMostOne(sesiones)
        modelo.Add(cantidad == sum(n * var for n, var in zip(partes, sesiones)))


def exigir_defensa(modelo, materia, jornadas):
    """La continuidad diaria ya está impuesta. Cada sesión ocupa dos bloques."""
    if not es_defensa(materia):
        return {}
    if materia["horas_semanales"] != 4:
        raise ValueError(AVISO_DEFENSA)
    posibles = {}
    for dia, opciones in jornadas.items():
        modelo.Add(sum(v for _, v in opciones) == 2 * modelo.NewBoolVar("sesion_defensa"))
        if dia in (2, 4):
            franjas = {(f["hora_inicio"], f["hora_fin"]): v for f, v in opciones}
            if TERRENO.issubset(franjas):
                terreno = modelo.NewBoolVar("terreno")
                for hora in TERRENO:
                    modelo.Add(franjas[hora] >= terreno)
                if dia == 2:
                    modelo.Add(terreno >= sum(franjas[h] for h in TERRENO) - 1)
                posibles[dia] = terreno
    if not posibles:
        raise ValueError(AVISO_DEFENSA)
    modelo.Add(sum(posibles.values()) == 1)
    return posibles


def reservar_recursos(modelo, conflictos, compartidos, clave, variable, terreno):
    """Separa el uso individual del uso simultáneo de un recurso en terreno."""
    if terreno is None:
        conflictos[clave].append(variable)
        return
    conjunto = modelo.NewBoolVar("uso_terreno")
    modelo.AddMinEquality(conjunto, [variable, terreno])
    conflictos[clave].append(variable - conjunto)
    compartidos[clave].append(conjunto)


def consolidar_terreno(modelo, conflictos, compartidos):
    conjuntos = {}
    for clave, usos in compartidos.items():
        ocupado = modelo.NewBoolVar("terreno_compartido")
        modelo.AddMaxEquality(ocupado, usos)
        conflictos[clave].append(ocupado)
        conjuntos[clave] = ocupado
    return conjuntos


def sesiones_defensa(filas):
    cursos = defaultdict(lambda: defaultdict(list))
    for f in filas:
        if es_defensa(f):
            cursos[f["id_seccion"], f["id_materia"]][f["id_dia"]].append(f)
    for dias in cursos.values():
        # Si ambas mañanas coinciden, el martes es terreno y el jueves teoría.
        terreno = next((d for d in (2, 4) if d in dias and
                        {(f["hora_inicio"], f["hora_fin"]) for f in dias[d]} == TERRENO), None)
        yield dias, terreno if len(dias) == 2 and all(len(fs) == 2 for fs in dias.values()) else None


def rotular_defensa(filas):
    """Conserva el nombre del pénsum para los selectores y los horarios antiguos sin división."""
    for dias, terreno in sesiones_defensa(filas):
        if terreno is not None:
            for dia, sesion in dias.items():
                parte = "terreno" if dia == terreno else "teoría"
                for f in sesion:
                    f["terreno"] = dia == terreno
                    f["nombre_clase"] = f"{f['nombre_asignatura']} ({parte})"





def verificar_continuidad(filas):
    for fila in filas:
        if fila["id_dia"] == 6 and solo_entre_semana(fila):
            raise ValueError(f"{fila['nombre_asignatura']} solo puede programarse de lunes a viernes.")
    for _, terreno in sesiones_defensa(filas):
        if terreno is None:
            raise ValueError(AVISO_DEFENSA)
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["id_seccion"], f["id_materia"], f["id_dia"]].append(f)
    for bloques in grupos.values():
        if len(bloques) > MAX_BLOQUES_MATERIA_DIA:
            materia = bloques[0].get("nombre_asignatura", "La materia")
            raise ValueError(f"{materia} no puede superar {MAX_BLOQUES_MATERIA_DIA} bloques por día en la misma sección.")
        bloques.sort(key=lambda f: f["hora_inicio"])
        if any(a["hora_fin"] != b["hora_inicio"] for a, b in zip(bloques, bloques[1:])):
            raise ValueError("Los bloques de una materia en el mismo día deben ser consecutivos, sin pausas.")
        if len({f.get("id_espacio") for f in bloques}) > 1:
            materia = bloques[0].get("nombre_asignatura", "La clase")
            raise ValueError(f"{materia} debe conservar el mismo salón durante toda la sesión.")


def exigir_salon_unico(modelo, sesiones):
    """Cada sesión diaria puede utilizar a lo sumo un salón, aunque cambie de hora."""
    for aulas in sesiones.values():
        if len(aulas) < 2:
            continue
        usadas = []
        for variables in aulas.values():
            uso = modelo.NewBoolVar("salon_sesion")
            modelo.AddMaxEquality(uso, variables)
            usadas.append(uso)
        modelo.AddAtMostOne(usadas)


def exigir_continuidad(modelo, opciones):
    """Cada materia de una sección puede comenzar una sola vez en un día."""
    modelo.Add(sum(clase for _, clase in opciones) <= MAX_BLOQUES_MATERIA_DIA)
    inicios = []
    anterior, fin = 0, None
    for franja, clase in sorted(opciones, key=lambda par: par[0]["hora_inicio"]):
        if fin != franja["hora_inicio"]:
            inicios.append(clase)
        else:
            inicio = modelo.NewBoolVar("inicio_clase")
            modelo.Add(inicio >= clase - anterior)
            inicios.append(inicio)
        anterior, fin = clase, franja["hora_fin"]
    modelo.Add(sum(inicios) <= 1)


INICIO_ALMUERZO = 12 * 60 + 15
FIN_ALMUERZO = INICIO_ALMUERZO + 90


def minuto(franja):
    hora = franja["hora_inicio"]
    return hora.total_seconds() / 60 if isinstance(hora, timedelta) else hora


def verificar_almuerzo(clases):
    """Comprueba una sección en un solo día, incluidas las clases que no se movieron."""
    horas = {minuto(f) for f in clases}
    if (horas and min(horas) < INICIO_ALMUERZO and max(horas) >= FIN_ALMUERZO
            and {INICIO_ALMUERZO, INICIO_ALMUERZO + 45} <= horas):
        raise ValueError("Deja libre el almuerzo de 12:15 a 13:00 o de 13:00 a 13:45.")


def exigir_almuerzo(modelo, orden, ocupacion, costos=None):
    """Exige una pausa en jornadas mixtas y devuelve el descuento de un solo hueco."""
    horas = [minuto(f) for f in orden]
    if INICIO_ALMUERZO not in horas or INICIO_ALMUERZO + 45 not in horas:
        return 0
    inicio = horas.index(INICIO_ALMUERZO)
    fin = horas.index(INICIO_ALMUERZO + 45)
    if inicio == 0 or fin == len(orden) - 1:
        return 0
    manana = modelo.NewBoolVar("antes_del_almuerzo")
    tarde = modelo.NewBoolVar("despues_del_almuerzo")
    modelo.AddMaxEquality(manana, ocupacion[:inicio])
    modelo.AddMaxEquality(tarde, ocupacion[fin+1:])
    modelo.Add(manana + tarde + ocupacion[inicio] + ocupacion[fin] <= 3)
    if costos is not None:
        # Si la primera clase empieza a las 12:15, aún se prefiere una pausa.
        sin_pausa = modelo.NewBoolVar("inicio_al_mediodia_sin_pausa")
        modelo.Add(sin_pausa >= tarde + ocupacion[inicio] + ocupacion[fin] - 2)
        costos.append(35 * sin_pausa)
    pausa = modelo.NewBoolVar("pausa_almuerzo")
    modelo.AddMinEquality(pausa, [manana, tarde])
    return pausa


def penalizar_jornada(modelo, conflictos, secciones, por_dia, unicos=None):
    """Reserva el almuerzo sin ampliar el límite de dos bloques libres consecutivos."""
    costos = []
    dias = defaultdict(list)
    for dia, franjas in por_dia.items():
        orden = sorted(franjas, key=lambda f: f["hora_inicio"])
        n = len(orden)
        for seccion in secciones:
            ocupacion = [sum(conflictos.get(("seccion", seccion, dia, f["id_bloque"]), ())) for f in orden]
            activo = modelo.NewBoolVar(f"jornada_{seccion}_{dia}")
            modelo.AddMaxEquality(activo, ocupacion)
            dias[seccion].append(activo)
            primero = modelo.NewIntVar(0, n, "primero")
            ultimo = modelo.NewIntVar(-1, n - 1, "ultimo")
            for i, ocupada in enumerate(ocupacion):
                modelo.Add(primero <= i + n * (1 - ocupada))
                modelo.Add(ultimo >= (i + 1) * ocupada - 1)
                # Si no hay clase en los próximos tres bloques, esta debe cerrar el día.
                siguientes = ocupacion[i+1:i+MAX_HUECO+2]
                if i + MAX_HUECO + 2 < n:
                    modelo.Add(ultimo <= i + 1 + n * (1 - ocupada + sum(siguientes)))
                if unicos:
                    vecinos = [ocupacion[j] for j in (i-1, i+1) if 0 <= j < n and
                               orden[min(i,j)]["hora_fin"] == orden[max(i,j)]["hora_inicio"]]
                    for clase in unicos.get((seccion, dia, orden[i]["id_bloque"]), ()):
                        modelo.Add(clase <= sum(vecinos))
            pausa = exigir_almuerzo(modelo, orden, ocupacion, costos)
            huecos = modelo.NewIntVar(0, n, "huecos")
            modelo.Add(huecos >= ultimo - primero + 1 - sum(ocupacion) - pausa)
            costos.append(35 * huecos)
    costos.extend(costo_semana(modelo, semana) for semana in dias.values())
    return sum(costos)


def es_tarde(franja):
    return franja.get("tarde", franja["id_turno"] == 2)


def indicadores(filas, franjas):
    por_dia = defaultdict(list)
    for franja in franjas:
        por_dia[franja["id_dia"]].append(franja)
    indice = {(dia, f["id_bloque"]): i for dia, opciones in por_dia.items()
              for i, f in enumerate(sorted(opciones, key=lambda b: b["hora_inicio"]))}
    almuerzo = {dia: {f["id_bloque"] for f in opciones if minuto(f) in (INICIO_ALMUERZO, INICIO_ALMUERZO + 45)}
                for dia, opciones in por_dia.items()}
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["id_seccion"], f["id_dia"]].append(f)
    huecos = cambios = 0
    for (_, dia), bloques in grupos.items():
        bloques.sort(key=lambda f: f["hora_inicio"])
        huecos += indice[dia, bloques[-1]["id_bloque"]] - indice[dia, bloques[0]["id_bloque"]] + 1 - len(bloques)
        if (minuto(bloques[0]) < INICIO_ALMUERZO and minuto(bloques[-1]) >= FIN_ALMUERZO
                and almuerzo[dia].difference(f["id_bloque"] for f in bloques)):
            huecos -= 1
        cambios += sum(a["id_espacio"] != b["id_espacio"] and a["hora_fin"] == b["hora_inicio"]
                       and None not in (a["id_espacio"], b["id_espacio"])
                       for a, b in zip(bloques, bloques[1:]))
    manana = sum(not es_tarde(f) for f in filas)
    return huecos, manana, len(filas) - manana, cambios
