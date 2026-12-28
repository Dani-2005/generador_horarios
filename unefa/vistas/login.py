"""Pantalla de acceso al sistema de horarios UNEFA."""

import tkinter as tk
from tkinter import ttk

from mysql.connector import Error

from unefa.conexion import autenticar
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_OSCURO, AZUL_REY, BLANCO, BORDE, DORADO, FUENTE,
                      LEMA, SECUNDARIO, TEXTO, animar_entrada, configurar_tema, escudo, fondo_institucional, informar_error)
from unefa.vistas.password_recovery import abrir_recuperacion


def vista_login(root, abrir):
    for widget in root.winfo_children():
        widget.destroy()
    configurar_tema(root)

    portada = fondo_institucional(root, 640)
    portada.pack(side="right", fill="both", expand=True)
    marca = tk.Frame(portada, bg=AZUL_OSCURO)
    marca.place(relx=.085, rely=.09)
    marca.escudo = escudo(marca, (59, 81))
    tk.Label(marca, image=marca.escudo, bg=BLANCO, padx=8, pady=6).pack(side="left")
    nombre = tk.Frame(marca, bg=AZUL_OSCURO)
    nombre.pack(side="left", padx=14)
    tk.Label(nombre, text="UNEFA", bg=AZUL_OSCURO, fg=BLANCO,
             font=(FUENTE, 23, "bold")).pack(anchor="w")
    tk.Label(nombre, text="Núcleo Falcón · Extensión Punto Fijo", bg=AZUL_OSCURO, fg=AZUL_CLARO,
             font=(FUENTE, 10)).pack(anchor="w", pady=(2, 0))

    bloque = tk.Frame(portada, bg=AZUL_OSCURO)
    bloque.place(relx=.085, rely=.34)
    animar_entrada(bloque, 18)
    tk.Frame(bloque, background=DORADO, width=42, height=4).pack(anchor="w", pady=(0, 18))
    tk.Label(bloque, text="Planificación\nacadémica", bg=AZUL_OSCURO, fg=BLANCO,
             font=(FUENTE, 36, "bold"), justify="left").pack(anchor="w")
    tk.Label(bloque, text="Gestión de horarios, aulas y disponibilidad docente", bg=AZUL_OSCURO, fg=AZUL_CLARO,
             font=(FUENTE, 12)).pack(anchor="w", pady=(13, 0))
    tk.Label(bloque, text=LEMA, bg=AZUL_OSCURO, fg=DORADO,
             font=(FUENTE, 12, "italic"), anchor="w").pack(anchor="w", pady=(20, 0))

    panel = ttk.Frame(root, width=448, style="Card.TFrame")
    panel.pack(side="left", fill="y")
    panel.pack_propagate(False)
    borde = tk.Frame(panel, bg=BLANCO)
    borde.place(relx=.5, rely=.5, anchor="center", relwidth=.82)
    animar_entrada(borde)
    tarjeta = ttk.Frame(borde, style="Card.TFrame", padding=(4, 18))
    tarjeta.pack(fill="both", expand=True)
    tk.Label(tarjeta, text="Iniciar sesión", bg=BLANCO, fg=TEXTO, font=(FUENTE, 26, "bold")).pack(anchor="w")
    tk.Label(tarjeta, text="Usa tu cuenta de planificación", bg=BLANCO, fg=SECUNDARIO,
             font=(FUENTE, 10)).pack(anchor="w", pady=(4, 20))
    ttk.Label(tarjeta, text="Usuario", style="Card.TLabel").pack(anchor="w")
    cuenta = ttk.Entry(tarjeta)
    cuenta.pack(fill="x", pady=(5, 12))
    ttk.Label(tarjeta, text="Contraseña", style="Card.TLabel").pack(anchor="w")
    clave = ttk.Entry(tarjeta, show="•")
    clave.pack(fill="x", pady=(5, 4))
    mostrar = tk.BooleanVar(value=False)
    ttk.Checkbutton(tarjeta, text="Mostrar contraseña", variable=mostrar, style="Login.TCheckbutton",
                    command=lambda: clave.configure(show="" if mostrar.get() else "•")).pack(anchor="w")
    mensaje = ttk.Label(tarjeta, text="", style="Card.TLabel", foreground="#9C2342", wraplength=285)

    def ingresar(_=None):
        nombre_usuario, contrasena = cuenta.get().strip(), clave.get()
        if not nombre_usuario or not contrasena:
            mensaje.config(text="Completa tu usuario y contraseña.")
            (cuenta if not nombre_usuario else clave).focus_set()
            return
        try:
            usuario = autenticar(nombre_usuario, contrasena)
        except (Error, ValueError) as error:
            informar_error(root, error)
            return
        if usuario:
            abrir(root, usuario)
        else:
            clave.delete(0, "end")
            clave.focus_set()
            mensaje.config(text="Usuario o contraseña incorrectos, o cuenta inactiva.")

    ttk.Button(tarjeta, text="Entrar", style="Primary.TButton", command=ingresar).pack(fill="x", pady=(14, 8))
    ttk.Button(tarjeta, text="Ayuda de acceso", style="Link.TButton",
               command=lambda: abrir_recuperacion(root)).pack(anchor="w")
    mensaje.pack(anchor="w", pady=(2, 0))
    cuenta.bind("<Return>", lambda _: clave.focus_set())
    clave.bind("<Return>", ingresar)
    cuenta.focus_set()


if __name__ == "__main__":
    from unefa.app import main
    main()
