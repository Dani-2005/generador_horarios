"""Asignación de aulas por carrera y período académico."""
import tkinter as tk
from tkinter import ttk

from mysql.connector import Error

from unefa.asignacion_aulas import catalogo, exigir_admin, guardar_aulas, seleccion
from unefa.conexion import consultar
from unefa.vistas.interfaz import (
    AZUL_OSCURO, BLANCO, FUENTE, TEXTO, advertir, confirmar_accion, icono_pregunta,
    informar_error, interruptor, mostrar_aviso, mostrar_guardado, opciones, titulo,
)


def vista_asignacion_aulas(padre, contexto, ajustes):
    titulo(padre, "Asignación de aulas",
           "Elige los espacios de la carrera y el período seleccionados arriba. El patio de Defensa queda aparte.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona una carrera y un período académico.").pack(anchor="w")
        return
    exigir_admin(contexto)
    espacios = catalogo()
    if not espacios:
        ttk.Label(padre, text="Activa un espacio en Aulas y laboratorios para comenzar.").pack(anchor="w")
        return
    originales = seleccion(contexto.carrera, contexto.periodo)
    variables = {}
    periodos = consultar("""SELECT p.id_periodo, p.nombre_periodo FROM periodos_academicos p
        WHERE p.id_periodo<>%s AND EXISTS (SELECT 1 FROM espacios_carrera_periodo ep
        WHERE ep.id_carrera=%s AND ep.id_periodo=p.id_periodo)
        ORDER BY p.fecha_inicio DESC, p.id_periodo DESC""", (contexto.periodo, contexto.carrera))
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 10))
    ttk.Label(barra, text="Copiar desde").pack(side="left", padx=(0, 8))
    origen = ttk.Combobox(barra, state="readonly", width=23)
    origen.pack(side="left")
    mapa = opciones(origen, [(p["id_periodo"], p["nombre_periodo"]) for p in periodos])
    resumen = ttk.Label(padre, font=(FUENTE, 11, "bold"))
    resumen.pack(anchor="w", pady=(0, 10))

    def elegidos():
        return {pk for pk, var in variables.items() if var.get()}

    def actualizar():
        ids = elegidos()
        labs = sum("laboratorio" in e["tipo_espacio"].casefold() for e in espacios if e["id_espacio"] in ids)
        cambio = ids != originales
        resumen.configure(text=f"{len(ids)} de {len(espacios)} espacios asignados   ·   {labs} laboratorios"
                          + ("   ·   Cambios sin guardar" if cambio else ""))
        guardar_btn.state(["!disabled"] if cambio else ["disabled"])

    def copiar():
        if origen.get() not in mapa:
            return
        try:
            ids = seleccion(contexto.carrera, mapa[origen.get()])
        except Error as error:
            informar_error(padre, error)
            return
        if not ids.intersection(variables):
            advertir("Sin espacios activos", "El período de origen ya no tiene espacios disponibles.", parent=padre)
            return
        for pk, var in variables.items():
            var.set(pk in ids)
        actualizar()

    def guardar():
        nonlocal originales
        ids = elegidos()
        if not ids and not confirmar_accion("Quitar todos los espacios",
                "La carrera quedará sin espacios para generar horarios en este período. ¿Continuar?", parent=padre):
            return False
        try:
            guardar_aulas(contexto, ids, originales)
        except (Error, ValueError) as error:
            informar_error(padre, error)
            return False
        originales = ids
        actualizar()
        mostrar_guardado(padre.winfo_toplevel())
        return True

    def confirmar():
        if elegidos() == originales:
            return True
        respuesta = mostrar_aviso(padre, "Cambios sin guardar", icono_pregunta,
            mensaje="¿Quieres guardar la asignación de aulas antes de continuar?",
            acciones=(("Guardar", "Soft.TButton", "guardar"), ("Descartar", "Danger.TButton", "descartar"),
                      ("Cancelar", "TButton", None)), animar=ajustes["animaciones"])
        return guardar() if respuesta == "guardar" else respuesta == "descartar"

    copiar_btn = ttk.Button(barra, text="Copiar selección", command=copiar)
    copiar_btn.pack(side="left", padx=8)
    if not periodos:
        origen.state(["disabled"])
        copiar_btn.state(["disabled"])
    guardar_btn = ttk.Button(barra, text="Guardar cambios", command=guardar, style="Primary.TButton")
    guardar_btn.pack(side="right")
    caja = ttk.Frame(padre)
    caja.pack(fill="both", expand=True)
    lienzo = tk.Canvas(caja, bg=BLANCO, highlightthickness=0, yscrollincrement=18)
    scroll = ttk.Scrollbar(caja, orient="vertical", command=lienzo.yview)
    scroll.pack(side="right", fill="y")
    lienzo.configure(yscrollcommand=scroll.set)
    lienzo.pack(fill="both", expand=True)
    lista = tk.Frame(lienzo, bg=BLANCO)
    ventana = lienzo.create_window(0, 0, window=lista, anchor="nw")
    lienzo.bind("<Configure>", lambda e: lienzo.itemconfigure(ventana, width=e.width))
    lista.bind("<Configure>", lambda e: lienzo.configure(scrollregion=lienzo.bbox("all")))
    lista.columnconfigure(0, weight=3)
    lista.columnconfigure(1, weight=1)
    for i, e in enumerate([None, *espacios]):
        fondo = AZUL_OSCURO if not i else (BLANCO if i % 2 else "#F4F7FC")
        if e is None:
            campos = ("Espacio", "Tipo", "Planta", "Asignado")
        else:
            campos = (e["nombre_ubicacion"], e["tipo_espacio"], {1: "Baja", 2: "Alta"}.get(e["planta"], "—"))
            pk = e["id_espacio"]
            variables[pk] = tk.BooleanVar(lista, value=pk in originales)
            interruptor(lista, variables[pk], fondo=fondo, comando=actualizar, ajustes=ajustes).grid(
                row=i, column=3, sticky="nsew", ipady=5)
        for j, valor in enumerate(campos):
            tk.Label(lista, text=valor, anchor="w", bg=fondo, fg=TEXTO if i else BLANCO,
                     font=(FUENTE, 10, "normal" if i else "bold"), padx=12, pady=9,
                     wraplength=265 if not j else 180).grid(row=i, column=j, sticky="nsew")

    def rueda(evento):
        lienzo.yview_scroll(-1 if evento.delta > 0 else 1, "units")
        return "break"

    for widget in [lienzo, lista, *lista.winfo_children()]:
        widget.bind("<MouseWheel>", rueda)
    actualizar()
    return confirmar
