"""Sondeos de factibilidad por semestre, sin guardar los cambios simulados."""

from collections import Counter, defaultdict
from time import monotonic

from unefa.distribucion import es_defensa, leer_reparto, minuto, solo_entre_semana
from unefa.vigencias import carga_externa


class ConflictoReparto(ValueError):
    pass


def _sesiones(franjas, longitud):
    """Cuenta sesiones completas sin reutilizar bloques ni atravesar interrupciones."""
    dias = []
    fin = None
    seguidos = 0
    for f in sorted(franjas, key=lambda f: (f["id_dia"], f["hora_inicio"])):
        if fin != (f["id_dia"], f["hora_inicio"]):
            seguidos = 0
        seguidos += 1
        fin = (f["id_dia"], f["hora_fin"])
        if seguidos == longitud:
            dias.append(f["nombre_dia"].lower())
            seguidos = 0
    return dias


def _capacidad(materia, profesor, longitud, franjas, disponibles, externas, obligatorias):
    docente = profesor["id_docente"]
    nombre = profesor["docente"]
    saldo = profesor["horas_maximas"] - externas - sum(obligatorias.values())
    if saldo < materia["horas_semanales"]:
        if obligatorias and saldo == 0:
            cursos = ", ".join(obligatorias)
            if len(cursos) > 65:
                cursos = "otras materias"
            return 0, f"{nombre} necesita sus {sum(obligatorias.values())} bloques restantes para {cursos}.", None
        return 0, f"A {nombre} le quedan {max(saldo, 0)} bloques de carga.", None

    marcados = {(f["id_dia"], f["id_bloque"]) for f in disponibles if f["id_docente"] == docente}
    libres = [f for f in franjas if (f["id_dia"], f["id_bloque"]) in marcados]
    dias = _sesiones(libres, longitud)
    capacidad = min(len(dias), saldo // longitud)
    detalle = f"{nombre} puede cubrir como máximo {capacidad}."
    if len(dias) == capacidad and dias:
        detalle = f"{nombre} solo tiene franjas completas estos días: {', '.join(dict.fromkeys(dias))}."
    if capacidad < len(dias) or saldo < (capacidad + 1) * longitud:
        return capacidad, detalle, None
    for f in franjas_cercanas(materia, profesor, franjas, disponibles):
        if len(_sesiones([*libres, f], longitud)) > capacidad:
            inicio = int(minuto(f))
            fin = inicio + 45
            opcion = (f"En Disponibilidad y carga, si {nombre} lo confirma, marca el {f['nombre_dia'].lower()} "
                      f"de {inicio//60:02d}:{inicio%60:02d} a {fin//60:02d}:{fin%60:02d} "
                      "para completar otra franja.")
            return capacidad, detalle, opcion
    return capacidad, detalle, None


def comprobar_sesiones(plan, docentes, franjas, disponibles, ocupadas):
    """Cota superior global para repartos de sesiones iguales, antes de buscar aulas."""
    candidatos = defaultdict(dict)
    for d in docentes:
        if d["horas_maximas"] > 0:
            candidatos[d["id_materia"]][d["id_docente"]] = d
    grupos = defaultdict(list)
    for m in plan:
        grupos[m["id_materia"]].append(m)
    externas = carga_externa(ocupadas)
    for pk, materias in grupos.items():
        materia = materias[0]
        partes = leer_reparto(materia, materia.get("reparto_bloques"))
        if not partes or len(set(partes)) != 1 or not candidatos[pk]:
            continue
        if any(m.get("reparto_bloques") != materia["reparto_bloques"] for m in materias):
            continue
        requeridas = len(materias) * len(partes)
        capacidad = 0
        motivos, opciones = [], []
        for docente, ficha in candidatos[pk].items():
            # Solo se descuenta trabajo inevitable. Una preferencia no reserva al docente.
            obligatorias = Counter()
            for otra in plan:
                otra_pk = otra["id_materia"]
                if otra_pk != pk and not es_defensa(otra) and candidatos[otra_pk].keys() == {docente}:
                    obligatorias[otra["nombre_asignatura"]] += otra["horas_semanales"]
            aptas = [f for f in franjas if not (f["id_dia"] == 6 and solo_entre_semana(materia))
                     and not any(o["id_docente"] == docente and o["id_dia"] == f["id_dia"]
                                 and o["hora_inicio"] < f["hora_fin"] and f["hora_inicio"] < o["hora_fin"]
                                 for o in ocupadas)]
            cantidad, motivo, opcion = _capacidad(materia, ficha, partes[0], aptas, disponibles,
                                                  externas[docente], obligatorias)
            capacidad += cantidad
            motivos.append(motivo)
            if opcion:
                opciones.append(opcion)
        if capacidad < requeridas:
            grupos_texto = ", ".join(m["codigo_grupo"] for m in materias[:3])
            if len(materias) > 3:
                grupos_texto += f" y {len(materias)-3} más"
            accion = opciones[0] if opciones else "Revisa Disponibilidad y carga o el reparto en Pensum."
            raise ConflictoReparto(
                f"{materia['nombre_asignatura']} · {grupos_texto}\n\n"
                f"Se pueden cubrir como máximo {capacidad} de {requeridas} sesiones de "
                f"{partes[0]} bloques consecutivos.\n"
                + " ".join(motivos[:3]) + "\n\n" + accion)


def franjas_cercanas(materia, profesor, franjas, disponibles):
    """Prueba primero las extensiones de las franjas disponibles más largas."""
    ocupadas = {(f["id_dia"], f["id_bloque"]) for f in disponibles
                if f["id_docente"] == profesor["id_docente"]}
    if len(ocupadas) >= profesor.get("tope_semanal", 0):
        return
    por_dia = defaultdict(set)
    for f in franjas:
        if (f["id_dia"], f["id_bloque"]) in ocupadas:
            por_dia[f["id_dia"]].add(minuto(f))
    opciones = []
    for f in franjas:
        dia, inicio = f["id_dia"], minuto(f)
        if inicio in por_dia[dia] or (dia == 6 and solo_entre_semana(materia)):
            continue
        vecinos = 0
        for paso in (-45, 45):
            t = inicio + paso
            while t in por_dia[dia]:
                vecinos += 1
                t += paso
        if vecinos:
            opciones.append((vecinos, f))
    for _, franja in sorted(opciones, key=lambda par: -par[0]):
        yield franja


def explicar_reparto(plan, docentes, franjas, disponibles, probar, anterior=()):
    """Solo atribuye el conflicto si quitar un reparto vuelve viable el semestre."""
    limite = monotonic() + 7
    semestres = defaultdict(list)
    # La última propuesta solo ordena los sondeos. Nunca se usa como prueba del conflicto.
    sesiones = defaultdict(Counter)
    for seccion, materia, dia, _ in anterior:
        sesiones[seccion, materia][dia] += 1
    distintos = set()
    for m in plan:
        semestres[m["numero_semestre"]].append(m)
        previas = sesiones[m["id_seccion"], m["id_materia"]]
        if previas and m.get("reparto_bloques"):
            if sorted(previas.values()) != sorted(map(int, m["reparto_bloques"].split("+"))):
                distintos.add(m["id_materia"])
    orden = sorted(semestres, key=lambda n: (not any(m["id_materia"] in distintos for m in semestres[n]), n))
    for numero in orden:
        grupo = semestres[numero]
        manuales = {m["id_materia"]: m for m in grupo if m.get("reparto_bloques")}
        if monotonic() >= limite:
            break
        if not manuales or probar(grupo, disponibles, limite) is not False:
            continue
        for pk in sorted(manuales, key=lambda k: (k not in distintos, -len(manuales[k]["reparto_bloques"]))):
            materia = manuales[pk]
            if monotonic() >= limite:
                break
            automatico = [dict(m, reparto_bloques=None) if m["id_materia"] == pk else m for m in grupo]
            if not probar(automatico, disponibles, limite):
                continue
            secciones = sorted(m["codigo_grupo"] for m in grupo if m["id_materia"] == pk)
            reparto = materia["reparto_bloques"]
            grupos = ", ".join(secciones[:3])
            if len(secciones) > 3:
                grupos += f" y {len(secciones)-3} más"
            detalle = (f"{materia['nombre_asignatura']} · {reparto} bloques de 45 min\n"
                       f"{grupos}\n\n"
                       f"El reparto no encaja con las demás clases de {numero}.º semestre. "
                       "Al probar solo ese semestre, funcionó el reparto automático del Pensum.")
            candidatos = [d for d in docentes if d["id_materia"] == pk and d["horas_maximas"] > 0]
            if len(candidatos) == 1:
                docente = candidatos[0]
                for f in franjas_cercanas(materia, docente, franjas, disponibles):
                    if monotonic() >= limite:
                        break
                    extra = dict(id_docente=docente["id_docente"], id_dia=f["id_dia"], id_bloque=f["id_bloque"])
                    if probar(grupo, [*disponibles, extra], limite):
                        inicio = int(minuto(f))
                        fin = inicio + 45
                        return (detalle + f"\n\nPara mantener {reparto}, confirma si {docente['docente']} "
                                f"puede dar clase el {f['nombre_dia'].lower()} de "
                                f"{inicio//60:02d}:{inicio%60:02d} a {fin//60:02d}:{fin%60:02d}. "
                                "Ese bloque resolvió la prueba. Puedes marcarlo en Disponibilidad y carga.")
            return detalle + "\n\nPara mantener el reparto, revisa los bloques consecutivos en Disponibilidad y carga."
