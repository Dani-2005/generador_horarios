"""Punto de entrada del sistema de horarios UNEFA."""

import argparse
from getpass import getpass
import os
import tkinter as tk
from tkinter import ttk

from mysql.connector import Error
import bcrypt

from unefa.vistas.catalogos import CARRERAS, PERIODOS, pares, vista_catalogo
from unefa.vistas.secciones import vista_semestres, vista_secciones, vista_asignaciones
from unefa.vistas.configuracion import preferencias, vista_configuracion
from unefa.vistas.disponibilidad import vista_disponibilidad
from unefa.vistas.menu import crear_menu
from unefa.vistas.preparacion import vista_preparacion
from unefa.datos_prueba import cargar_prueba
from unefa.conexion import Contexto, cerrar_lectura, consultar, crear_usuario
from unefa.vistas.dashboard import vista_dashboard
from unefa.vistas.docentes import vista_docentes
from unefa.vistas.espacios import vista_espacios
from unefa.vistas.asignacion_aulas import vista_asignacion_aulas
from unefa.vistas.generar_horario import vista_generar_horario
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_OSCURO, AZUL_REY, BLANCO, BORDE, FUENTE, SECUNDARIO,
                      TEXTO, animar_entrada, escudo, informar_error, opciones)
from unefa.vistas.login import vista_login
from unefa.vistas.materias import vista_materias
from unefa.pensum_sistemas import cargar_pensum_sistemas
from unefa.vistas.planificacion import verificar_migracion
from unefa.vistas.sustituciones import vista_sustituciones
from unefa.vistas.reportes import vista_reportes
from unefa.vistas.usuarios import vista_usuarios
from unefa.vistas.visor_horarios import vista_visor_horarios


def mostrar_aplicacion(root, usuario):
    for widget in root.winfo_children():
        widget.destroy()
    base = ttk.Frame(root)
    base.pack(fill="both", expand=True)
    lateral = tk.Frame(base, bg=AZUL_OSCURO, width=248)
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

    ajustes = preferencias(usuario)
    root.ajustes_interfaz = ajustes
    activa = "Panel principal"
    confirmar_salida = None
    seleccion_anterior = ("", "")
    propuestas = {}

    def navegar(nombre):
        abrir(nombre, actualizar=True)

    vistas = {
        "Panel principal": lambda p, c: vista_dashboard(p, c, navegar),
        "Períodos académicos": lambda p, c: vista_catalogo(p, c, PERIODOS),
        "Semestres": vista_semestres,
        "Pensum": lambda p, c: vista_materias(p, c, lambda: navegar("Pensum")),
        "Secciones": vista_secciones,
        "Docentes": lambda p, c: vista_docentes(p, c, ajustes=ajustes),
        "Asignación de materias": vista_asignaciones,
        "Disponibilidad y carga": lambda p, c: vista_disponibilidad(p, c, ajustes=ajustes),
        "Sustituciones docentes": vista_sustituciones,
        "Aulas y laboratorios": vista_espacios,
        "Validación de datos": lambda p, c: vista_preparacion(p, c, navegar, probar),
        "Generar horarios": lambda p, c: vista_generar_horario(p, c, navegar, propuestas),
        "Horarios generados": vista_visor_horarios,
    }
    for tipo in ("sección", "docente", "aula"):
        vistas[f"Por {tipo}"] = lambda p, c, t=tipo: vista_reportes(p, c, t, ajustes["presencial"])
    if usuario.administrador:
        vistas.update({
            "Asignación de aulas": lambda p, c: vista_asignacion_aulas(p, c, ajustes),
            "Carreras": lambda p, c: vista_catalogo(p, c, CARRERAS),
            "Usuarios": vista_usuarios,
            "Configuración": lambda p, c: vista_configuracion(p, c, ajustes),
        })
    carreras = {}
    periodos = {}

    def probar(contexto):
        periodo = cargar_prueba(contexto)
        recargar_selectores(periodo)
        abrir("Validación de datos")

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
        nonlocal activa, confirmar_salida, seleccion_anterior
        if confirmar_salida and not confirmar_salida():
            cb_carrera.set(seleccion_anterior[0])
            cb_periodo.set(seleccion_anterior[1])
            return
        confirmar_salida = None
        cambio = activa != nombre
        activa = nombre
        for widget in area.winfo_children():
            widget.destroy()
        contenido = ttk.Frame(area, padding=(22, 18))
        contenido.place(relwidth=1, relheight=1)
        seleccionar(nombre)
        try:
            if actualizar:
                recargar_selectores()
            contexto = Contexto(usuario, carreras.get(cb_carrera.get()), periodos.get(cb_periodo.get()))
            if nombre in ("Secciones", "Asignación de materias", "Disponibilidad y carga",
                          "Validación de datos", "Sustituciones docentes") and contexto.periodo is not None:
                verificar_migracion()
            seleccion_anterior = cb_carrera.get(), cb_periodo.get()
            resultado = vistas[nombre](contenido, contexto)
            if nombre in ("Disponibilidad y carga", "Asignación de aulas"):
                confirmar_salida = resultado
            if cambio and ajustes["animaciones"]:
                animar_entrada(contenido)
        except (Error, ValueError) as error:
            informar_error(contenido, error)

    pie = tk.Frame(lateral, bg=AZUL_OSCURO, pady=9)
    pie.pack(side="bottom", fill="x", padx=12)
    tk.Frame(pie, bg="#263A68", height=1).pack(fill="x", pady=(0, 5))
    def cerrar_ventana():
        if not confirmar_salida or confirmar_salida():
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", cerrar_ventana)

    def cerrar_sesion():
        if confirmar_salida and not confirmar_salida():
            return
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        cerrar_lectura()
        vista_login(root, mostrar_aplicacion)

    tk.Button(pie, text="Cerrar sesión", command=cerrar_sesion,
              bg=AZUL_OSCURO, fg=AZUL_CLARO, activebackground="#1C3163", activeforeground=BLANCO,
              font=(FUENTE, 10), relief="flat", anchor="w", padx=12, pady=5, bd=0,
              cursor="hand2", highlightthickness=1, highlightbackground=AZUL_OSCURO,
              highlightcolor=AZUL_CLARO).pack(fill="x")
    seleccionar = crear_menu(lateral, vistas, navegar, ajustes)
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
    try:
        root.mainloop()
    finally:
        cerrar_lectura()


if __name__ == "__main__":
    main()
