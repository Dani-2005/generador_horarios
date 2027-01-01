"""Sustituciones fechadas y reparación local de horarios publicados."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from ortools.sat.python import cp_model

from unefa.asignacion_aulas import ASIGNADOS
from unefa.conexion import transaccion
from unefa.distribucion import MAX_DIAS_CLASE, costo_semana, exigir_almuerzo, verificar_almuerzo
from unefa.distribucion import TERRENO, consolidar_terreno, solo_entre_semana, exigir_continuidad, exigir_defensa, verificar_continuidad, exigir_salon_unico
from unefa.horarios import _bloquear_periodo, se_solapan
from unefa.vigencias import bloques, carga_externa, cortes, filas, limites


MOTIVOS = ("Ausencia temporal", "Retiro", "Cambio de asignación", "Cobertura de vacante", "Reincorporación")
CAMPOS = ("id_docente", "id_dia", "id_bloque", "id_espacio")
ANTES = ("docente_anterior", "dia_anterior", "bloque_anterior", "espacio_anterior")


def habilitadas(cursor=None):
    sql = "SELECT sustituciones_habilitadas FROM configuracion_sistema WHERE id=1"
    datos = filas(cursor, sql + (" FOR SHARE" if cursor is not None else ""), ())
    if not datos:
        raise ValueError("Falta la configuración del sistema. Actualiza la base de datos.")
    return bool(datos[0]["sustituciones_habilitadas"])


def configurar(usuario, habilitar):
    if not usuario.administrador:
        raise ValueError("Solo el superadministrador puede configurar las sustituciones.")
    with transaccion() as cursor:
        cursor.execute("""SELECT id_usuario FROM usuarios WHERE id_usuario=%s
                          AND rol='Superadministrador' AND activo=1 FOR SHARE""", (usuario.id,))
        if not cursor.fetchone():
            raise ValueError("Se requiere una cuenta activa de superadministrador.")
        cursor.execute("UPDATE configuracion_sistema SET sustituciones_habilitadas=%s WHERE id=1",
                       (bool(habilitar),))
        if not cursor.rowcount:
            habilitadas(cursor)  # Distingue una fila sin cambios de una configuración ausente.


def exigir_habilitadas(cursor=None):
    if not habilitadas(cursor):
        raise ValueError("El superadministrador desactivó las sustituciones docentes.")


def valores(fila, campos=CAMPOS):
    return tuple(fila[k] for k in campos)


@dataclass(frozen=True)
class Solicitud:
    version: int
    desde: date
    hasta: date | None
    sale: int | None
    entra: int | None
    ids: frozenset
    motivo: str
    nivel: int = 1


def publicada(ctx, cursor=None):
    ctx.validar_planificacion()
    return filas(cursor, """SELECT MAX(id_horario_maestro) AS version FROM horarios_maestros
                 WHERE id_carrera=%s AND id_periodo=%s AND estado='Publicado'""",
                 (ctx.carrera, ctx.periodo))[0]["version"]


def grupo(f):
    return f["id_seccion"], f["id_materia"]


def cargar(ctx, solicitud, cursor=None):
    s = solicitud
    if not s.version or publicada(ctx, cursor) != s.version:
        raise ValueError("Actualiza la selección. Se necesita el último horario publicado de esta carrera.")
    inicio, fin = limites(ctx, cursor)
    if not inicio <= s.desde <= (s.hasta or fin) <= fin:
        raise ValueError(f"Las fechas deben estar entre {inicio} y {fin}, en orden.")
    if s.hasta == fin:
        raise ValueError("Para cubrir hasta el final del período elige Definitiva.")
    if s.motivo not in MOTIVOS or s.nivel not in (1, 2, 3) or not s.ids:
        raise ValueError("Revisa el motivo, el nivel y las asignaciones seleccionadas.")
    tramos = [bloques(ctx, fecha, cursor=cursor) for fecha in cortes(ctx, s.desde, s.hasta or fin, cursor)]
    propios = {f["id_celda"]: f for f in tramos[0] if f["id_horario_maestro"] == s.version}
    if not s.ids.issubset(propios) or any(propios[i]["id_docente"] != s.sale for i in s.ids):
        raise ValueError("La asignación de origen cambió. Vuelve a cargar el horario.")
    materias = {grupo(propios[i]) for i in s.ids}
    completos = {i for i, f in propios.items() if grupo(f) in materias and f["id_docente"] == s.sale}
    if s.ids != completos:
        raise ValueError("Selecciona todos los bloques del docente para cada materia y sección elegidas.")
    estables = set(propios)
    for tramo in tramos[1:]:
        estables.intersection_update(f["id_celda"] for f in tramo
                                     if f["id_celda"] in propios and
                                     f["id_variacion"] == propios[f["id_celda"]]["id_variacion"] and
                                     valores(f) == valores(propios[f["id_celda"]]))
    if not s.ids <= estables:
        raise ValueError("Hay otro cambio programado durante ese intervalo. Acorta la vigencia.")
    docentes = {}
    for d in filas(cursor, """SELECT d.id_docente,dm.id_materia,d.requiere_planta_baja,
                    CONCAT_WS(' ',d.primer_nombre,d.primer_apellido) AS nombre,
                    LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS carga
                FROM docentes d
                JOIN docentes_materias dm USING(id_docente) JOIN tipos_dedicacion t USING(id_dedicacion)
                JOIN estatus_docentes ed USING(id_estatus_docente)
                LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
                JOIN materias mat ON mat.id_materia=dm.id_materia
                JOIN semestres sem ON sem.id_semestre=mat.id_semestre
                WHERE sem.id_carrera=%s AND ed.estatus='Activo'
                ORDER BY nombre,d.id_docente""", (ctx.periodo, ctx.carrera)):
        docentes.setdefault(d["id_docente"], d).setdefault("materias", set()).add(d["id_materia"])
    disponibles = {(d["id_docente"], d["id_dia"], d["id_bloque"]) for d in filas(cursor,
        """SELECT id_docente,id_dia,id_bloque FROM disponibilidad_docentes
           WHERE id_periodo=%s AND esta_disponible=1""", (ctx.periodo,))}
    aulas = {a["id_espacio"]: a for a in filas(cursor,
        "SELECT id_espacio,planta,nombre_ubicacion,tipo_espacio " + ASIGNADOS, (ctx.carrera, ctx.periodo))}
    franjas = {(b["id_dia"], b["id_bloque"]): b for b in filas(cursor,
        """SELECT id_dia,nombre_dia,id_bloque,b.hora_inicio,b.hora_fin FROM dias_semana
           CROSS JOIN bloques_horas b JOIN turnos_academicos t USING(id_turno)
           WHERE nombre_turno IN ('Diurno','Vespertino') ORDER BY id_dia,b.hora_inicio""", ())}
    escenario = Escenario(s, propios, tramos, estables, docentes, disponibles, aulas, franjas)
    if s.hasta and s.sale is not None:
        retorno = bloques(ctx, s.hasta + timedelta(days=1), cursor=cursor)
        for f in retorno:
            if f["id_celda"] in s.ids and f["id_docente"] == s.sale:
                if not escenario.permitido(s.sale, f, f["id_dia"], f["id_bloque"], f["id_espacio"]):
                    raise ValueError("Revisa la habilitación y disponibilidad del docente para su reincorporación.")
        if carga_externa(retorno)[s.sale] > docentes.get(s.sale, {}).get("carga", 0):
            raise ValueError("Se excedería la carga del docente al reincorporarse.")
    return escenario


@dataclass
class Escenario:
    solicitud: Solicitud
    propios: dict
    tramos: list
    estables: set
    docentes: dict
    disponibles: set
    aulas: dict
    franjas: dict

    def margen(self, docente):
        carga = max(carga_externa(tramo)[docente] for tramo in self.tramos)
        return self.docentes[docente]["carga"] - carga

    def cabe(self, docente):
        nuevas = [dict(self.propios[i], id_docente=docente) for i in self.solicitud.ids]
        return all(carga_externa([*tramo, *nuevas])[docente] <= self.docentes[docente]["carga"]
                   for tramo in self.tramos)

    def permitido(self, docente, f, dia, bloque, aula):
        if dia == 6 and solo_entre_semana(f):
            return False
        if f.get("terreno"):
            b = self.franjas[dia, bloque]
            if aula is not None or dia not in (2, 4) or (b["hora_inicio"], b["hora_fin"]) not in TERRENO:
                return False
        espacio = self.aulas.get(aula)
        if not f.get("terreno") and (not espacio or f["id_aula_obligatoria"] not in (None, aula)):
            return False
        if docente is not None:
            d = self.docentes.get(docente)
            if not d or f["id_materia"] not in d["materias"] or (docente,dia,bloque) not in self.disponibles:
                return False
            if d["requiere_planta_baja"] and not f.get("terreno") and espacio["planta"] != 1:
                return False
        return True

    def candidatos(self):
        s = self.solicitud
        materias = {self.propios[i]["id_materia"] for i in s.ids}
        resultado = []
        for pk, docente in self.docentes.items():
            if pk == s.sale or not materias <= docente["materias"]:
                continue
            margen = self.margen(pk)
            if not self.cabe(pk):
                continue
            directos = 0
            for i in s.ids:
                f = self.propios[i]
                if self.permitido(pk, f, f["id_dia"], f["id_bloque"], f["id_espacio"]) and not any(
                    otra["id_docente"] == pk and otra["id_dia"] == f["id_dia"] and
                    not (f.get("terreno") and otra.get("terreno")) and
                    se_solapan(f["hora_inicio"], f["hora_fin"], otra["hora_inicio"], otra["hora_fin"])
                    for tramo in self.tramos for otra in tramo):
                    directos += 1
            resultado.append((pk, docente["nombre"], margen, directos))
        return sorted(resultado, key=lambda r: (-r[3], -r[2], r[1]))

    def movibles(self):
        s = self.solicitud
        ids = set(s.ids)
        if s.nivel == 3 and s.entra is not None:
            secciones = {self.propios[i]["id_seccion"] for i in s.ids}
            ids.update(i for i in self.estables if self.propios[i]["id_seccion"] in secciones
                       and self.propios[i]["id_docente"] is not None)
        return ids

    def validar(self, cambios):
        """Revalida la propuesta completa con los recursos de cada tramo de vigencia."""
        s = self.solicitud
        if s.sale == s.entra or not s.ids <= cambios.keys() <= self.movibles():
            raise ValueError("La sustitución no corresponde a las asignaciones seleccionadas.")
        for i, (docente, dia, bloque, aula) in cambios.items():
            f = self.propios[i]
            if docente != (s.entra if i in s.ids else f["id_docente"]):
                raise ValueError("Solo se puede sustituir al docente seleccionado.")
            if (s.nivel == 1 or s.entra is None) and (dia, bloque, aula) != valores(f)[1:]:
                raise ValueError("La reserva debe conservar el día, el bloque y el aula originales.")
            if (dia, bloque) not in self.franjas or not self.permitido(docente, f, dia, bloque, aula):
                raise ValueError("Revisa la habilitación, disponibilidad y accesibilidad del salón.")
        afectados = {grupo(self.propios[i]) for i in cambios}
        for tramo in self.tramos:
            agenda = defaultdict(list)
            carga = defaultdict(set)
            cursos = []
            for f in tramo:
                i = f["id_celda"]
                docente, dia, bloque, aula = cambios.get(i, valores(f))
                franja = self.franjas[dia, bloque]
                if docente is not None:
                    carga[docente].add((dia, bloque))
                for tipo, recurso in (("docente", docente), ("sección", f["id_seccion"]), ("salón", aula)):
                    if recurso is None:
                        continue
                    ocupados = agenda[tipo, recurso, dia]
                    for otro, b, terreno in ocupados:
                        if tipo != "sección" and terreno and f.get("terreno") and b["id_bloque"] == bloque:
                            continue
                        if (i in cambios or otro in cambios) and se_solapan(
                            franja["hora_inicio"], franja["hora_fin"], b["hora_inicio"], b["hora_fin"]
                        ):
                            raise ValueError(f"Conflicto de {tipo} durante la vigencia de la sustitución.")
                    ocupados.append((i, franja, f.get("terreno")))
                if grupo(f) in afectados:
                    cursos.append({**f, **franja, "id_espacio": aula})
            for docente in {c[0] for c in cambios.values()} - {None}:
                if len(carga[docente]) > self.docentes[docente]["carga"]:
                    raise ValueError("La sustitución supera la carga semanal disponible.")
            verificar_continuidad(cursos)
            for seccion in {self.propios[i]["id_seccion"] for i in cambios}:
                if sum(t == "sección" and s == seccion for t, s, _ in agenda) > MAX_DIAS_CLASE:
                    raise ValueError("La sustitución dejaría a la sección sin día libre.")
            for (tipo, seccion, _), clases in agenda.items():
                if tipo == "sección" and any(i in cambios for i, _, _ in clases):
                    verificar_almuerzo([franja for _, franja, _ in clases])

    def proponer(self):
        s = self.solicitud
        if s.sale == s.entra:
            raise ValueError("Elige un docente diferente al saliente.")
        directos = {i: (s.entra, *valores(self.propios[i])[1:]) for i in s.ids}
        try:
            self.validar(directos)
            return directos
        except ValueError:
            if s.nivel == 1 or s.entra is None:
                raise
        if s.entra not in self.docentes or not self.cabe(s.entra):
            raise ValueError("El docente no tiene carga suficiente.")
        cambios = self._reorganizar()
        self.validar(cambios)
        return cambios

    def _reorganizar(self):
        """Mantiene fijas las clases no autorizadas y minimiza los movimientos."""
        s = self.solicitud
        movibles = self.movibles()
        modelo = cp_model.CpModel()
        ocupacion = defaultdict(list)
        compartidos = defaultdict(list)
        por_curso = defaultdict(list)
        salas_sesion = defaultdict(lambda: defaultdict(list))
        opciones = defaultdict(list)
        costos = []
        bloqueados = set()
        for tramo in self.tramos:
            for f in tramo:
                if f["id_celda"] in movibles:
                    continue
                for (dia, bloque), b in self.franjas.items():
                    if dia == f["id_dia"] and se_solapan(f["hora_inicio"], f["hora_fin"], b["hora_inicio"], b["hora_fin"]):
                        for campo in ("id_seccion", "id_docente", "id_espacio"):
                            if f[campo] is None:
                                continue
                            if f.get("terreno") and campo != "id_seccion" and bloque == f["id_bloque"]:
                                tipo = "docente" if campo == "id_docente" else "aula"
                                compartidos[tipo, f[campo], dia, bloque].append(1)
                                continue
                            bloqueados.add((campo, f[campo], dia, bloque))

        for i in sorted(movibles):
            f = self.propios[i]
            docente = s.entra if i in s.ids else f["id_docente"]
            for dia, bloque in self.franjas:
                if ("id_docente", docente, dia, bloque) in bloqueados or (
                    "id_seccion", f["id_seccion"], dia, bloque) in bloqueados:
                    continue
                if (docente, dia, bloque) not in self.disponibles:
                    continue
                for aula in ((None,) if f.get("terreno") else self.aulas):
                    if ("id_espacio", aula, dia, bloque) in bloqueados:
                        continue
                    if not self.permitido(docente, f, dia, bloque, aula):
                        continue
                    var = modelo.NewBoolVar(f"cambio_{i}_{dia}_{bloque}_{aula}")
                    opciones[i].append(((docente, dia, bloque, aula), var))
                    por_curso[grupo(f), dia, bloque].append(var)
                    salas_sesion[grupo(f), dia][aula].append(var)
                    for campo, pk in (("docente", docente), ("seccion", f["id_seccion"]), ("aula", aula)):
                        if pk is None:
                            continue
                        agenda = compartidos if f.get("terreno") and campo != "seccion" else ocupacion
                        agenda[campo, pk, dia, bloque].append(var)
                    mover = (dia, bloque) != (f["id_dia"], f["id_bloque"])
                    cambiar = aula != f["id_espacio"]
                    costo = 50 * mover + 10 * (dia != f["id_dia"]) + 5 * cambiar
                    if i not in s.ids and costo:
                        costo += 100 * len(movibles)
                    if costo:
                        costos.append(costo * var)
            if not opciones[i]:
                raise ValueError("No hay bloques y espacios compatibles para todas las clases seleccionadas.")
            modelo.AddExactlyOne([v for _, v in opciones[i]])

        exigir_salon_unico(modelo, salas_sesion)
        consolidar_terreno(modelo, ocupacion, compartidos)
        cruces = defaultdict(list)
        for (dia, bloque), b in self.franjas.items():
            for (otro_dia, otro), franja in self.franjas.items():
                if dia == otro_dia and bloque < otro and se_solapan(
                        b["hora_inicio"], b["hora_fin"], franja["hora_inicio"], franja["hora_fin"]):
                    cruces[dia, bloque].append(otro)
        for (tipo, recurso, dia, bloque), variables in ocupacion.items():
            modelo.AddAtMostOne(variables)
            for otro in cruces[dia, bloque]:
                otras = ocupacion.get((tipo, recurso, dia, otro))
                if otras:
                    modelo.Add(sum(variables) + sum(otras) <= 1)
        cursos = {grupo(self.propios[i]): self.propios[i] for i in movibles}
        por_dia = defaultdict(list)
        for (dia, bloque), franja in self.franjas.items():
            por_dia[dia].append(franja)
        semanas = defaultdict(list)
        for dia, franjas in por_dia.items():
            franjas.sort(key=lambda f: f["hora_inicio"])
            for seccion in {self.propios[i]["id_seccion"] for i in movibles}:
                for indice, tramo in enumerate(self.tramos):
                    fijos = {f["id_bloque"] for f in tramo if f["id_seccion"] == seccion
                             and f["id_dia"] == dia and f["id_celda"] not in movibles}
                    usos = [sum(ocupacion.get(("seccion", seccion, dia, f["id_bloque"]), ()))
                            + int(f["id_bloque"] in fijos) for f in franjas]
                    exigir_almuerzo(modelo, franjas, usos)
                    activo = modelo.NewBoolVar("dia_lectivo")
                    modelo.AddMaxEquality(activo, usos)
                    semanas[seccion, indice].append(activo)
        costos.extend(costo_semana(modelo, dias) for dias in semanas.values())
        for curso, materia in cursos.items():
            for tramo in self.tramos:
                fijas = [f for f in tramo if grupo(f) == curso and f["id_celda"] not in movibles]
                for fija in fijas:
                    for aula, variables in salas_sesion[curso, fija["id_dia"]].items():
                        if aula != fija["id_espacio"]:
                            modelo.Add(sum(variables) == 0)
                fijos = {(f["id_dia"],f["id_bloque"]) for f in fijas}
                jornadas = defaultdict(list)
                for (dia, bloque), franja in self.franjas.items():
                    variables = por_curso.get((curso, dia, bloque), ())
                    if variables or (dia, bloque) in fijos:
                        jornadas[dia].append((franja, sum(variables) + int((dia, bloque) in fijos)))
                exigir_defensa(modelo, materia, jornadas)
                for opciones_dia in jornadas.values():
                    exigir_continuidad(modelo, opciones_dia)
        modelo.Minimize(sum(costos))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 10
        solver.parameters.num_search_workers = 4
        if solver.Solve(modelo) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise ValueError("No se encontró un ajuste compatible. Revisa el alcance o prueba otro docente.")
        return {i: destino for i, alternativas in opciones.items() for destino, var in alternativas
                if solver.Value(var) and destino != valores(self.propios[i])}


def historial(ctx, cursor=None, pk=None):
    ctx.validar_planificacion()
    filtro = " AND v.id_variacion=%s FOR UPDATE" if pk is not None else " ORDER BY v.id_variacion DESC"
    return filas(cursor, """SELECT v.*,h.descripcion_version,
            COALESCE(v.fecha_fin,p.fecha_fin) AS ultimo_dia,
            IF(d.id_docente IS NULL,'Vacante',CONCAT_WS(' ',d.primer_nombre,d.primer_apellido)) AS saliente,
            IF(r.id_docente IS NULL,'Pendiente de docente',CONCAT_WS(' ',r.primer_nombre,r.primer_apellido)) AS entrante
        FROM variaciones_docentes v JOIN horarios_maestros h USING(id_horario_maestro)
        JOIN periodos_academicos p ON p.id_periodo=h.id_periodo
        LEFT JOIN docentes d ON d.id_docente=v.id_docente_sale
        LEFT JOIN docentes r ON r.id_docente=v.id_docente_entra
        WHERE h.id_carrera=%s AND h.id_periodo=%s AND v.id_periodo=h.id_periodo""" + filtro,
        (ctx.carrera, ctx.periodo, pk) if pk is not None else (ctx.carrera, ctx.periodo))


def detalle(ctx, pk, cursor=None):
    return filas(cursor, """SELECT vb.*,s.codigo_grupo,m.nombre_asignatura,
              CONCAT(da.nombre_dia,' ',TIME_FORMAT(ba.hora_inicio,'%H:%i'),' · ',COALESCE(ea.nombre_ubicacion,'Patio')) AS anterior,
              CONCAT(d.nombre_dia,' ',TIME_FORMAT(b.hora_inicio,'%H:%i'),' · ',COALESCE(e.nombre_ubicacion,'Patio')) AS nuevo
          FROM variacion_bloques vb JOIN variaciones_docentes v ON v.id_variacion=vb.id_variacion
          JOIN celdas_horario c ON c.id_celda=vb.id_celda AND c.id_horario_maestro=v.id_horario_maestro
          JOIN horarios_maestros h ON h.id_horario_maestro=v.id_horario_maestro
          JOIN secciones s ON s.id_seccion=c.id_seccion JOIN materias m ON m.id_materia=c.id_materia
          JOIN dias_semana da ON da.id_dia=vb.dia_anterior JOIN dias_semana d ON d.id_dia=vb.id_dia
          JOIN bloques_horas ba ON ba.id_bloque=vb.bloque_anterior JOIN bloques_horas b ON b.id_bloque=vb.id_bloque
          LEFT JOIN espacios ea ON ea.id_espacio=vb.espacio_anterior LEFT JOIN espacios e ON e.id_espacio=vb.id_espacio
          WHERE h.id_carrera=%s AND h.id_periodo=%s AND v.id_variacion=%s
          ORDER BY s.codigo_grupo,da.id_dia,ba.hora_inicio""", (ctx.carrera,ctx.periodo,pk))


def comprobar_origen(escenario, anteriores):
    if any(i not in escenario.propios or valores(escenario.propios[i]) != previo
           for i, previo in anteriores.items()):
        raise ValueError("El horario cambió después de la solicitud. Vuelve a calcular la sustitución.")


def registrar(ctx, propuesta, cambios):
    s = propuesta.solicitud
    with transaccion() as cursor:
        _bloquear_periodo(cursor, ctx)
        exigir_habilitadas(cursor)
        actual = cargar(ctx, s, cursor)
        anteriores = {i: valores(propuesta.propios[i]) for i in cambios}
        comprobar_origen(actual, anteriores)
        actual.validar(cambios)
        cursor.execute("""INSERT INTO variaciones_docentes
             (id_periodo,id_horario_maestro,id_docente_sale,id_docente_entra,motivo,fecha_solicitud,
              fecha_efectiva,fecha_fin,nivel,id_usuario_solicitante)
             VALUES (%s,%s,%s,%s,%s,CURRENT_DATE,%s,%s,%s,%s)""",
             (ctx.periodo,s.version,s.sale,s.entra,s.motivo,s.desde,s.hasta,s.nivel,ctx.usuario.id))
        pk = cursor.lastrowid
        cursor.executemany("""INSERT INTO variacion_bloques
            (id_variacion,id_celda,sustituir,docente_anterior,dia_anterior,bloque_anterior,espacio_anterior,
             id_docente,id_dia,id_bloque,id_espacio) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [(pk, i, int(i in s.ids), *anteriores[i], *destino) for i, destino in cambios.items()])
        return pk


def resolver(ctx, pk, estado):
    if estado not in ("En evaluación", "Aprobada", "Rechazada"):
        raise ValueError("Estado de solicitud no permitido.")
    with transaccion() as cursor:
        _bloquear_periodo(cursor, ctx)
        exigir_habilitadas(cursor)
        datos = historial(ctx, cursor, pk)
        if not datos or datos[0]["estado"] not in ("Pendiente", "En evaluación"):
            raise ValueError("La solicitud no está pendiente en esta carrera y período.")
        v = datos[0]
        if estado == "Aprobada":
            lineas = detalle(ctx, pk, cursor)
            s = Solicitud(v["id_horario_maestro"],v["fecha_efectiva"],v["fecha_fin"],
                          v["id_docente_sale"],v["id_docente_entra"],
                          frozenset(f["id_celda"] for f in lineas if f["sustituir"]),v["motivo"],v["nivel"])
            escenario = cargar(ctx, s, cursor)
            comprobar_origen(escenario, {f["id_celda"]: valores(f, ANTES) for f in lineas})
            if any((escenario.propios[f["id_celda"]]["id_variacion"] or 0) > pk for f in lineas):
                raise ValueError("Ya se aprobó una solicitud posterior para estos bloques.")
            escenario.validar({f["id_celda"]: valores(f) for f in lineas})
        cursor.execute("""UPDATE variaciones_docentes SET estado=%s, id_usuario_resolucion=%s,
                          fecha_resolucion=IF(%s='En evaluación',NULL,NOW()) WHERE id_variacion=%s""",
                       (estado,ctx.usuario.id,estado,pk))
