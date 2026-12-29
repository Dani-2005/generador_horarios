"""Navegación lateral por área de trabajo."""
import tkinter as tk
from time import monotonic
from tkinter import ttk

from mysql.connector import Error

from unefa.sustituciones import habilitadas
from unefa.vistas.interfaz import AZUL_CLARO, AZUL_OSCURO, AZUL_REY, BLANCO, DORADO, FUENTE, icono, informar_error


GRUPOS = (
    ("Inicio", (("Panel principal", "\ue80f"),)),
    ("Gestión académica", (("Carreras", "\ue7be"), ("Períodos académicos", "\ue787"),
                           ("Semestres", "\ue8f1"), ("Pensum", "\ue736"), ("Secciones", "\ue902"))),
    ("Gestión docente", (("Docentes", "\ue77b"), ("Asignación de materias", "\ue8a5"),
                         ("Disponibilidad", "\ue823"), ("Carga académica", "\ue9d9"),
                         ("Sustituciones docentes", "\ue8ab"))),
    ("Infraestructura", (("Aulas y laboratorios", "\ue707"),)),
    ("Planificación", (("Restricciones", "\ue72e"), ("Validación de datos", "\ue73e"),
                       ("Generar horarios", "\ue945"), ("Horarios generados", "\ue787"))),
    ("Reportes", (("Por sección", "\ue902"), ("Por docente", "\ue77b"), ("Por aula", "\ue707"))),
    ("Administración", (("Usuarios", "\ue716"), ("Configuración", "\ue713"))),
)


def crear_menu(lateral, vistas, navegar, ajustes):
    lista = tk.Canvas(lateral, bg=AZUL_OSCURO, highlightthickness=0, width=1)
    scroll = ttk.Scrollbar(lateral, orient="vertical", command=lista.yview)
    lista.configure(yscrollcommand=scroll.set, yscrollincrement=18)
    lista.pack(side="left", fill="both", expand=True)
    menu = tk.Frame(lista, bg=AZUL_OSCURO)
    ventana = lista.create_window(0, 0, anchor="nw", window=menu)
    paneles, botones, cabeceras = {}, {}, {}
    expandida = None
    pendiente = None
    activa = None

    def ajustar(_):
        lista.itemconfigure(ventana, width=lista.winfo_width())
        lista.configure(scrollregion=lista.bbox("all"))
        if menu.winfo_reqheight() > lista.winfo_height():
            scroll.pack(side="right", fill="y")
        else:
            scroll.pack_forget()
            lista.yview_moveto(0)

    def cancelar(_=None):
        nonlocal pendiente
        if pendiente is not None:
            menu.after_cancel(pendiente)
            pendiente = None

    def desplegar(grupo, animar=True):
        nonlocal expandida
        if grupo == expandida:
            return
        if grupo == "Gestión docente" and "Sustituciones docentes" in botones:
            boton = botones["Sustituciones docentes"][0]
            try:
                activo = habilitadas()
            except (Error, ValueError) as error:
                activo = False
                informar_error(menu, error)
            boton.configure(state="normal" if activo else "disabled", disabledforeground="#8995B2",
                            cursor="hand2" if activo else "arrow")
        cancelar()
        expandida = grupo
        cambios = []
        for nombre, cabecera in cabeceras.items():
            abierto = nombre == expandida
            cabecera.configure(text=("▾   " if abierto else "▸   ") + nombre,
                               fg=DORADO if abierto else "#C3D1EF")
            panel = paneles[nombre]
            marco = panel.master
            inicio = marco.winfo_reqheight() if marco.winfo_manager() else 0
            if not abierto and not inicio:
                continue
            if animar and ajustes["animaciones"]:
                # El marco recorta el contenido sin comprimir los botones.
                marco.grid_propagate(False)
                cambios.append((marco, inicio, panel.winfo_reqheight() if abierto else 0))
            elif abierto:
                marco.grid_propagate(True)
                marco.pack(fill="x")
            else:
                marco.pack_forget()

        def avanzar():
            nonlocal pendiente, anterior, t
            ahora = monotonic()
            # Evita saltos si Windows tarda en dibujar un panel por primera vez.
            t = min(1, t + min(ahora - anterior, 0.032) / 0.21)
            anterior = ahora
            progreso = t * t * (3 - 2 * t)
            for marco, inicio, fin in cambios:
                altura = round(inicio + (fin - inicio) * progreso)
                if altura:
                    marco.configure(height=altura)
                    if not marco.winfo_manager():
                        marco.pack(fill="x")
                    if t == 1:
                        marco.grid_propagate(True)
                else:
                    marco.pack_forget()
            pendiente = menu.after(15, avanzar) if t < 1 else None

        if cambios:
            anterior = monotonic()
            t = 0
            avanzar()

    def seleccionar(nombre):
        nonlocal activa
        activa = nombre
        grupo = botones[nombre][1]
        if grupo != "Inicio":
            desplegar(grupo)
        for clave, (boton, _) in botones.items():
            boton.configure(bg=AZUL_REY if clave == activa else AZUL_OSCURO,
                            fg=BLANCO if clave == activa else AZUL_CLARO)

    def desplazar(evento):
        if menu.winfo_reqheight() > lista.winfo_height():
            lista.yview_scroll(-2 if evento.delta > 0 else 2, "units")

    lista.bind("<Configure>", ajustar)
    menu.bind("<Configure>", ajustar)
    menu.bind("<Destroy>", cancelar)
    estilo = dict(bg=AZUL_OSCURO, activebackground="#1C3163", activeforeground=BLANCO,
                  relief="flat", anchor="w", bd=0, cursor="hand2", highlightthickness=1,
                  highlightbackground=AZUL_OSCURO, highlightcolor=AZUL_CLARO)
    for grupo, entradas in GRUPOS:
        disponibles = [(n, g) for n, g in entradas if n in vistas]
        if not disponibles:
            continue
        bloque = tk.Frame(menu, bg=AZUL_OSCURO)
        bloque.pack(fill="x", pady=2)
        if grupo != "Inicio":
            cabecera = tk.Button(bloque, font=(FUENTE, 10, "bold"), padx=14, pady=7, **estilo,
                                 command=lambda g=grupo: desplegar(None if expandida == g else g))
            cabecera.pack(fill="x")
            cabeceras[grupo] = cabecera
        marco = tk.Frame(bloque, bg=AZUL_OSCURO)
        marco.columnconfigure(0, weight=1)
        panel = paneles[grupo] = tk.Frame(marco, bg=AZUL_OSCURO)
        panel.grid(row=0, column=0, sticky="ew")
        if grupo == "Inicio":
            marco.pack(fill="x")
        for nombre, glifo in disponibles:
            boton = tk.Button(panel, text=nombre, command=lambda n=nombre: navegar(n),
                              fg=AZUL_CLARO, font=(FUENTE, 10), padx=10, pady=5, compound="left", **estilo)
            boton.icono = icono(boton, glifo, AZUL_CLARO)
            if boton.icono:
                boton.config(image=boton.icono, text=f"  {nombre}")
            boton.pack(fill="x", padx=10, pady=1)
            boton.bind("<Enter>", lambda e, n=nombre: e.widget.configure(
                bg=AZUL_REY if n == activa else "#1C3163"))
            boton.bind("<Leave>", lambda e, n=nombre: e.widget.configure(
                bg=AZUL_REY if n == activa else AZUL_OSCURO))
            botones[nombre] = (boton, grupo)

    for control in (lista, menu, *menu.winfo_children(), *cabeceras.values(), *paneles.values(),
                    *(boton for boton, _ in botones.values())):
        control.bind("<MouseWheel>", desplazar)
    desplegar("Gestión académica", animar=False)
    return seleccionar
