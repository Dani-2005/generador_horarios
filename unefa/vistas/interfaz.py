"""Componentes compartidos de la interfaz de escritorio."""

import os
import unicodedata
from pathlib import Path
import tkinter as tk
from time import monotonic
from tkinter import ttk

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


def animar_desplegables(root):
    """Comparte la transición de los desplegables nativos de esta ventana."""
    tkcall = root.tk.call
    pendientes = {}
    posiciones = {}
    cerrando = set()
    nativo = "::ttk::combobox::UnpostOriginal"

    def detener(lista):
        tarea = pendientes.pop(lista, None)
        if tarea is not None:
            root.after_cancel(tarea)

    def limpiar(evento):
        lista = str(evento.widget)
        detener(lista)
        posiciones.pop(lista, None)
        en_cierre = lista in cerrando
        cerrando.discard(lista)
        if evento.type != tk.EventType.Destroy and tkcall("winfo", "exists", lista):
            if en_cierre:
                tkcall("wm", "attributes", lista, "-disabled", False)
            tkcall("wm", "attributes", lista, "-alpha", 1.0)

    def animar(lista, cierre=False):
        detener(lista)
        x, y, recorrido = posiciones[lista]
        origen = float(tkcall("wm", "attributes", lista, "-alpha")) if cierre else 0.15
        inicio = monotonic()

        def avanzar():
            pendientes.pop(lista, None)
            if lista not in posiciones or not tkcall("winfo", "ismapped", lista):
                return
            t = min(1.0, (monotonic() - inicio) / (0.16 if cierre else 0.18))
            if cierre and t >= 1:
                tkcall(nativo, tkcall("winfo", "parent", lista))
                return
            opacidad = origen * (1 - t*t*(3 - 2*t)) if cierre else 1 - (1 - origen) * (1 - t)**2
            progreso = min(1.0, max(0.0, (1 - opacidad) / 0.85))
            desplazamiento = round(recorrido * progreso**1.5)
            tkcall("wm", "attributes", lista, "-alpha", opacidad)
            tkcall("wm", "geometry", lista, f"+{x}+{y + desplazamiento}")
            if t < 1:
                pendientes[lista] = root.after(15, avanzar)

        avanzar()

    def abrir(evento):
        if not root.ajustes_interfaz.get("animaciones", True):
            return
        # El popup lo crea Tcl internamente y no tiene un widget Python propio.
        lista = str(evento.widget)
        combo = tkcall("winfo", "parent", lista)
        x = tkcall("winfo", "rootx", lista)
        y = tkcall("winfo", "rooty", lista)
        arriba = y < tkcall("winfo", "rooty", combo)
        posiciones[lista] = x, y, round(root.winfo_fpixels("6p")) * (1 if arriba else -1)
        animar(lista)

    def cerrar(combo):
        lista = combo + ".popdown"
        if lista in cerrando:
            return
        if (lista not in posiciones or not root.ajustes_interfaz.get("animaciones", True)
                or float(tkcall("wm", "attributes", lista, "-alpha")) <= 0.16):
            return tkcall(nativo, combo)
        cerrando.add(lista)
        # Devuelve el foco y el control del ratón antes del último fotograma.
        tkcall("::ttk::combobox::UnmapPopdown", lista)
        if lista in cerrando:
            tkcall("wm", "attributes", lista, "-disabled", True)
            animar(lista, cierre=True)

    def antes_de_abrir(*_):
        for lista in tuple(cerrando):
            tkcall(nativo, tkcall("winfo", "parent", lista))

    root.bind_class("ComboboxPopdown", "<Map>", abrir, add="+")
    root.bind_class("ComboboxPopdown", "<Unmap>", limpiar, add="+")
    root.bind_class("ComboboxPopdown", "<Destroy>", limpiar, add="+")
    # Unmap llega después de ocultar la lista. En Windows, aplaza solo el
    # retiro de la ventana y conserva los manejadores de selección de ttk.
    if tkcall("tk", "windowingsystem") == "win32":
        # El borde del desplegable puede pasar bajo el puntero durante la
        # apertura. Listbox iniciaría un desplazamiento repetido aunque el
        # clic se haya hecho en el combo y se suelte fuera de la lista.
        def al_salir_del_borde(evento):
            ventana = tkcall("winfo", "toplevel", str(evento.widget))
            if ventana in pendientes:
                return "break"

        def detener_desplazamiento(evento):
            # Cancela solo la repetición de esta lista. La rueda sigue a
            # cargo de Listbox, con su velocidad y dirección habituales.
            tkcall("after", "cancel", ("tk::ListboxAutoScan", str(evento.widget)))

        root.bind_class("ComboboxListbox", "<B1-Leave>", al_salir_del_borde, add="+")
        for evento in ("<MouseWheel>", "<Unmap>"):
            root.bind_class("ComboboxListbox", evento, detener_desplazamiento, add="+")
        tkcall("rename", "::ttk::combobox::Unpost", nativo)
        tkcall("interp", "alias", "", "::ttk::combobox::Unpost", "", root.register(cerrar))
        tkcall("trace", "add", "execution", "::ttk::combobox::Post", "enter", root.register(antes_de_abrir))


def configurar_tema(root):
    root.configure(bg=FONDO)
    if not hasattr(root, "ajustes_interfaz"):
        root.ajustes_interfaz = {}
        animar_desplegables(root)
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
    from unefa.vistas.botones import configurar_botones
    configurar_botones(root)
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


_VOCALES = str.maketrans("áéíóúü", "aeiouu")


def texto_busqueda(valor):
    """Ignora acentos y mayúsculas en los filtros, conservando la ñ."""
    return unicodedata.normalize("NFC", str(valor).casefold()).translate(_VOCALES)


def aviso_periodo(padre, detalle="", *, por_periodo=False):
    mensaje = ("Estos datos corresponden al período seleccionado." if por_periodo
               else "Estos datos no dependen del período.")
    banda = tk.Frame(padre, bg=AZUL_CLARO)
    banda.pack(fill="x", pady=(0, 10))
    tk.Frame(banda, width=3, bg=AZUL_REY).pack(side="left", fill="y")
    texto = tk.Label(banda, text=mensaje + (" " + detalle if detalle else ""),
                     bg=AZUL_CLARO, fg=AZUL_OSCURO, font=(FUENTE, 10, "bold"),
                     anchor="w", justify="left", wraplength=700)
    texto.pack(fill="x", padx=10, pady=6)
    banda.bind("<Configure>", lambda e: texto.configure(wraplength=max(100, e.width - 30)))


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


def dialogo(padre, nombre, *, encabezado=True, modal=True):
    origen = padre.winfo_toplevel()
    ventana = tk.Toplevel(padre)
    ventana.withdraw()
    ventana.title(nombre)
    ventana.transient(origen)
    ventana.configure(bg=FONDO)
    if encabezado:
        tk.Frame(ventana, height=3, bg=AZUL_REY).pack(fill="x")
    else:
        ventana.overrideredirect(True)
        ventana.configure(highlightthickness=1, highlightbackground=BORDE)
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
        if modal:
            ventana.grab_set()

    def cancelar(evento):
        if evento.widget == ventana and pendiente is not None:
            ventana.after_cancel(pendiente)

    # En Windows un callback de after_idle aún puede recibir un marco de 1 × 1.
    # El siguiente turno permite que update_idletasks complete el diseño oculto.
    pendiente = ventana.after(0, mostrar)
    ventana.bind("<Destroy>", cancelar, add="+")
    return ventana, cuerpo


def mostrar_aviso(padre, titulo, dibujar, *, animar=True, mensaje=None, acciones=()):
    """Los avisos con acciones esperan una elección y devuelven None al cancelar."""
    respuesta = None
    origen = padre.winfo_toplevel()
    fondo = tk.Toplevel(padre)
    fondo.withdraw()
    fondo.overrideredirect(True)
    fondo.transient(origen)
    fondo.configure(bg="#071431")
    opacidad = .55
    fondo.attributes("-alpha", 0.0 if animar else opacidad)

    def ajustar_fondo(evento=None):
        if evento is not None and evento.widget != origen:
            return
        ancho, alto = origen.winfo_width(), origen.winfo_height()
        x, y = origen.winfo_rootx(), origen.winfo_rooty()
        fondo.geometry(f"{ancho}x{alto}+{x}+{y}")
        if evento is not None and ventana.winfo_ismapped():
            x += (ancho - ventana.winfo_width()) // 2
            y += (alto - ventana.winfo_height()) // 2
            ventana.geometry(f"+{x}+{y}")

    ajustar_fondo()
    fondo.deiconify()
    # Una confirmación informativa nunca debe capturar los clics de la aplicación.
    ventana, cuerpo = dialogo(padre, titulo, encabezado=False, modal=False)
    enlace = origen.bind("<Configure>", ajustar_fondo, add="+")
    revision = None
    pendiente = None
    cerrando = False

    def restaurar(evento):
        if evento.widget == ventana:
            ventana.after_cancel(orden)
            origen.unbind("<Configure>", enlace)
            origen.unbind("<FocusIn>", al_volver)
            origen.unbind("<Unmap>", al_minimizar)
            if revision is not None:
                ventana.after_cancel(revision)
            if fondo.winfo_exists():
                fondo.destroy()

    ventana.bind("<Destroy>", restaurar, add="+")

    def cerrar_aviso(evento=None, *, devolver_foco=False):
        if ventana.winfo_exists():
            # En Windows, destruir primero el aviso puede dejar la aplicación
            # sin foco incluso al volver a pulsar en un campo de texto.
            if devolver_foco and padre.winfo_exists():
                padre.focus_set()
            ventana.destroy()
        return "break"

    def desvanecer(evento=None, *, devolver_foco=False):
        nonlocal pendiente, cerrando
        if cerrando:
            return "break"
        cerrando = True
        if pendiente is not None:
            ventana.after_cancel(pendiente)
            pendiente = None
        alfa = float(ventana.attributes("-alpha"))
        inicio_salida = monotonic()

        def salir():
            nonlocal pendiente
            t = min(1, (monotonic() - inicio_salida) / .24)
            if not animar or not alfa or t >= 1:
                pendiente = None
                cerrar_aviso(devolver_foco=devolver_foco)
                return
            intensidad = alfa * (1 - t*t*(3 - 2*t))
            ventana.attributes("-alpha", intensidad)
            fondo.attributes("-alpha", opacidad * intensidad)
            pendiente = ventana.after(15, salir)

        salir()
        return "break"

    def aceptar_aviso(evento=None):
        return desvanecer(devolver_foco=True)

    def elegir(valor):
        nonlocal respuesta
        if not cerrando:
            respuesta = valor
            aceptar_aviso()

    def revisar_foco():
        nonlocal revision
        revision = None
        # Espera el cambio de foco entre controles del propio aviso.
        # El foco puede estar en una lista nativa de Tcl sin widget Python.
        foco = ventana.tk.call("focus")
        if not foco or str(ventana.tk.call("winfo", "toplevel", foco)) != str(ventana):
            cerrar_aviso()

    def al_cambiar_foco(evento):
        nonlocal revision
        if revision is None and ventana.winfo_ismapped():
            revision = ventana.after_idle(revisar_foco)

    def al_ocultar(evento):
        if evento.widget == origen:
            cerrar_aviso()

    ventana.bind("<FocusOut>", al_cambiar_foco, add="+")
    al_volver = origen.bind("<FocusIn>", al_cambiar_foco, add="+")
    al_minimizar = origen.bind("<Unmap>", al_ocultar, add="+")
    fondo.bind("<Button-1>", lambda _: cerrar_aviso(devolver_foco=True))
    ventana.protocol("WM_DELETE_WINDOW", cerrar_aviso)
    ventana.resizable(False, False)
    icono = tk.Canvas(cuerpo, width=96, height=96, bg=FONDO, highlightthickness=0)
    icono.pack(pady=(4, 12))
    inicial = dibujar(.68, 0) if animar else dibujar(1, 1)
    icono.imagen = ImageTk.PhotoImage(inicial, master=icono)
    icono.create_image(48, 48, image=icono.imagen)
    ttk.Label(cuerpo, text=titulo, font=(FUENTE, 17, "bold"), justify="center", wraplength=360).pack(padx=24)
    if mensaje:
        ttk.Label(cuerpo, text=mensaje, justify="center", wraplength=320,
                  style="Muted.TLabel").pack(padx=12, pady=(7, 0))
    if acciones:
        barra = ttk.Frame(cuerpo)
        barra.pack(fill="x", pady=(20, 2))
        for columna, (texto, estilo, valor) in enumerate(acciones):
            barra.columnconfigure(columna, weight=1, uniform="acciones")
            boton = ttk.Button(barra, text=texto, style=estilo, command=lambda v=valor: elegir(v))
            boton.grid(row=0, column=columna, padx=4, sticky="ew")
            boton.bind("<Return>", lambda evento: evento.widget.invoke() or "break")
            if columna == 0:
                aceptar = boton
    else:
        aceptar = ttk.Button(cuerpo, text="Aceptar", style="Soft.TButton", command=aceptar_aviso)
        aceptar.pack(fill="x", padx=16, pady=(18, 2))
        ventana.bind("<Return>", aceptar_aviso)
    ventana.bind("<Escape>", aceptar_aviso)

    def ordenar_ventanas():
        # En Windows las ventanas sin marco pueden quedar detrás de su origen.
        fondo.lift(origen)
        ventana.lift(fondo)
        aceptar.focus_set()

    orden = ventana.after(0, ordenar_ventanas)
    inicio = None

    def avanzar():
        nonlocal inicio, pendiente
        ahora = monotonic()
        if inicio is None:
            inicio = ahora
        tiempo = ahora - inicio
        entrada = min(1, tiempo / .24)
        progreso = entrada * entrada * (3 - 2 * entrada)
        fondo.attributes("-alpha", opacidad * progreso)
        ventana.attributes("-alpha", progreso)
        escala = 1 - .32 * (1 - entrada) ** 3
        t = min(1, max(0, (tiempo - .16) / .34))
        icono.imagen.paste(dibujar(escala, t*t*(3 - 2*t)))
        pendiente = ventana.after(15, avanzar) if t < 1 else None

    def cancelar(evento):
        if evento.widget == ventana and pendiente is not None:
            ventana.after_cancel(pendiente)

    if animar:
        ventana.attributes("-alpha", 0.0)
        pendiente = ventana.after(0, avanzar)
        ventana.bind("<Destroy>", cancelar, add="+")
    if acciones:
        padre.wait_window(ventana)
        return respuesta


def icono_guardado(escala, progreso):
    # Dibujar a 4× suaviza los trazos finos y las puntas redondeadas.
    imagen = Image.new("RGBA", (384, 384))
    dibujo = ImageDraw.Draw(imagen)
    verde = "#12825B"
    radio = round(156 * escala)
    dibujo.ellipse((192-radio, 192-radio, 192+radio, 192+radio), outline=verde, width=9)
    if progreso > 0:
        avance = 3 * progreso
        puntos = [(120, 192)]
        if avance < 1:
            puntos.append((120 + round(48*avance), 192 + round(48*avance)))
        else:
            puntos.extend([(168, 240), (168 + round(48*(avance-1)), 240 - round(48*(avance-1)))])
        dibujo.line(puntos, fill=verde, width=11)
        for x, y in puntos:
            dibujo.ellipse((x-5, y-5, x+5, y+5), fill=verde)
    return imagen.resize((96, 96), Image.Resampling.LANCZOS)


def icono_pregunta(escala, progreso):
    imagen = Image.new("RGBA", (384, 384))
    dibujo = ImageDraw.Draw(imagen)
    radio = round(156 * escala)
    dibujo.ellipse((192-radio, 192-radio, 192+radio, 192+radio), outline=AZUL_REY, width=9)
    # Traza el arco y la curva inferior antes de revelar el punto.
    if progreso > 0:
        puntos = []
        for a, b, c, d in (
            ((139, 153), (139, 89), (245, 86), (245, 151)),
            ((245, 151), (245, 194), (192, 187), (192, 229)),
        ):
            for paso in range(33):
                t = paso / 32
                u = 1 - t
                puntos.append(tuple(round(u**3*w + 3*u*u*t*x + 3*u*t*t*y + t**3*z)
                                    for w, x, y, z in zip(a, b, c, d)))
        tramo = puntos[:1 + round((len(puntos)-1) * min(1, progreso / .82))]
        if len(tramo) > 1:
            dibujo.line(tramo, fill=AZUL_REY, width=12, joint="curve")
        for x, y in (tramo[0], tramo[-1]):
            dibujo.ellipse((x-6, y-6, x+6, y+6), fill=AZUL_REY)
    if progreso > .82:
        r = round(10 * (progreso - .82) / .18)
        dibujo.ellipse((192-r, 269-r, 192+r, 269+r), fill=AZUL_REY)
    return imagen.resize((96, 96), Image.Resampling.LANCZOS)


def icono_advertencia(escala, progreso):
    imagen = Image.new("RGBA", (384, 384))
    dibujo = ImageDraw.Draw(imagen)
    amarillo = "#E5A500"
    radio = round(156 * escala)
    dibujo.ellipse((192-radio, 192-radio, 192+radio, 192+radio), outline=amarillo, width=9)

    # Redondea los tres vértices con curvas cuadráticas a cuatro veces el tamaño final.
    puntos = []
    for inicio, esquina, fin in (
        ((179, 106), (192, 83), (205, 106)),
        ((281, 237), (294, 260), (268, 260)),
        ((116, 260), (90, 260), (103, 237)),
    ):
        for paso in range(13):
            t = paso / 12
            puntos.append(tuple(round(192 + escala * ((1-t)**2*a + 2*t*(1-t)*b + t*t*c - 192))
                                for a, b, c in zip(inicio, esquina, fin)))
    dibujo.line(puntos + [puntos[0]], fill=amarillo, width=9, joint="curve")
    if progreso > 0:
        base = 155 + round(45 * min(1, progreso / .75))
        dibujo.rounded_rectangle((186, 149, 198, base+6), radius=6, fill=amarillo)
    if progreso > .75:
        punto = round(8 * (progreso - .75) * 4)
        dibujo.ellipse((192-punto, 229-punto, 192+punto, 229+punto), fill=amarillo)
    return imagen.resize((96, 96), Image.Resampling.LANCZOS)


def _animaciones(padre):
    return getattr(padre._root(), "ajustes_interfaz", {}).get("animaciones", True)


def mostrar_guardado(padre, *, titulo="Cambios guardados", mensaje=None, animar=None):
    mostrar_aviso(padre, titulo, icono_guardado,
                  animar=_animaciones(padre) if animar is None else animar, mensaje=mensaje)


def advertir(titulo, mensaje, *, parent):
    mostrar_aviso(parent, titulo, icono_advertencia, animar=_animaciones(parent), mensaje=mensaje)


def confirmar_accion(titulo, mensaje, *, parent, eliminar=False):
    accion = ("Eliminar", "Danger.TButton", True) if eliminar else ("Confirmar", "Soft.TButton", True)
    return mostrar_aviso(parent, titulo, icono_pregunta, animar=_animaciones(parent), mensaje=mensaje,
                         acciones=(("Cancelar", "TButton", False), accion)) is True


def avisar_seleccion(control, elemento):
    advertir("Selección necesaria", f"Selecciona {elemento}.", parent=control)


_DEPENDENCIAS = {
    "fk_semestres_carrera": "semestres asociados",
    "fk_usuarios_carrera": "usuarios asociados",
    "fk_materias_semestre": "materias asociadas",
    "fk_secciones_semestre": "secciones asociadas",
    "fk_secciones_periodo": "secciones asociadas",
    "fk_hm_carrera": "horarios guardados",
    "fk_hm_periodo": "horarios guardados",
    "fk_var_periodo": "sustituciones docentes asociadas",
    "fk_var_horario": "sustituciones docentes asociadas",
    "fk_var_sale": "sustituciones asociadas",
    "fk_var_entra": "sustituciones asociadas",
}


def _mensaje_bd(error, al_eliminar):
    if error.errno in (1217, 1451):
        accion = f"borrar {al_eliminar}" if al_eliminar else "modificar este registro"
        motivo = next((texto for clave, texto in _DEPENDENCIAS.items() if clave in error.msg),
                      "información asociada")
        return f"No se puede {accion} porque tiene {motivo}."
    if error.errno in (1216, 1452):
        return "Uno de los registros seleccionados ya no existe. Actualiza la lista y vuelve a elegirlo."
    if error.errno == 1062:
        return "Ya existe un registro con esos datos. Revisa los valores antes de guardar."
    if error.errno in (1048, 1364):
        return "Completa los campos obligatorios antes de guardar."
    if error.errno == 1406:
        return "Uno de los campos supera la longitud permitida. Acorta el texto e inténtalo de nuevo."
    if error.errno in (1205, 1213):
        return "Otro proceso está usando estos datos. Espera unos segundos y vuelve a intentarlo."
    if error.errno in (2002, 2003, 2006, 2013, 2055):
        return "No hay conexión con la base de datos. Comprueba la conexión y vuelve a intentarlo."
    if error.errno == 1644:  # Mensajes de validación definidos por la aplicación con SIGNAL.
        return error.msg
    return "No se pudo completar la operación en la base de datos. Si el problema persiste, avisa al administrador."


def informar_error(padre, error, *, al_eliminar=None):
    detalle = _mensaje_bd(error, al_eliminar) if isinstance(error, Error) else str(error)
    advertir("No se pudo completar la operación", detalle, parent=padre)
