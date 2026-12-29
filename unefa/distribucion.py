"""Reglas de jornada y medidas comparables entre propuestas de horario."""
from collections import defaultdict


def clave_bloque(fila):
    return fila["id_seccion"], fila["id_materia"], fila["id_dia"], fila["id_bloque"]


def verificar_continuidad(filas):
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


def penalizar_huecos(modelo, conflictos, secciones, por_dia):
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
                       for a, b in zip(bloques, bloques[1:]))
    manana = sum(not es_tarde(f) for f in filas)
    return huecos, manana, len(filas) - manana, cambios
