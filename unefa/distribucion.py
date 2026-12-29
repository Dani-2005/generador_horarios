"""Reglas de jornada y medidas comparables entre propuestas de horario."""
from collections import defaultdict
from datetime import timedelta


MAX_HUECO = 2


def exigir_jornadas(modelo, materias_dia):
    """Por sección, cada día libre tiene cero materias y cada día lectivo al menos dos."""
    for activas in materias_dia.values():
        modelo.Add(sum(activas) != 1)


def verificar_jornadas(filas):
    jornadas = defaultdict(list)
    totales = defaultdict(int)
    for f in filas:
        jornadas[f["id_seccion"], f["id_dia"]].append(f)
        totales[f["id_seccion"], f["id_materia"]] += 1
    for (seccion, _), clases in jornadas.items():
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
                 "de 07:00 a 08:30 y dos de teoría en otro día.")


def es_defensa(fila):
    return fila.get("nombre_asignatura", "").strip().casefold().startswith("defensa integral")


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


def clave_bloque(fila):
    return fila["id_seccion"], fila["id_materia"], fila["id_dia"], fila["id_bloque"]


def verificar_continuidad(filas):
    for _, terreno in sesiones_defensa(filas):
        if terreno is None:
            raise ValueError(AVISO_DEFENSA)
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["id_seccion"], f["id_materia"], f["id_dia"]].append(f)
    for bloques in grupos.values():
        bloques.sort(key=lambda f: f["hora_inicio"])
        if any(a["hora_fin"] != b["hora_inicio"] for a, b in zip(bloques, bloques[1:])):
            raise ValueError("Los bloques de una materia en el mismo día deben ser consecutivos, sin pausas.")


def exigir_continuidad(modelo, opciones):
    """Cada materia de una sección puede comenzar una sola vez en un día."""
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


def penalizar_huecos(modelo, conflictos, secciones, por_dia, unicos=None):
    """Cuenta los bloques lectivos libres entre la primera y la última clase."""
    costos = []
    for dia, franjas in por_dia.items():
        orden = sorted(franjas, key=lambda f: f["hora_inicio"])
        n = len(orden)
        for seccion in secciones:
            ocupacion = [sum(conflictos.get(("seccion", seccion, dia, f["id_bloque"]), ())) for f in orden]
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
            huecos = modelo.NewIntVar(0, n, "huecos")
            modelo.Add(huecos >= ultimo - primero + 1 - sum(ocupacion))
            costos.append(huecos)
    return sum(costos)


def es_tarde(franja):
    return franja.get("tarde", franja["id_turno"] == 2)


def indicadores(filas, franjas):
    por_dia = defaultdict(list)
    for franja in franjas:
        por_dia[franja["id_dia"]].append(franja)
    indice = {(dia, f["id_bloque"]): i for dia, opciones in por_dia.items()
              for i, f in enumerate(sorted(opciones, key=lambda b: b["hora_inicio"]))}
    grupos = defaultdict(list)
    for f in filas:
        grupos[f["id_seccion"], f["id_dia"]].append(f)
    huecos = cambios = 0
    for (_, dia), bloques in grupos.items():
        bloques.sort(key=lambda f: f["hora_inicio"])
        huecos += indice[dia, bloques[-1]["id_bloque"]] - indice[dia, bloques[0]["id_bloque"]] + 1 - len(bloques)
        cambios += sum(a["id_espacio"] != b["id_espacio"] and a["hora_fin"] == b["hora_inicio"]
                       and None not in (a["id_espacio"], b["id_espacio"])
                       for a, b in zip(bloques, bloques[1:]))
    manana = sum(not es_tarde(f) for f in filas)
    return huecos, manana, len(filas) - manana, cambios
