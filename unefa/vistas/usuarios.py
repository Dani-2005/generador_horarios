from tkinter import ttk

import bcrypt
from mysql.connector import Error

from unefa.vistas.catalogos import pares
from unefa.conexion import consultar, crear_usuario, escribir
from unefa.vistas.interfaz import aviso_periodo, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo


def vista_usuarios(padre, contexto):
    if not contexto.usuario.administrador:
        raise ValueError("La gestión de cuentas requiere un superadministrador.")
    titulo(padre, "Usuarios")
    aviso_periodo(padre)
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 8))
    marco, vista = tabla(padre, (("usuario", "Usuario", 130), ("correo", "Correo", 200),
                                 ("rol", "Rol", 150), ("carrera", "Carrera", 210), ("estado", "Estado", 95)))
    marco.pack(fill="both", expand=True)
    usuarios = {}

    def cargar():
        datos = consultar(
            """SELECT u.id_usuario, u.username, u.email, u.rol, c.nombre_carrera, u.activo
               FROM usuarios u LEFT JOIN carreras c USING (id_carrera) ORDER BY u.username""",
        )
        usuarios.clear()
        usuarios.update((f["id_usuario"], f) for f in datos)
        llenar(vista, ((f["id_usuario"], (f["username"], f["email"], f["rol"], f["nombre_carrera"],
                                         "Activo" if f["activo"] else "Inactivo")) for f in datos))

    def crear():
        ventana, cuerpo = dialogo(padre, "Nueva cuenta")
        cajas = []
        for etiqueta in ("Usuario", "Correo", "Contraseña inicial"):
            ttk.Label(cuerpo, text=etiqueta).pack(anchor="w")
            entrada = ttk.Entry(cuerpo, width=40, show="•" if etiqueta == "Contraseña inicial" else "")
            entrada.pack(fill="x", pady=(3, 8))
            cajas.append(entrada)
        ttk.Label(cuerpo, text="Rol").pack(anchor="w")
        rol = ttk.Combobox(cuerpo, values=["Coordinador", "Superadministrador"], state="readonly")
        rol.set("Coordinador")
        rol.pack(fill="x", pady=(3, 8))
        ttk.Label(cuerpo, text="Carrera").pack(anchor="w")
        carrera = ttk.Combobox(cuerpo, state="readonly")
        carrera.pack(fill="x", pady=(3, 8))
        carreras = opciones(carrera, pares("SELECT id_carrera, nombre_carrera FROM carreras ORDER BY nombre_carrera"))

        def guardar():
            try:
                pk = carreras.get(carrera.get()) if rol.get() == "Coordinador" else None
                if rol.get() == "Coordinador" and pk is None:
                    raise ValueError("Registra y selecciona la carrera del coordinador.")
                crear_usuario(*(campo.get() for campo in cajas), rol.get(), pk)
                ventana.destroy()
                cargar()
                mostrar_guardado(padre)
            except (Error, ValueError) as error:
                informar_error(ventana if ventana.winfo_exists() else padre, error)

        ttk.Button(cuerpo, text="Crear cuenta", style="Primary.TButton", command=guardar).pack(anchor="e")

    def restablecer():
        elegida = vista.selection()
        if not elegida:
            avisar_seleccion(vista, "un usuario")
            return
        pk = int(elegida[0])
        ventana, cuerpo = dialogo(padre, f"Contraseña de {usuarios[pk]['username']}")
        ttk.Label(cuerpo, text="Nueva contraseña").pack(anchor="w")
        nueva = ttk.Entry(cuerpo, show="•", width=32)
        nueva.pack(pady=8)

        def guardar():
            try:
                clave = nueva.get()
                if len(clave) < 12 or len(clave.encode()) > 72:
                    raise ValueError("Introduce una clave de 12 caracteres a 72 bytes.")
                escribir("UPDATE usuarios SET password_hash = %s WHERE id_usuario = %s",
                         (bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode(), pk))
                ventana.destroy()
                mostrar_guardado(padre)
            except (Error, ValueError) as error:
                informar_error(ventana, error)

        ttk.Button(cuerpo, text="Guardar", style="Primary.TButton", command=guardar).pack(anchor="e")

    ttk.Button(barra, text="Nueva cuenta", style="Primary.TButton", command=crear).pack(side="left", padx=(0, 8))
    ttk.Button(barra, text="Restablecer contraseña", command=restablecer).pack(side="left")
    cargar()
