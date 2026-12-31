"""Configuración compartida del sistema y preferencias locales por usuario."""
import json
from pathlib import Path
from tkinter import BooleanVar, ttk

from mysql.connector import Error

from unefa import sustituciones
from unefa.vistas.interfaz import mostrar_guardado
from unefa.vistas.interfaz import BLANCO, informar_error, interruptor, titulo


def ruta(usuario):
    return Path(__file__).resolve().parents[2] / ".preferencias" / f"{usuario.id}.json"


def preferencias(usuario):
    valores = {"animaciones": True, "otro_horario": False}
    try:
        guardado = json.loads(ruta(usuario).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return valores
    if isinstance(guardado, dict):
        for clave in valores:
            if isinstance(guardado.get(clave), bool):
                valores[clave] = guardado[clave]
    return valores


def configuracion_global(padre, usuario, ajustes=None):
    tarjeta = ttk.Frame(padre, style="Card.TFrame", padding=(20, 14))
    tarjeta.pack(fill="x", pady=(0, 12))
    fila = ttk.Frame(tarjeta, style="Card.TFrame")
    fila.pack(fill="x")
    ttk.Label(fila, text="Sustituciones docentes", style="CardTitle.TLabel").pack(side="left")
    activo = BooleanVar(master=padre, value=sustituciones.habilitadas())

    def cambiar():
        try:
            sustituciones.configurar(usuario, activo.get())
            mostrar_guardado(padre)
        except (Error, ValueError) as error:
            activo.set(not activo.get())
            informar_error(padre, error)

    interruptor(fila, activo, textos=("Desactivadas", "Activadas"), fondo=BLANCO,
                comando=cambiar, ajustes=ajustes).pack(side="right")
    ttk.Label(tarjeta, style="Card.TLabel", wraplength=645,
              text="Se guarda al instante para todas las carreras. Al desactivar, se pausa la gestión de "
                   "solicitudes. Los cambios aprobados siguen vigentes.").pack(anchor="w", pady=(6, 0))


def vista_configuracion(padre, contexto, ajustes):
    if not contexto.usuario.administrador:
        raise ValueError("Solo el superadministrador puede abrir la configuración.")
    titulo(padre, "Configuración")
    configuracion_global(padre, contexto.usuario, ajustes)
    tarjeta = ttk.Frame(padre, style="Card.TFrame", padding=(20, 14))
    tarjeta.pack(fill="x")
    ttk.Label(tarjeta, text="Interfaz en este equipo", style="CardTitle.TLabel").pack(anchor="w")
    animar = BooleanVar(value=ajustes["animaciones"])
    ttk.Checkbutton(tarjeta, text="Animar botones, menú, listas, interruptores y cambios de pantalla", variable=animar,
                    style="Login.TCheckbutton").pack(anchor="w", pady=8)
    otro = BooleanVar(master=padre, value=ajustes.get("otro_horario", False))
    interruptor(tarjeta, otro, textos="Mostrar «Generar otro horario»", fondo=BLANCO,
                ajustes=ajustes).pack(anchor="w", pady=(0, 8))

    def guardar():
        nuevos = {"animaciones": animar.get(), "otro_horario": otro.get()}
        archivo = ruta(contexto.usuario)
        try:
            archivo.parent.mkdir(exist_ok=True)
            archivo.write_text(json.dumps(nuevos), encoding="utf-8")
        except OSError as error:
            informar_error(padre, error)
            return
        ajustes.update(nuevos)
        mostrar_guardado(padre)

    ttk.Button(tarjeta, text="Guardar preferencias", command=guardar,
               style="Primary.TButton").pack(side="left")
