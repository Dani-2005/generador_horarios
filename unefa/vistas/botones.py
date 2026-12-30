"""Estilos y transiciones de los botones de la aplicación."""
from time import monotonic
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageColor, ImageDraw, ImageTk

from unefa.vistas.interfaz import AZUL_REY, BLANCO, FONDO, FUENTE, SECUNDARIO, TEXTO


PASOS = 12
# Fondo y borde en reposo, al pasar el ratón y al pulsar, seguidos del texto.
PALETAS = {
    "TButton": ((BLANCO, "#C8D4EA"), ("#E6EFFF", "#7094E4"), ("#D3E2FF", AZUL_REY), TEXTO),
    "Primary.TButton": ((AZUL_REY, "#1C43B8"), ("#3567E5", "#2655CD"), ("#17399E", "#14338E"), BLANCO),
    "Soft.TButton": (("#C5D6FF", "#C5D6FF"), ("#B1C9FF", "#B1C9FF"), ("#9DBAFF", "#9DBAFF"), "#1439B8"),
    "Danger.TButton": (("#FFF7F7", "#EECACA"), ("#FFE2E5", "#DC8692"), ("#FACDD2", "#BF5264"), "#A12740"),
    "Link.TButton": ((BLANCO, BLANCO), ("#EAF1FF", "#EAF1FF"), ("#DBE7FF", "#DBE7FF"), AZUL_REY),
}


def mezclar(origen, destino, t):
    canales = zip(ImageColor.getrgb(origen), ImageColor.getrgb(destino))
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * t) for a, b in canales)


def crear_estilos(root):
    estilo = ttk.Style(root)
    radio = max(6, round(root.winfo_fpixels("5p")))
    margen = radio + 2
    # Tk repite el centro de la imagen para cubrir el botón. Un centro amplio
    # reduce el número de operaciones de dibujo durante cada transición.
    ancho, alto = 2 * margen + 144, 2 * margen + 44
    imagenes = {}

    def mascara(inset):
        imagen = Image.new("L", (ancho * 4, alto * 4))
        ImageDraw.Draw(imagen).rounded_rectangle(
            (inset, inset, ancho*4-1-inset, alto*4-1-inset), radius=radio*4-inset, fill=255)
        return imagen.resize((ancho, alto), Image.Resampling.LANCZOS)

    contorno, interior = mascara(0), mascara(4)

    def fondo(color, borde):
        clave = color, borde
        if clave not in imagenes:
            imagen = Image.new("RGBA", (ancho, alto), borde)
            imagen.paste(color, (0, 0, ancho, alto), interior)
            imagen.putalpha(contorno)
            imagenes[clave] = ImageTk.PhotoImage(imagen, master=root)
        return imagenes[clave]

    inactivo = fondo("#EDF1F8", "#DCE3EF")
    fotogramas = {}
    for nombre, (normal, encima, pulsado, tinta) in PALETAS.items():
        principal = nombre == "Primary.TButton"
        suave = nombre == "Soft.TButton"
        enlace = nombre == "Link.TButton"
        estilo.configure(nombre, padding=(5, 5) if enlace else (14, 8),
                         background=BLANCO if enlace else FONDO, foreground=tinta,
                         font=(FUENTE, 11 if suave else 10, "bold" if principal or suave else "normal"),
                         anchor="w" if enlace else "center", relief="flat", width=0)
        estilo.map(nombre, foreground=[("disabled", SECUNDARIO), ("!disabled", tinta)],
                   background=[], lightcolor=[], darkcolor=[], bordercolor=[])
        fotogramas[nombre] = []
        for i in range(PASOS + 1):
            variante = f"Paso{i}.{nombre}" if i else nombre
            fotogramas[nombre].append(variante)
            color, borde = (mezclar(a, b, i/PASOS) for a, b in zip(normal, encima))
            elemento = "Forma." + variante
            foco = "#FFCA52" if principal else AZUL_REY
            if suave:
                foco = color
            estilo.element_create(elemento, "image", fondo(color, borde),
                                  ("disabled", inactivo), ("pressed", fondo(*pulsado)),
                                  ("focus", fondo(color, foco)), border=margen, padding=3,
                                  width=2*margen, height=2*margen, sticky="nswe")
            estilo.layout(variante, [(elemento, {"sticky": "nswe", "children": [
                ("Button.padding", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})
                ]})
            ]})])
    root.imagenes_botones = imagenes
    return fotogramas


def configurar_botones(root):
    if hasattr(root, "imagenes_botones"):
        return
    estilos = crear_estilos(root)
    pendientes = {}

    def cancelar(evento):
        tarea = pendientes.pop(evento.widget, None)
        if tarea is not None:
            root.after_cancel(tarea)

    def transicion(evento):
        boton = evento.widget
        entrar = evento.type == tk.EventType.Enter
        cancelar(evento)
        if isinstance(boton, ttk.Button):
            if not hasattr(boton, "_estilo_base"):
                boton._estilo_base = boton.cget("style") or "TButton"
            pasos = estilos.get(boton._estilo_base)
            if not pasos:
                return
            activo = not boton.instate(("disabled",))
            boton.configure(cursor="hand2" if entrar and activo else "")
            def pintar(t):
                boton.configure(style=pasos[round(PASOS*t)])
        elif isinstance(boton, tk.Button):
            activo = boton.cget("state") != "disabled"
            if not hasattr(boton, "_fondo_base"):
                boton._fondo_base = str(boton.cget("background"))
            def pintar(t):
                boton.configure(bg=mezclar(boton._fondo_base, str(boton.cget("activebackground")), t))
        else:
            return

        origen = getattr(boton, "_progreso_hover", 0.0)
        destino = float(entrar and activo)
        duracion = (0.16 if entrar else 0.20) * abs(destino - origen)
        if not activo or not duracion or not root.ajustes_interfaz.get("animaciones", True):
            boton._progreso_hover = destino
            pintar(destino)
            return
        inicio = monotonic()

        def avanzar():
            pendientes.pop(boton, None)
            t = min(1.0, (monotonic() - inicio) / duracion)
            boton._progreso_hover = origen + (destino - origen) * t*t*(3-2*t)
            pintar(boton._progreso_hover)
            if t < 1:
                pendientes[boton] = root.after(15, avanzar)

        pendientes[boton] = root.after(15, avanzar)

    for clase in ("TButton", "Button"):
        root.bind_class(clase, "<Enter>", transicion, add="+")
        root.bind_class(clase, "<Leave>", transicion, add="+")
        root.bind_class(clase, "<Destroy>", cancelar, add="+")
