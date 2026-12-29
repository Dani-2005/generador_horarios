"""Componentes compartidos de la interfaz de escritorio."""

import os
from pathlib import Path
import tkinter as tk
from time import monotonic
from tkinter import messagebox, ttk

from mysql.connector import Error
from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageTk

AZUL_OSCURO = "#0B1940"
AZUL_REY = "#234CCC"
AZUL_CLARO = "#EAF0FF"
BLANCO = "#FFFFFF"
FONDO = "#F4F6FB"
TEXTO = "#142346"
SECUNDARIO = "#50617E"
BORDE = "#DCE3F1"
DORADO = "#F8CB73"
FUENTE = "Segoe UI"
LEMA = "Excelencia Educativa, Abierta al Pueblo"
ESCUDO = Path(__file__).resolve().parents[1] / "recursos" / "escudo_unefa.png"


def escudo(padre, dimensiones):
    with Image.open(ESCUDO) as archivo:
        imagen = archivo.convert("RGBA")
    imagen = imagen.crop(imagen.getchannel("A").getbbox())
    imagen.thumbnail(dimensiones, Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(imagen, master=padre)


def icono(padre, glifo, color):
    archivo = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts" / "segmdl2.ttf"
    try:
        fuente = ImageFont.truetype(str(archivo), 34)
    except OSError:
        return None
    imagen = Image.new("RGBA", (44, 44))
    izquierda, arriba, derecha, abajo = fuente.getbbox(glifo)
    centro = ((44 - derecha - izquierda) / 2, (44 - abajo - arriba) / 2)
    ImageDraw.Draw(imagen).text(centro, glifo, font=fuente, fill=color)
    imagen = imagen.resize((22, 22), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(imagen, master=padre)


def imagen_interruptor(posicion):
    """Dibuja el recorrido desde el extremo gris (0) hasta el azul (1)."""
    imagen = Image.new("RGBA", (144, 78))
    dibujo = ImageDraw.Draw(imagen)
    canales = zip(ImageColor.getrgb(SECUNDARIO), ImageColor.getrgb(AZUL_REY))
    color = tuple(round(a + (b - a) * posicion) for a, b in canales)
    dibujo.rounded_rectangle((0, 0, 143, 77), radius=39, fill=color)
    x = 9 + round(66 * posicion)
    dibujo.ellipse((x, 9, x + 59, 68), fill=BLANCO)
    return imagen.resize((48, 26), Image.Resampling.LANCZOS)


def interruptor(padre, variable, *, textos=("No", "Sí"), fondo=FONDO, comando=None, ajustes=None):
    if isinstance(textos, str):
        textos = (textos, textos)
    posicion = float(variable.get())
    pendiente = None
    imagen = ImageTk.PhotoImage(imagen_interruptor(posicion), master=padre)

    def cancelar(evento=None):
        nonlocal pendiente
        if pendiente is not None:
            control.after_cancel(pendiente)
            pendiente = None

    def cambiar(*_):
        nonlocal posicion, pendiente
        cancelar()
        destino = float(variable.get())
        control.configure(text=" " + textos[variable.get()])
        if posicion == destino or (ajustes is not None and not ajustes["animaciones"]):
            posicion = destino
            imagen.paste(imagen_interruptor(posicion))
            return

        origen = posicion
        duracion = .20 * abs(destino - origen)
        inicio = monotonic()

        def avanzar():
            nonlocal posicion, pendiente
            t = min(1.0, (monotonic() - inicio) / duracion)
            progreso = t * t * (3 - 2 * t)
            posicion = origen + (destino - origen) * progreso
            imagen.paste(imagen_interruptor(posicion))
            pendiente = control.after(15, avanzar) if t < 1 else None

        pendiente = control.after(15, avanzar)

    control = tk.Checkbutton(padre, variable=variable, indicatoron=False, compound="left",
                             command=comando, bg=fondo, activebackground=fondo, selectcolor=fondo,
                             fg=TEXTO, font=(FUENTE, 10, "bold"), relief="flat", offrelief="flat",
                             bd=0, cursor="hand2", highlightbackground=fondo, highlightcolor=AZUL_REY,
                             takefocus=True, anchor="w", image=imagen, text=" " + textos[variable.get()])
    # Reserva el texto más ancho para que el interruptor no salte al cambiar la etiqueta.
    ancho = max(control.tk.call("font", "measure", control.cget("font"), " " + texto) for texto in textos)
    control.configure(width=imagen.width() + ancho + 4)
    # También se actualiza si el formulario cambia el valor sin pulsar el botón.
    enlace = variable.trace_add("write", cambiar)

    def limpiar(_):
        cancelar()
        variable.trace_remove("write", enlace)

    control.bind("<Destroy>", limpiar, add="+")
    return control


def fondo_institucional(padre, altura):
    lienzo = tk.Canvas(padre, bg=AZUL_OSCURO, height=altura, highlightthickness=0)

    def dibujar(evento):
        ancho, alto = evento.width, evento.height
        lienzo.delete("trama")
        # Retícula de un horario, con bloques que se alinean por día y franja.
        paso = max(17, min(40, ancho // 19))
        x = ancho - 6 * paso
        y = alto * (.70 if alto > 300 else .16)
        for columna in range(7):
            xx = x + columna * paso
            lienzo.create_line(xx, y, xx, y + 5 * paso, fill="#24365F", tags="trama")
        for fila in range(6):
            yy = y + fila * paso
            lienzo.create_line(x, yy, ancho, yy, fill="#24365F", tags="trama")
        for col, fila, largo, color in ((0, 2, 2, "#244D98"), (2, 0, 2, "#3A6EE3"),
                                       (4, 1, 2, "#CDA85F"), (2, 3, 3, "#203E79"),
                                       (5, 4, 1, "#3562C3")):
            xx, yy = x + col * paso, y + fila * paso
            lienzo.create_rectangle(xx+3, yy+4, xx+largo*paso-3, yy+paso-4,
                                    fill=color, outline="", tags="trama")
        lienzo.tag_lower("trama")

    lienzo.bind("<Configure>", dibujar)
    return lienzo


def animar_entrada(widget, distancia=12):
    """Desplaza suavemente un elemento gestionado con place hasta su posición final."""
    inicio = monotonic()
    pendiente = None

    def avanzar():
        nonlocal pendiente
        progreso = min(1, (monotonic() - inicio) / .20)
        widget.place_configure(y=round(distancia * (1 - progreso) ** 3))
        pendiente = widget.after(16, avanzar) if progreso < 1 else None

    def cancelar(evento):
        if evento.widget == widget and pendiente is not None:
            widget.after_cancel(pendiente)

    widget.bind("<Destroy>", cancelar, add="+")
    avanzar()


def configurar_tema(root):
    root.configure(bg=FONDO)
    if not hasattr(root, "escudo_ventana"):
        root.escudo_ventana = escudo(root, (30, 30))
        root.iconphoto(True, root.escudo_ventana)
    estilo = ttk.Style(root)
    estilo.theme_use("clam")
    estilo.configure(".", font=(FUENTE, 10), background=FONDO, foreground=TEXTO)
    estilo.configure("TFrame", background=FONDO)
    estilo.configure("Card.TFrame", background=BLANCO)
    estilo.configure("TLabel", background=FONDO)
    estilo.configure("Card.TLabel", background=BLANCO)
    estilo.configure("Muted.TLabel", foreground=SECUNDARIO)
    estilo.configure("Title.TLabel", font=(FUENTE, 24, "bold"))
    estilo.configure("CardTitle.TLabel", background=BLANCO, font=(FUENTE, 16, "bold"))
    estilo.configure("TButton", padding=(14, 8), background=BLANCO, bordercolor=BORDE,
                     lightcolor=BLANCO, darkcolor=BLANCO, relief="flat")
    estilo.map("TButton", background=[("active", AZUL_CLARO)], bordercolor=[("focus", AZUL_REY)])
    estilo.configure("Primary.TButton", padding=(16, 9), background=AZUL_REY, foreground=BLANCO,
                     bordercolor=AZUL_REY, lightcolor=AZUL_REY, darkcolor=AZUL_REY,
                     font=(FUENTE, 10, "bold"))
    estilo.map("Primary.TButton", background=[("disabled", "#E5EAF5"), ("active", "#193AA6")],
               foreground=[("disabled", SECUNDARIO), ("!disabled", BLANCO)])
    estilo.configure("Link.TButton", background=BLANCO, foreground=AZUL_REY, borderwidth=0,
                     bordercolor=BLANCO, padding=(0, 5), anchor="w")
    estilo.configure("Login.TCheckbutton", background=BLANCO, foreground=SECUNDARIO, padding=(0, 4))
    estilo.map("Login.TCheckbutton", background=[("active", BLANCO)])
    estilo.configure("TEntry", padding=(10, 8), fieldbackground=BLANCO, bordercolor=BORDE,
                     lightcolor=BLANCO, darkcolor=BLANCO)
    estilo.map("TEntry", bordercolor=[("focus", AZUL_REY)])
    estilo.configure("TCombobox", padding=(8, 6), fieldbackground=BLANCO, background=BLANCO,
                     bordercolor=BORDE, lightcolor=BLANCO, darkcolor=BLANCO, arrowsize=13)
    estilo.map("TCombobox", fieldbackground=[("disabled", "#F0F3FA"), ("readonly", BLANCO)],
               bordercolor=[("focus", AZUL_REY)])
    estilo.configure("Treeview", rowheight=34, fieldbackground=BLANCO, background=BLANCO,
                     bordercolor=BORDE, lightcolor=BLANCO, darkcolor=BLANCO)
    estilo.configure("Treeview.Heading", background="#EDF1FA", foreground=AZUL_OSCURO,
                     font=(FUENTE, 10, "bold"), padding=(8, 8), relief="flat",
                     bordercolor="#EDF1FA", lightcolor="#EDF1FA", darkcolor="#EDF1FA")
    for direccion in ("Horizontal", "Vertical"):
        estilo.configure(f"{direccion}.TScrollbar", troughcolor=FONDO, background="#C5D0E6",
                         bordercolor=FONDO, lightcolor=FONDO, darkcolor=FONDO, arrowsize=11)
    estilo.map("Treeview", background=[("selected", AZUL_REY)], foreground=[("selected", BLANCO)])
    estilo.configure("TNotebook", borderwidth=0, background=FONDO, tabmargins=(0, 2, 0, 6))
    estilo.configure("TNotebook.Tab", padding=(14, 7), background="#E4EAF5", foreground=SECUNDARIO,
                     font=(FUENTE, 10, "bold"), borderwidth=0)
    estilo.map("TNotebook.Tab", background=[("selected", AZUL_REY), ("active", AZUL_CLARO)],
               foreground=[("selected", BLANCO), ("active", AZUL_OSCURO)])


def titulo(padre, nombre, descripcion=None):
    cabecera = ttk.Frame(padre)
    cabecera.pack(fill="x")
    tk.Frame(cabecera, width=4, background=AZUL_REY).pack(side="left", fill="y", pady=5, padx=(0, 11))
    ttk.Label(cabecera, text=nombre, style="Title.TLabel").pack(side="left")
    if descripcion:
        ttk.Label(padre, text=descripcion, style="Muted.TLabel", wraplength=760).pack(
            anchor="w", pady=(4, 16),
        )
    else:
        ttk.Frame(padre, height=12).pack()


def tabla(padre, columnas, altura=12):
    marco = tk.Frame(padre, bg=BLANCO, highlightbackground=BORDE, highlightthickness=1)
    vista = ttk.Treeview(marco, columns=[clave for clave, _, _ in columnas],
                        show="headings", height=altura, selectmode="browse")
    for clave, etiqueta, ancho in columnas:
        vista.heading(clave, text=etiqueta, anchor="w")
        vista.column(clave, width=ancho, minwidth=min(54, ancho), anchor="w")
    barra_y = ttk.Scrollbar(marco, orient="vertical", command=vista.yview)
    barra_x = ttk.Scrollbar(marco, orient="horizontal", command=vista.xview)
    vista.configure(yscrollcommand=barra_y.set, xscrollcommand=barra_x.set)
    vista.grid(row=0, column=0, sticky="nsew")
    barra_y.grid(row=0, column=1, sticky="ns")
    barra_x.grid(row=1, column=0, sticky="ew")
    marco.rowconfigure(0, weight=1)
    marco.columnconfigure(0, weight=1)
    vista.tag_configure("alterno", background="#F6F8FD")
    return marco, vista


def llenar(vista, filas):
    vista.delete(*vista.get_children())
    for indice, (identificador, valores) in enumerate(filas):
        vista.insert("", "end", iid=str(identificador), values=tuple(
            "" if valor is None else valor for valor in valores
        ), tags=("alterno",) if indice % 2 else ())


def opciones(widget, pares, valor=None, vacio=None):
    mapa = dict((etiqueta, identificador) for identificador, etiqueta in pares)
    if vacio is not None:
        mapa = {vacio: None, **mapa}
    widget.configure(values=list(mapa))
    widget.set(next((etiqueta for etiqueta, identificador in mapa.items()
                     if identificador == valor), next(iter(mapa), "")))
    return mapa


def _posicion_centrada(origen, tamano, area):
    """Centra el diálogo y conserva su esquina superior dentro del área útil."""
    x1, y1, x2, y2 = origen
    ancho, alto = tamano
    izquierda, arriba, derecha, abajo = area
    x = max(izquierda, min((x1 + x2 - ancho) // 2, derecha - ancho))
    y = max(arriba, min((y1 + y2 - alto) // 2, abajo - alto))
    return x, y


def _posicion_windows(ventana, origen):
    """Usa los marcos completos y el monitor de la ventana que abrió el diálogo."""
    import ctypes as ct
    from ctypes import wintypes as wt

    class InfoMonitor(ct.Structure):
        _fields_ = [("tamano", wt.DWORD), ("monitor", wt.RECT), ("trabajo", wt.RECT), ("flags", wt.DWORD)]

    usuario = ct.WinDLL("user32")
    principal = wt.HWND(int(origen.frame(), 0))
    modal = wt.HWND(int(ventana.frame(), 0))
    usuario.MonitorFromWindow.restype = wt.HANDLE
    monitor = usuario.MonitorFromWindow(principal, 2)  # MONITOR_DEFAULTTONEAREST
    info = InfoMonitor()
    info.tamano = ct.sizeof(info)
    padre, hija = wt.RECT(), wt.RECT()
    if not (monitor and usuario.GetMonitorInfoW(wt.HANDLE(monitor), ct.byref(info))
            and usuario.GetWindowRect(principal, ct.byref(padre))
            and usuario.GetWindowRect(modal, ct.byref(hija))
            and hija.right - hija.left > 1 and hija.bottom - hija.top > 1):
        return None
    area = info.trabajo
    return _posicion_centrada(
        (padre.left, padre.top, padre.right, padre.bottom),
        (hija.right - hija.left, hija.bottom - hija.top),
        (area.left, area.top, area.right, area.bottom),
    )


def dialogo(padre, nombre):
    origen = padre.winfo_toplevel()
    ventana = tk.Toplevel(padre)
    ventana.withdraw()
    ventana.title(nombre)
    ventana.transient(origen)
    ventana.configure(bg=FONDO)
    tk.Frame(ventana, height=3, bg=AZUL_REY).pack(fill="x")
    cuerpo = ttk.Frame(ventana, padding=20)
    cuerpo.pack(fill="both", expand=True)

    def mostrar():
        nonlocal pendiente
        pendiente = None
        ventana.update_idletasks()
        if not ventana.winfo_exists():
            return
        posicion = _posicion_windows(ventana, origen) if os.name == "nt" and origen.winfo_ismapped() else None
        if posicion is None:
            ventana.tk.call("tk::PlaceWindow", ventana, "widget", origen)
        else:
            x, y = posicion
            # Un monitor a la izquierda del principal puede tener coordenadas negativas.
            ventana.geometry(f"+{x}+{y}")
            ventana.deiconify()
        ventana.grab_set()

    def cancelar(evento):
        if evento.widget == ventana and pendiente is not None:
            ventana.after_cancel(pendiente)

    # En Windows un callback de after_idle aún puede recibir un marco de 1 × 1.
    # El siguiente turno permite que update_idletasks complete el diseño oculto.
    pendiente = ventana.after(0, mostrar)
    ventana.bind("<Destroy>", cancelar, add="+")
    return ventana, cuerpo


def avisar_seleccion(control, elemento):
    messagebox.showwarning("Selección necesaria", f"Selecciona {elemento}.", parent=control.winfo_toplevel())
    control.focus_set()


def informar_error(padre, error):
    detalle = error.msg if isinstance(error, Error) else str(error)
    messagebox.showerror("No se pudo completar la operación", detalle, parent=padre)
