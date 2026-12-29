"""Configuración compartida del sistema y preferencias locales por usuario."""
import json
from pathlib import Path
from tkinter import BooleanVar, ttk

from mysql.connector import Error

from unefa import sustituciones
from unefa.vistas.interfaz import BLANCO, informar_error, interruptor, titulo
from unefa.vistas.visor_horarios import VISTAS


def ruta(usuario):
    return Path(__file__).resolve().parents[2] / ".preferencias" / f"{usuario.id}.json"


def preferencias(usuario):
    valores = {"animaciones": True, "presencial": True}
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
    ttk.Label(tarjeta, text="Interfaz y reportes en este equipo", style="CardTitle.TLabel").pack(anchor="w")
    animar = BooleanVar(value=ajustes["animaciones"])
    ttk.Checkbutton(tarjeta, text="Animar el menú, los interruptores y las transiciones entre pantallas", variable=animar,
                    style="Login.TCheckbutton").pack(anchor="w", pady=14)
    ttk.Label(tarjeta, text="Vista inicial de los reportes", style="Card.TLabel").pack(anchor="w")
    modo = ttk.Combobox(tarjeta, values=VISTAS, state="readonly", width=33)
    modo.current(int(ajustes["presencial"]))
    modo.pack(anchor="w", pady=(6, 18))
    estado = ttk.Label(tarjeta, style="Card.TLabel")

    def guardar():
        nuevos = {"animaciones": animar.get(), "presencial": modo.current() == 1}
        archivo = ruta(contexto.usuario)
        try:
            archivo.parent.mkdir(exist_ok=True)
            archivo.write_text(json.dumps(nuevos), encoding="utf-8")
        except OSError as error:
            informar_error(padre, error)
            return
        ajustes.update(nuevos)
        estado.configure(text="Preferencias guardadas.")

    ttk.Button(tarjeta, text="Guardar preferencias", command=guardar,
               style="Primary.TButton").pack(side="left")
    estado.pack(side="left", padx=12)
