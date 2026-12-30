"""Solicitudes de sustitución para la última versión publicada."""
from collections import defaultdict
from dataclasses import replace
from datetime import date
from queue import Empty, Queue
from threading import Thread
from tkinter import ttk

from mysql.connector import Error

from unefa import sustituciones as su
from unefa.horarios import celdas
from unefa.vigencias import limites
from unefa.vistas.interfaz import advertir, confirmar_accion, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.vigencia import leer_fecha
from unefa.vistas.visor_horarios import hora


NIVELES = ("1 · Mantener el horario y los salones",
           "2 · Permitir ajustes en las clases elegidas",
           "3 · Permitir ajustes en otras clases de las mismas secciones")
COLUMNAS = (("tipo", "Cambio", 105), ("grupo", "Sección", 115), ("curso", "Materia", 195),
            ("antes", "Antes", 182), ("despues", "Después", 182))


def barra(padre):
    fila = ttk.Frame(padre)
    fila.pack(fill="x", pady=5)
    return fila


def lista(fila, etiqueta, ancho, valores=()):
    ttk.Label(fila, text=etiqueta).pack(side="left", padx=(0, 6))
    combo = ttk.Combobox(fila, state="readonly", values=valores, width=ancho)
    combo.pack(side="left", padx=(0, 12))
    if valores:
        combo.current(0)
    return combo


def estado_visible(fila):
    if fila["estado"] == "Aprobada":
        if date.today() > fila["ultimo_dia"]:
            return "Finalizada"
        if date.today() < fila["fecha_efectiva"]:
            return "Programada"
    return fila["estado"]


def vista_sustituciones(padre, ctx):
    titulo(padre, "Sustituciones docentes", "Gestiona cambios de docente por materia y sección en el horario publicado.")
    if not su.habilitadas():
        ttk.Label(padre, text="El superadministrador desactivó las sustituciones docentes.").pack(anchor="w")
        return
    if ctx.carrera is None or ctx.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return

    registros = {}
    version = None
    acciones = barra(padre)
    aviso = ttk.Label(padre, wraplength=670)
    aviso.pack(anchor="w", pady=8)
    marco, vista = tabla(padre, (("version", "Versión", 72), ("sale", "Saliente", 146),
                                 ("entra", "Reemplazo", 166), ("desde", "Desde", 96),
                                 ("hasta", "Hasta", 96), ("estado", "Estado", 116)))
    marco.pack(fill="both", expand=True)

    def actualizar():
        nonlocal version
        version = su.publicada(ctx)
        filas = su.historial(ctx)
        registros.clear()
        registros.update((str(r["id_variacion"]), r) for r in filas)
        llenar(vista, ((pk, (f"#{r['id_horario_maestro']}", r["saliente"], r["entrante"],
                             r["fecha_efectiva"], r["ultimo_dia"], estado_visible(r)))
                       for pk, r in registros.items()))
        nueva.state(["!disabled"] if version else ["disabled"])
        aviso.config(text=(f"Versión publicada #{version}   ·   {len(filas)} solicitudes. "
                           "Abre el detalle para revisar, aprobar o rechazar."
                           if version else "Para registrar una sustitución, publica primero un horario en "
                           "Planificación → Horarios generados."))

    def abrir(evento=None):
        if not vista.selection():
            avisar_seleccion(vista, "una solicitud para ver sus cambios")
            return
        fila = registros[vista.selection()[0]]
        revisar(padre, ctx, fila, actualizar)

    nueva = ttk.Button(acciones, text="Nueva sustitución", style="Primary.TButton",
                       command=lambda: solicitar(padre, ctx, version, actualizar))
    nueva.pack(side="left")
    ttk.Button(acciones, text="Ver detalle", command=abrir).pack(side="left", padx=8)
    ttk.Button(acciones, text="Actualizar", command=actualizar).pack(side="left")
    vista.bind("<Double-1>", abrir)
    actualizar()


def revisar(padre, ctx, fila, actualizar):
    pk = fila["id_variacion"]
    lineas = su.detalle(ctx, pk)
    ventana, cuerpo = dialogo(padre, f"Solicitud #{pk} · {fila['estado']}")
    titulo(cuerpo, f"{fila['saliente']} → {fila['entrante']}",
           f"{fila['motivo']}   ·   {fila['fecha_efectiva']} al {fila['ultimo_dia']}   ·   "
           f"Versión #{fila['id_horario_maestro']}   ·   {fila['estado']}")
    ttk.Label(cuerpo, text=NIVELES[fila["nivel"] - 1]).pack(anchor="w", pady=5)
    marco, vista = tabla(cuerpo, COLUMNAS, altura=9)
    marco.pack(fill="both", expand=True)
    llenar(vista, ((f["id_celda"], ("Docente" if f["sustituir"] else "Ajuste", f["codigo_grupo"],
                                     f["nombre_asignatura"], f["anterior"], f["nuevo"])) for f in lineas))

    def resolver(estado):
        if not confirmar_accion("Resolver solicitud", f"¿Cambiar la solicitud #{pk} a «{estado}»?", parent=ventana):
            return
        try:
            su.resolver(ctx, pk, estado)
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        ventana.destroy()
        actualizar()
        mostrar_guardado(padre)

    acciones = barra(cuerpo)
    if fila["estado"] in ("Pendiente", "En evaluación"):
        ttk.Button(acciones, text="Aprobar", style="Primary.TButton",
                   command=lambda: resolver("Aprobada")).pack(side="left")
        if fila["estado"] == "Pendiente":
            ttk.Button(acciones, text="En evaluación", command=lambda: resolver("En evaluación")).pack(side="left", padx=8)
        ttk.Button(acciones, text="Rechazar", command=lambda: resolver("Rechazada")).pack(side="left")
    ttk.Button(acciones, text="Cerrar", command=ventana.destroy).pack(side="right")


def solicitar(padre, ctx, version, actualizar):
    inicio, fin = limites(ctx)
    ventana, cuerpo = dialogo(padre, f"Nueva sustitución · Versión #{version}")
    paso = ttk.Frame(cuerpo)
    paso.pack(fill="both", expand=True)
    titulo(paso, "1. Selecciona las asignaciones", f"Período del {inicio} al {fin}. Usa fechas AAAA-MM-DD.")
    fechas = barra(paso)
    ttk.Label(fechas, text="Desde").pack(side="left")
    desde = ttk.Entry(fechas, width=12)
    desde.insert(0, str(min(max(date.today(), inicio), fin)))
    desde.pack(side="left", padx=6)
    duracion = lista(fechas, "Duración", 12, ("Definitiva", "Temporal"))
    ttk.Label(fechas, text="Hasta (incluido)").pack(side="left")
    hasta = ttk.Entry(fechas, width=12, state="disabled")
    hasta.pack(side="left", padx=6)
    datos = barra(paso)
    origen = lista(datos, "Saliente", 29)
    motivo = lista(datos, "Motivo", 23, su.MOTIVOS)
    asignaciones = defaultdict(list)
    personas = {}
    filas = []
    fecha_cargada = None
    seleccion = barra(paso)
    ttk.Label(seleccion, text="Usa Ctrl o Mayús para elegir varias materias o secciones.").pack(side="left")
    marco, vista = tabla(paso, (("seccion", "Sección", 160), ("materia", "Materia", 425),
                                ("horas", "Bloques", 95)), altura=7)
    vista.configure(selectmode="extended")
    marco.pack(fill="both", expand=True)
    ttk.Button(seleccion, text="Seleccionar todas",
               command=lambda: vista.selection_set(vista.get_children())).pack(side="right")

    def ajustar_duracion(*_):
        hasta.configure(state="normal" if duracion.current() else "disabled")
        if personas.get(origen.get()) is None:
            motivo.set("Cobertura de vacante")
        else:
            motivo.set("Ausencia temporal" if duracion.current() else "Retiro")

    def filtrar(*_):
        asignaciones.clear()
        for f in filas:
            if f["id_docente"] == personas.get(origen.get()):
                asignaciones[su.grupo(f)].append(f)
        llenar(vista, ((i, (g[0]["codigo_grupo"], g[0]["nombre_asignatura"], len(g)))
                       for i, g in enumerate(asignaciones.values())))
        ajustar_duracion()

    def recargar():
        nonlocal fecha_cargada
        try:
            fecha = leer_fecha(desde.get())
            if not inicio <= fecha <= fin:
                raise ValueError(f"Selecciona una fecha entre {inicio} y {fin}.")
            filas[:] = celdas(ctx, version, fecha)
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        fecha_cargada = fecha
        nombres = {f["id_docente"]: f"{f['docente']} · #{f['id_docente']}" if f["id_docente"] is not None
                   else f["docente"] for f in filas}
        previo = personas.get(origen.get())
        personas.clear()
        personas.update(opciones(origen, sorted(nombres.items(), key=lambda p: p[1]), previo))
        filtrar()

    def buscar():
        try:
            fecha = leer_fecha(desde.get())
            if fecha != fecha_cargada:
                recargar()
                if fecha_cargada == fecha:
                    advertir("Fecha actualizada", "Vuelve a seleccionar las asignaciones de esa fecha.", parent=ventana)
                return
            grupos = list(asignaciones.values())
            ids = frozenset(f["id_celda"] for i in vista.selection() for f in grupos[int(i)])
            if not ids:
                avisar_seleccion(vista, "al menos una materia y sección")
                return
            s = su.Solicitud(version, fecha, leer_fecha(hasta.get()) if duracion.current() else None,
                             personas[origen.get()], None, ids, motivo.get())
            escenario = su.cargar(ctx, s)
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        paso.pack_forget()
        elegir(ventana, cuerpo, paso, ctx, escenario, origen.get(), actualizar)

    origen.bind("<<ComboboxSelected>>", filtrar)
    duracion.bind("<<ComboboxSelected>>", ajustar_duracion)
    ttk.Button(fechas, text="Cargar fecha", command=recargar).pack(side="left")
    acciones = barra(paso)
    ttk.Button(acciones, text="Buscar reemplazos", style="Primary.TButton", command=buscar).pack(side="right")
    ttk.Button(acciones, text="Cancelar", command=ventana.destroy).pack(side="left")
    recargar()


def elegir(ventana, cuerpo, anterior, ctx, escenario, origen, actualizar):
    s = escenario.solicitud
    paso = ttk.Frame(cuerpo)
    paso.pack(fill="both", expand=True)
    titulo(paso, "2. Revisa el reemplazo", f"{origen}   ·   {len(s.ids)} bloques   ·   "
           f"Desde {s.desde} hasta {s.hasta or 'el final del período'}")
    candidato = lista(barra(paso), "Reemplazo", 67)
    candidatos = [(pk, f"{nombre} · #{pk} · {n}/{len(s.ids)} sin mover · {margen} h libres")
                  for pk, nombre, margen, n in escenario.candidatos()]
    if s.sale is not None:
        candidatos.append((None, "Pendiente de docente · reservar horas y salones"))
    personas = opciones(candidato, candidatos, candidatos[0][0] if candidatos else None)
    alcance = lista(barra(paso), "Alcance", 59, NIVELES)
    mensaje = ttk.Label(paso, wraplength=735)
    mensaje.pack(anchor="w", pady=6)
    marco, vista = tabla(paso, COLUMNAS, altura=7)
    marco.pack(fill="both", expand=True)
    acciones = barra(paso)
    propuesta = cambios = None

    def limpiar(*_):
        nonlocal propuesta, cambios
        propuesta = cambios = None
        enviar.state(["disabled"])
        llenar(vista, [])
        if personas.get(candidato.get()) is None:
            alcance.current(0)
            alcance.state(["disabled"])
        else:
            alcance.configure(state="readonly")
        if not candidatos or candidatos[0][0] is None:
            mensaje.config(text="Sin candidatos habilitados con carga suficiente. Prueba con menos asignaciones "
                                "o revisa la habilitación y la carga docente.")
        else:
            mensaje.config(text="Calcula la vista previa para comprobar disponibilidad, cruces y salones.")

    def mostrar(resultado):
        nonlocal cambios
        if isinstance(resultado, Exception):
            mensaje.config(text="Revisa los datos antes de volver a calcular.")
            informar_error(ventana, resultado)
            return
        cambios = resultado
        def describir(destino):
            _, dia, bloque, aula = destino
            b = escenario.franjas[dia, bloque]
            lugar = "Patio" if aula is None else escenario.aulas[aula]["nombre_ubicacion"]
            return f"{b['nombre_dia']} {hora(b['hora_inicio'])} · {lugar}"

        filas = []
        for i, f in escenario.propios.items():
            if i in cambios:
                antes = f"{f['nombre_dia']} {hora(f['hora_inicio'])} · {f['nombre_ubicacion']}"
                filas.append((i, ("Docente" if i in s.ids else "Ajuste", f["codigo_grupo"],
                                  f["nombre_asignatura"], antes, describir(cambios[i]))))
        llenar(vista, filas)
        mensaje.config(text=f"{len(s.ids)} bloques seleccionados   ·   {len(cambios) - len(s.ids)} ajustes adicionales. "
                       "El horario cambiará al aprobar la solicitud.")
        enviar.state(["!disabled"])

    pendiente = None

    def cancelar_consulta(evento):
        if evento.widget == paso and pendiente:
            ventana.after_cancel(pendiente)

    paso.bind("<Destroy>", cancelar_consulta)

    def calcular():
        nonlocal propuesta, pendiente
        limpiar()
        nivel = alcance.current() + 1
        if nivel == 3 and not confirmar_accion("Ampliar el alcance",
                "¿Permites proponer movimientos de otras materias de las mismas secciones?", parent=ventana):
            return
        propuesta = replace(escenario, solicitud=replace(s, entra=personas[candidato.get()], nivel=nivel))
        resultados = Queue()
        mensaje.config(text="Comprobando los bloques y buscando una solución…")
        for widget in (volver, previo, candidato, alcance):
            widget.state(["disabled"])

        def trabajar():
            try:
                resultados.put(propuesta.proponer())
            except Exception as error:
                resultados.put(error)

        def comprobar():
            nonlocal pendiente
            try:
                resultado = resultados.get_nowait()
            except Empty:
                pendiente = ventana.after(90, comprobar)
                return
            pendiente = None
            for widget in (volver, previo, candidato):
                widget.state(["!disabled"])
            if propuesta.solicitud.entra is not None:
                alcance.state(["!disabled"])
            mostrar(resultado)

        Thread(target=trabajar, daemon=True).start()
        pendiente = ventana.after(90, comprobar)

    def guardar():
        try:
            pk = su.registrar(ctx, propuesta, cambios)
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        padre = ventana.master
        ventana.destroy()
        actualizar()
        mostrar_guardado(padre, titulo="Solicitud pendiente",
                         mensaje=f"Solicitud #{pk} registrada. Abre «Ver detalle» para aprobarla.")

    def regresar():
        paso.destroy()
        anterior.pack(fill="both", expand=True)

    volver = ttk.Button(acciones, text="Atrás", command=regresar)
    volver.pack(side="left")
    enviar = ttk.Button(acciones, text="Registrar solicitud", style="Primary.TButton", command=guardar)
    enviar.pack(side="right")
    previo = ttk.Button(acciones, text="Vista previa", command=calcular)
    previo.pack(side="right", padx=8)
    if not candidatos:
        previo.state(["disabled"])
    candidato.bind("<<ComboboxSelected>>", limpiar)
    alcance.bind("<<ComboboxSelected>>", limpiar)
    limpiar()
