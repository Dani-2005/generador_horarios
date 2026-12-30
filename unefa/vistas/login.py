"""Pantalla de acceso al sistema de horarios UNEFA."""

import tkinter as tk
from tkinter import ttk

from mysql.connector import Error

from unefa import credenciales
from unefa.conexion import autenticar
from unefa.vistas.interfaz import advertir, mostrar_guardado
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_OSCURO, AZUL_REY, BLANCO, BORDE, DORADO, FUENTE,
                      LEMA, SECUNDARIO, TEXTO, animar_entrada, configurar_tema, escudo, fondo_institucional,
                      informar_error, interruptor)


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
    ttk.Label(tarjeta, text="Usuario", style="Card.TLabel").pack(anchor="w")
    nombre_cuenta = tk.StringVar()
    cuenta = ttk.Entry(tarjeta, textvariable=nombre_cuenta)
    cuenta.pack(fill="x", pady=(5, 12))
    ttk.Label(tarjeta, text="Contraseña", style="Card.TLabel").pack(anchor="w")
    entrada = ttk.Frame(tarjeta, style="Card.TFrame")
    entrada.pack(fill="x")
    clave = ttk.Entry(entrada, show="•")
    clave.pack(fill="x", pady=(5, 4))
    mostrar = tk.BooleanVar(value=False)
    ttk.Checkbutton(entrada, text="Mostrar contraseña", variable=mostrar, style="Login.TCheckbutton",
                    command=lambda: clave.configure(show="" if mostrar.get() else "•")).pack(anchor="w")
    guardada = ttk.Frame(tarjeta, style="Card.TFrame")
    ttk.Label(guardada, text="Guardada en Windows", style="Card.TLabel").pack(side="left")
    mensaje = ttk.Label(tarjeta, text="", style="Card.TLabel", foreground="#9C2342", wraplength=348)
    disponible = True
    try:
        almacenada = credenciales.leer()
    except (OSError, UnicodeError):
        almacenada = None
        disponible = False
        mensaje.configure(text="No se pudo acceder a las credenciales de Windows. Puedes entrar manualmente.")
    usuario_guardado = almacenada[0] if almacenada else None
    clave_guardada = almacenada[1] if almacenada else None
    recordar = tk.BooleanVar(master=tarjeta, value=bool(usuario_guardado))
    control_recordar = interruptor(tarjeta, recordar, textos="Recordar mis credenciales en esta PC", fondo=BLANCO)
    control_recordar.pack(anchor="w", pady=(4, 0))
    if not disponible:
        control_recordar.configure(state="disabled", cursor="arrow")
    ttk.Label(tarjeta, text="Actívalo solo si tu sesión de Windows es personal.", style="Card.TLabel",
              foreground=SECUNDARIO, wraplength=348).pack(anchor="w", pady=(2, 0))

    def escribir_clave():
        nonlocal clave_guardada
        clave_guardada = None
        guardada.pack_forget()
        entrada.pack(fill="x", before=control_recordar)
        mostrar.set(False)
        clave.configure(show="•")
        clave.delete(0, "end")

    def cambiar_clave():
        escribir_clave()
        clave.focus_set()

    def cambiar_usuario(*_):
        if usuario_guardado and nombre_cuenta.get() != usuario_guardado:
            if clave_guardada is not None:
                escribir_clave()
            recordar.set(False)

    def olvidar():
        nonlocal usuario_guardado
        try:
            credenciales.olvidar()
        except OSError:
            advertir("Credenciales", "Windows no pudo eliminar la cuenta guardada. Inténtalo de nuevo.", parent=root)
            return
        usuario_guardado = None
        escribir_clave()
        nombre_cuenta.set("")
        recordar.set(False)
        eliminar.pack_forget()
        cuenta.focus_set()
        mostrar_guardado(root, titulo="Credenciales eliminadas")

    def ingresar(_=None):
        nonlocal clave_guardada
        nombre_usuario = cuenta.get().strip()
        contrasena = clave_guardada if clave_guardada is not None else clave.get()
        if not nombre_usuario or not contrasena:
            advertir("Datos incompletos", "Completa tu usuario y contraseña.",
                     parent=cuenta if not nombre_usuario else clave)
            return
        try:
            usuario = autenticar(nombre_usuario, contrasena)
        except (Error, ValueError) as error:
            informar_error(root, error)
            return
        if usuario:
            resultado = None
            try:
                if recordar.get() and clave_guardada is None:
                    credenciales.guardar(usuario.nombre, contrasena)
                    resultado = "Credenciales guardadas"
                elif not recordar.get() and usuario_guardado == usuario.nombre:
                    credenciales.olvidar()
                    resultado = "Credenciales eliminadas"
            except OSError:
                resultado = "error"
            clave_guardada = None
            abrir(root, usuario)
            if resultado == "error":
                advertir("Credenciales", "Windows no pudo actualizar las credenciales guardadas.", parent=root)
            elif resultado:
                mostrar_guardado(root, titulo=resultado)
        else:
            cambiar_clave()
            advertir("No se pudo iniciar sesión", "Usuario o contraseña incorrectos, o cuenta inactiva.", parent=clave)

    ttk.Button(guardada, text="Escribir otra", style="Link.TButton", command=cambiar_clave).pack(side="right")
    entrar = ttk.Button(tarjeta, text="Entrar", style="Primary.TButton", command=ingresar)
    entrar.pack(fill="x", pady=(14, 8))
    eliminar = ttk.Button(tarjeta, text="Olvidar cuenta", style="Link.TButton", command=olvidar)
    mensaje.pack(anchor="w", pady=(2, 0))
    cuenta.bind("<Return>", lambda _: ingresar() if clave_guardada is not None else clave.focus_set())
    clave.bind("<Return>", ingresar)
    entrar.bind("<Return>", ingresar)
    if usuario_guardado:
        nombre_cuenta.set(usuario_guardado)
        entrada.pack_forget()
        guardada.pack(fill="x", before=control_recordar, pady=(5, 8))
        eliminar.pack(anchor="e", before=mensaje)
        entrar.focus_set()
    else:
        cuenta.focus_set()
    nombre_cuenta.trace_add("write", cambiar_usuario)


if __name__ == "__main__":
    from unefa.app import main
    main()
