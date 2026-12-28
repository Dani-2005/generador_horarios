"""Punto de entrada del sistema de horarios UNEFA."""

import argparse
from getpass import getpass
import os
import tkinter as tk
from tkinter import ttk

from mysql.connector import Error
import bcrypt

from unefa.vistas.catalogos import CARRERAS, PERIODOS, pares, vista_catalogo
from unefa.vistas.secciones import vista_semestres
from unefa.vistas.preparacion import vista_preparacion
from unefa.datos_prueba import cargar_prueba
from unefa.conexion import Contexto, consultar, crear_usuario
from unefa.vistas.dashboard import vista_dashboard
from unefa.vistas.docentes import vista_docentes
from unefa.vistas.espacios import vista_espacios
from unefa.vistas.generar_horario import vista_generar_horario
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_OSCURO, AZUL_REY, BLANCO, BORDE, FUENTE, SECUNDARIO,
                      TEXTO, animar_entrada, escudo, icono, informar_error, opciones)
from unefa.vistas.login import vista_login
from unefa.vistas.materias import vista_materias
from unefa.pensum_sistemas import cargar_pensum_sistemas
from unefa.vistas.planificacion import vista_planificacion
from unefa.vistas.reportes import vista_reportes
from unefa.vistas.usuarios import vista_usuarios
from unefa.vistas.visor_horarios import vista_visor_horarios


def mostrar_aplicacion(root, usuario):
    for widget in root.winfo_children():
        widget.destroy()
    base = ttk.Frame(root)
    base.pack(fill="both", expand=True)
    lateral = tk.Frame(base, bg=AZUL_OSCURO, width=224)
    lateral.pack(side="left", fill="y")
    lateral.pack_propagate(False)
    principal = ttk.Frame(base)
    principal.pack(side="left", fill="both", expand=True)

    marca = tk.Frame(lateral, bg=AZUL_OSCURO, padx=16, pady=16)
    marca.pack(fill="x")
    marca.escudo = escudo(marca, (31, 47))
    tk.Label(marca, image=marca.escudo, bg=BLANCO, padx=5, pady=4).pack(side="left")
    identidad = tk.Frame(marca, bg=AZUL_OSCURO)
    identidad.pack(side="left", padx=(10, 0))
    tk.Label(identidad, text="UNEFA", bg=AZUL_OSCURO, fg=BLANCO, font=(FUENTE, 19, "bold")).pack(anchor="w")
    tk.Label(identidad, text="Extensión Punto Fijo", bg=AZUL_OSCURO, fg=AZUL_CLARO,
             font=(FUENTE, 9)).pack(anchor="w")
    tk.Frame(lateral, bg="#263A68", height=1).pack(fill="x", padx=16, pady=(0, 3))

    barra = ttk.Frame(principal, style="Card.TFrame", padding=(23, 11))
    barra.pack(fill="x")
    def alternar_menu():
        if lateral.winfo_manager():
            lateral.pack_forget()
        else:
            lateral.pack(side="left", fill="y", before=principal)

    ttk.Button(barra, text="☰  Menú", command=alternar_menu).pack(side="left", padx=(0, 14))
    tk.Frame(principal, bg=BORDE, height=1).pack(fill="x")
    ttk.Label(barra, text="Carrera", style="Card.TLabel").pack(side="left", padx=(0, 6))
    cb_carrera = ttk.Combobox(barra, state="readonly", width=23)
    cb_carrera.pack(side="left", padx=(0, 14))
    ttk.Label(barra, text="Período", style="Card.TLabel").pack(side="left", padx=(0, 6))
    cb_periodo = ttk.Combobox(barra, state="readonly", width=17)
    cb_periodo.pack(side="left")
    cuenta = tk.Frame(barra, bg=BLANCO)
    cuenta.pack(side="right", padx=(8, 0))
    tk.Label(cuenta, text=usuario.nombre[:18], bg=BLANCO, fg=TEXTO,
             font=(FUENTE, 10, "bold")).pack(anchor="e")
    tk.Label(cuenta, text=usuario.rol, bg=BLANCO, fg=SECUNDARIO, font=(FUENTE, 9)).pack(anchor="e")
    tk.Label(barra, text=usuario.nombre[:1].upper(), width=3, pady=5, bg=AZUL_CLARO,
             fg=AZUL_REY, font=(FUENTE, 11, "bold")).pack(side="right")
    area = ttk.Frame(principal)
    area.pack(fill="both", expand=True)

    vistas = {
        "Resumen": lambda p, c: vista_dashboard(p, c, lambda n: abrir(n, actualizar=True)),
        "Docentes": vista_docentes, "Espacios": vista_espacios,
        "Pensum": lambda p, c: vista_materias(p, c, lambda: abrir("Pensum", actualizar=True)),
        "Planificación": vista_planificacion,
        "Semestres": vista_semestres,
        "Períodos": lambda p, c: vista_catalogo(p, c, PERIODOS),
    }
    if not usuario.administrador:
        vistas["Preparación"] = lambda p, c: vista_preparacion(p, c, lambda n: abrir(n, actualizar=True), probar)
        vistas["Disponibilidad"] = lambda p, c: vista_planificacion(p, c, inicial="Disponibilidad docente")
        vistas["Generar"] = vista_generar_horario
    vistas.update({"Horarios": vista_visor_horarios, "Reportes": vista_reportes})
    if usuario.administrador:
        vistas.update({
            "Carreras": lambda p, c: vista_catalogo(p, c, CARRERAS),
            "Usuarios": vista_usuarios,
        })
    botones = {}
    activa = "Resumen"
    carreras = {}
    periodos = {}

    def probar(contexto):
        periodo = cargar_prueba(contexto)
        recargar_selectores(periodo)
        abrir("Preparación")

    def recargar_selectores(periodo=None):
        seleccion_carrera = carreras.get(cb_carrera.get(), usuario.carrera)
        seleccion_periodo = periodo or periodos.get(cb_periodo.get())
        lista_carreras = pares(
            "SELECT id_carrera, nombre_carrera FROM carreras ORDER BY nombre_carrera" if usuario.administrador
            else "SELECT id_carrera, nombre_carrera FROM carreras WHERE id_carrera = %s",
            () if usuario.administrador else (usuario.carrera,),
        )
        lista_periodos = pares(
            "SELECT id_periodo, nombre_periodo FROM periodos_academicos ORDER BY fecha_inicio DESC",
        )
        carreras.clear()
        carreras.update(opciones(cb_carrera, lista_carreras, seleccion_carrera))
        periodos.clear()
        periodos.update(opciones(cb_periodo, lista_periodos, seleccion_periodo))
        if not usuario.administrador:
            cb_carrera.state(["disabled"])

    def abrir(nombre, actualizar=False):
        nonlocal activa
        cambio = activa != nombre
        activa = nombre
        for widget in area.winfo_children():
            widget.destroy()
        contenido = ttk.Frame(area, padding=(22, 18))
        contenido.place(relwidth=1, relheight=1)
        for etiqueta, boton in botones.items():
            elegido = nombre == etiqueta
            boton.configure(bg=AZUL_REY if elegido else AZUL_OSCURO, fg=BLANCO if elegido else AZUL_CLARO)
        try:
            if actualizar:
                recargar_selectores()
            contexto = Contexto(usuario, carreras.get(cb_carrera.get()), periodos.get(cb_periodo.get()))
            vistas[nombre](contenido, contexto)
            if cambio:
                animar_entrada(contenido)
        except (Error, ValueError) as error:
            informar_error(contenido, error)

    grupos = (
        ("PLANIFICACIÓN", {"Resumen": "\ue80f", "Preparación": "\ue8a5", "Planificación": "\ue902", "Generar": "\ue945",
                          "Horarios": "\ue787", "Reportes": "\ue8a5"}),
        ("DATOS ACADÉMICOS", {"Docentes": "\ue77b", "Pensum": "\ue8f1", "Semestres": "\ue8f1", "Espacios": "\ue707"}),
        ("ADMINISTRACIÓN", {"Carreras": "\ue7be", "Períodos": "\ue787", "Usuarios": "\ue77b"}),
    )
    pie = tk.Frame(lateral, bg=AZUL_OSCURO, pady=9)
    pie.pack(side="bottom", fill="x", padx=12)
    tk.Frame(pie, bg="#263A68", height=1).pack(fill="x", pady=(0, 5))
    tk.Button(pie, text="Cerrar sesión", command=lambda: vista_login(root, mostrar_aplicacion),
              bg=AZUL_OSCURO, fg=AZUL_CLARO, activebackground="#1C3163", activeforeground=BLANCO,
              font=(FUENTE, 10), relief="flat", anchor="w", padx=12, pady=5, bd=0,
              cursor="hand2", highlightthickness=1, highlightbackground=AZUL_OSCURO,
              highlightcolor=AZUL_CLARO).pack(fill="x")
    lista = tk.Canvas(lateral, bg=AZUL_OSCURO, highlightthickness=0, width=210)
    scroll = ttk.Scrollbar(lateral, orient="vertical", command=lista.yview)
    lista.pack(side="left", fill="both", expand=True)
    menu = tk.Frame(lista, bg=AZUL_OSCURO)
    ventana_menu = lista.create_window(0, 0, anchor="nw", window=menu)

    def ajustar_menu(_):
        lista.itemconfigure(ventana_menu, width=lista.winfo_width())
        lista.configure(scrollregion=lista.bbox("all"))
        if menu.winfo_reqheight() > lista.winfo_height():
            scroll.pack(side="right", fill="y")
        else:
            scroll.pack_forget()
            lista.yview_moveto(0)

    lista.configure(yscrollcommand=scroll.set)
    lista.bind("<Configure>", ajustar_menu)
    menu.bind("<Configure>", ajustar_menu)
    for seccion, entradas in grupos:
        disponibles = [(nombre, glifo) for nombre, glifo in entradas.items() if nombre in vistas]
        if not disponibles:
            continue
        tk.Label(menu, text=seccion, bg=AZUL_OSCURO, fg="#AFBFE1",
                 font=(FUENTE, 8, "bold")).pack(anchor="w", padx=20, pady=(7, 3))
        for nombre, glifo in disponibles:
            boton = tk.Button(menu, text=nombre, command=lambda n=nombre: abrir(n, actualizar=True),
                              bg=AZUL_OSCURO, fg=AZUL_CLARO, activebackground="#1C3163", activeforeground=BLANCO,
                              font=(FUENTE, 10), relief="flat", anchor="w", padx=10, pady=4, bd=0,
                              cursor="hand2", highlightthickness=1, highlightbackground=AZUL_OSCURO,
                              highlightcolor=AZUL_CLARO, compound="left")
            boton.icono = icono(boton, glifo, AZUL_CLARO)
            if boton.icono:
                boton.config(image=boton.icono, text=f"  {nombre}")
            boton.pack(fill="x", padx=10, pady=1)
            boton.bind("<Enter>", lambda e, n=nombre: e.widget.configure(
                bg=AZUL_REY if n == activa else "#1C3163"))
            boton.bind("<Leave>", lambda e, n=nombre: e.widget.configure(
                bg=AZUL_REY if n == activa else AZUL_OSCURO))
            botones[nombre] = boton
    def desplazar_menu(evento):
        if menu.winfo_reqheight() > lista.winfo_height():
            lista.yview_scroll(-1 if evento.delta > 0 else 1, "units")

    for control in (lista, menu, *menu.winfo_children()):
        control.bind("<MouseWheel>", desplazar_menu)
    cb_carrera.bind("<<ComboboxSelected>>", lambda _: abrir(activa))
    cb_periodo.bind("<<ComboboxSelected>>", lambda _: abrir(activa))
    abrir(activa, actualizar=True)


def crear_primer_usuario():
    if consultar("SELECT 1 FROM usuarios LIMIT 1"):
        raise ValueError("Ya hay cuentas registradas. Gestiona los usuarios desde la aplicación.")
    usuario = input("Usuario del superadministrador: ").strip()
    email = input("Correo: ").strip()
    clave = getpass("Clave: ")
    if clave != getpass("Repite la clave: "):
        raise ValueError("Las claves no coinciden.")
    crear_usuario(usuario, email, clave, "Superadministrador")
    print("Cuenta creada.")


def restablecer_clave():
    cuentas = consultar("SELECT id_usuario, username, rol FROM usuarios WHERE activo = 1 ORDER BY username")
    if not cuentas:
        raise ValueError("No hay cuentas activas en esta base.")
    for cuenta in cuentas:
        print(f"{cuenta['username']} ({cuenta['rol']})")
    nombre = input("Escribe tu usuario de la app: ").strip()
    cuenta = next((fila for fila in cuentas if fila["username"] == nombre), None)
    if cuenta is None:
        raise ValueError("El usuario debe coincidir con uno de la lista.")
    clave = getpass("Nueva contraseña de la app (mínimo 12 caracteres): ")
    if len(clave) < 12 or len(clave.encode()) > 72:
        raise ValueError("La contraseña requiere al menos 12 caracteres y admite hasta 72 bytes.")
    if clave != getpass("Repite la nueva contraseña: "):
        raise ValueError("Las contraseñas no coinciden.")
    from unefa.conexion import transaccion
    with transaccion() as cursor:
        cursor.execute("UPDATE usuarios SET password_hash = %s WHERE id_usuario = %s AND username = %s AND activo = 1",
                       (bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode(), cuenta["id_usuario"], nombre))
        if cursor.rowcount != 1:
            raise ValueError("La cuenta ya no está disponible.")
    print(f"Contraseña restablecida para {nombre}.")


def main():
    analizador = argparse.ArgumentParser(description="Sistema de planificación académica UNEFA")
    modos = analizador.add_mutually_exclusive_group()
    modos.add_argument("--crear-superadmin", action="store_true", help="Registra la primera cuenta")
    modos.add_argument("--restablecer-clave", action="store_true", help="Cambia la contraseña de una cuenta desde MySQL")
    modos.add_argument("--cargar-pensum-sistemas", action="store_true", help="Carga el plan diurno 2010 de Sistemas")
    analizador.add_argument("--pedir-clave-db", action="store_true", help="Solicita la contraseña de MySQL en la terminal")
    args = analizador.parse_args()
    if args.pedir_clave_db:
        os.environ["UNEFA_DB_PASSWORD"] = getpass("Contraseña de MySQL: ")
    if args.crear_superadmin or args.restablecer_clave:
        try:
            if args.restablecer_clave:
                restablecer_clave()
            else:
                crear_primer_usuario()
        except (Error, ValueError) as error:
            analizador.exit(1, f"{error}\n")
        return
    if args.cargar_pensum_sistemas:
        try:
            print(cargar_pensum_sistemas().resumen())
        except (Error, OSError, ValueError) as error:
            analizador.exit(1, f"{error}\n")
        return
    root = tk.Tk()
    root.title("UNEFA | Planificación académica")
    root.geometry("1220x760")
    root.minsize(1010, 660)
    vista_login(root, mostrar_aplicacion)
    root.mainloop()


if __name__ == "__main__":
    main()
