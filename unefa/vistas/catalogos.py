"""Formularios y listados de los catálogos de planificación."""

from dataclasses import dataclass
from datetime import date
import tkinter as tk
from tkinter import ttk

from mysql.connector import Error

from unefa.asignacion_aulas import ASIGNADOS, exigir_espacio
from unefa.conexion import consultar, escribir, transaccion
from unefa.distribucion import MAX_BLOQUES_MATERIA_DIA, MAX_DIAS_CLASE, es_defensa, leer_reparto
from unefa.secciones import completar_materias
from unefa.vistas.calendario import campo_fecha
from unefa.vistas.interfaz import aviso_periodo, confirmar_accion, mostrar_guardado, texto_busqueda
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, interruptor, llenar, opciones, tabla, titulo
from unefa.vistas.planificacion import seccion_del_periodo


@dataclass(frozen=True)
class Campo:
    clave: str
    etiqueta: str
    tipo: str = "texto"
    opcional: bool = False
    fuente: str = ""


@dataclass(frozen=True)
class Catalogo:
    nombre: str
    tabla: str
    pk: str
    campos: tuple
    columnas: tuple
    consulta: str
    por_carrera: bool = False
    historico: str = ""
    por_periodo: bool = False
    ayuda_formulario: str = ""


FUENTES = {
    "dedicacion": """SELECT id_dedicacion,
                            IF(nombre='Tiempo variable', 'Tiempo variable · Por hora · Máx. 10 h',
                               CONCAT('Planta · ',nombre,' · ',horas_maximas,' h'))
                     FROM tipos_dedicacion
                     WHERE nombre IN ('Tiempo variable','Medio tiempo','Tiempo completo','Dedicación exclusiva')
                     ORDER BY nombre='Tiempo variable' DESC, horas_maximas""",
    "estatus_docente": "SELECT id_estatus_docente, estatus FROM estatus_docentes ORDER BY id_estatus_docente",
    "estatus_espacio": "SELECT id_estatus_espacio, estatus FROM estatus_espacios ORDER BY id_estatus_espacio",
    "estatus_seccion": "SELECT id_estatus_seccion, estatus FROM estatus_secciones ORDER BY id_estatus_seccion",
    "espacio": "SELECT id_espacio, CONCAT(codigo_aula, ' · ', nombre_ubicacion) " + ASIGNADOS + " ORDER BY codigo_aula",
    "semestre": "SELECT id_semestre, CONCAT(numero_semestre, '.º semestre') "
                "FROM semestres WHERE id_carrera = %s ORDER BY numero_semestre",
    "carrera": "SELECT id_carrera, nombre_carrera FROM carreras ORDER BY nombre_carrera",
}


def pares(consulta, parametros=()):
    return [tuple(fila.values()) for fila in consultar(consulta, parametros)]


ELEMENTOS = {
    "docentes": ("un docente", "el docente"),
    "carreras": ("una carrera", "la carrera"),
    "semestres": ("un semestre", "el semestre"),
    "periodos_academicos": ("un período académico", "el período académico"),
    "secciones": ("una sección", "la sección"),
    "materias": ("una materia", "la materia"),
    "espacios": ("un aula", "el aula"),
}


HORAS = ("horas_teoricas", "horas_practicas", "horas_laboratorio")


def campo_reparto(padre, variable, variables):
    marco = ttk.Frame(padre)
    datos = {campo.clave: valor for campo, valor, _ in variables}
    partes = variable.get().split("+")
    validar = (marco.register(lambda t: not t or (t.isascii() and t.isdecimal() and len(t) <= 2)), "%P")
    entradas = []
    aviso = ttk.Label(marco, style="Muted.TLabel")
    aviso.grid(row=1, column=0, columnspan=6, sticky="w")

    def actualizar(*_):
        materia = {"nombre_asignatura": datos["nombre_asignatura"].get()}
        valores = [datos[k].get().strip() for k in HORAS]
        total = sum(int(v) for v in valores if v.isdecimal() and len(v) <= 3)
        defensa = es_defensa(materia)
        limite = min(total // 2, MAX_DIAS_CLASE)
        usados = []
        for i, (valor, celda) in enumerate(entradas):
            if defensa or (i >= limite and not valor.get()) or (total < 4 and not valor.get()):
                celda.grid_remove()
            else:
                celda.grid()
                if valor.get():
                    usados.append(valor.get())
        variable.set("+".join(usados))
        if defensa:
            texto = "Fijo · 2 de terreno + 2 de teoría"
        elif usados:
            texto = f"{sum(map(int, usados))} de {total} bloques · Un día por casilla"
        elif total < 4:
            texto = f"{total} bloques · Una sola sesión" if total else "Indica las horas semanales"
        else:
            texto = f"{total} bloques · Máximo {MAX_BLOQUES_MATERIA_DIA} por día · Vacío para automático"
        aviso.configure(text=texto)

    for i in range(6):
        celda = ttk.Frame(marco)
        celda.grid(row=0, column=i)
        if i:
            ttk.Label(celda, text="+").pack(side="left")
        valor = tk.StringVar(marco, value=partes[i] if i < len(partes) else "")
        ttk.Entry(celda, width=3, justify="center", textvariable=valor,
                  validate="key", validatecommand=validar).pack(side="left")
        entradas.append((valor, celda))
        valor.trace_add("write", actualizar)
    for clave in (*HORAS, "nombre_asignatura"):
        datos[clave].trace_add("write", actualizar)
    actualizar()
    return marco


def validar_reparto(datos):
    total = sum(datos[k] for k in HORAS)
    if es_defensa(datos) and total != 4:
        raise ValueError("Defensa Integral requiere cuatro bloques semanales.")
    partes = leer_reparto(dict(datos, horas_semanales=total), datos["reparto_bloques"])
    if partes is None:
        raise ValueError(f"Distribuye los {total} bloques en sesiones de 2 a {MAX_BLOQUES_MATERIA_DIA} bloques por día "
                         "o deja todas las casillas vacías para usar el reparto automático.")
    datos["reparto_bloques"] = "+".join(map(str, partes)) or None


def vista_catalogo(padre, contexto, catalogo, acciones=None, mostrar_titulo=True, nuevo=None, *,
                   ajustes=None, acciones_generales=()):
    if mostrar_titulo:
        titulo(padre, catalogo.nombre)
    if catalogo.por_carrera and contexto.carrera is None:
        ttk.Label(padre, text="Selecciona una carrera para continuar.").pack(anchor="w")
        return
    if catalogo.por_periodo and contexto.periodo is None:
        ttk.Label(padre, text="Selecciona un período para continuar.").pack(anchor="w")
        return

    detalles = {
        "docentes": "La disponibilidad y la carga se definen en cada período.",
        "espacios": "La asignación de aulas a carreras se define en cada período.",
        "materias": "El reparto de horas se aplica a todas las secciones de la materia.",
        "semestres": "Las secciones de cada semestre pueden variar entre períodos.",
        "secciones": "Puedes copiar secciones de otro período.",
        "periodos_academicos": "Aquí se muestran todos los períodos registrados.",
    }
    aviso_periodo(padre, detalles.get(catalogo.tabla, ""), por_periodo=catalogo.por_periodo)
    busqueda = ttk.Frame(padre, style="Card.TFrame", padding=(12, 7))
    busqueda.pack(fill="x", pady=(0, 6))
    ttk.Label(busqueda, text="Buscar", style="Card.TLabel").pack(side="left", padx=(0, 8))
    filtro = tk.StringVar()
    entrada = ttk.Entry(busqueda, textvariable=filtro, width=28)
    entrada.pack(side="left", padx=(0, 12))
    entrada.bind("<Escape>", lambda _: filtro.set(""))
    resumen = ttk.Label(busqueda, style="Card.TLabel")
    resumen.pack(side="right")
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 6))
    marco, vista = tabla(padre, catalogo.columnas)
    marco.pack(fill="both", expand=True)
    registros = {}

    def mostrar(*_):
        texto = texto_busqueda(filtro.get().strip())
        llenar(vista, (
            (pk, [fila[clave] for clave, _, _ in catalogo.columnas])
            for pk, fila in registros.items()
            if not texto or any(texto in texto_busqueda(fila[clave]) for clave, _, _ in catalogo.columnas)
        ))
        cantidad = len(vista.get_children())
        if texto:
            resumen.configure(text=f"{cantidad} de {len(registros)} registros")
        else:
            resumen.configure(text="1 registro" if cantidad == 1 else f"{cantidad} registros")

    def cargar():
        sql = catalogo.consulta
        args = (contexto.carrera,) if catalogo.por_carrera else ()
        if catalogo.por_periodo:
            args += (contexto.periodo,)
        filas = consultar(sql, args)
        if catalogo.tabla == "materias":
            for fila in filas:
                fila["reparto"] = "2+2 fijo" if es_defensa(fila) else fila.get("reparto_bloques") or "Automático"
        registros.clear()
        registros.update((fila[catalogo.pk], fila) for fila in filas)
        mostrar()

    elemento, objeto = ELEMENTOS.get(catalogo.tabla, ("un registro", "el registro"))

    def seleccionado():
        seleccion = vista.selection()
        if seleccion:
            return int(seleccion[0])
        avisar_seleccion(vista, elemento)
        return None

    def ejecutar(accion):
        pk = seleccionado()
        if pk is not None:
            accion(pk, cargar)

    def editar_seleccion():
        pk = seleccionado()
        if pk is not None:
            editar(pk)

    def eliminar():
        pk = seleccionado()
        if pk is None or not confirmar_accion(
            "Eliminar registro", "¿Deseas eliminar el registro seleccionado?", parent=padre, eliminar=True,
        ):
            return
        try:
            with transaccion() as cursor:
                if catalogo.por_periodo:
                    seccion_del_periodo(cursor, contexto, pk)
                if catalogo.historico:
                    cursor.execute(catalogo.historico, (pk,))
                    if cursor.fetchone():
                        raise ValueError("El registro pertenece a un horario guardado. Puedes cambiar su estatus.")
                cursor.execute(f"DELETE FROM {catalogo.tabla} WHERE {catalogo.pk} = %s", (pk,))
            cargar()
            mostrar_guardado(padre, titulo="Registro eliminado")
        except (Error, ValueError) as error:
            informar_error(padre, error, al_eliminar=objeto)

    def editar(pk=None):
        actual = registros.get(pk, {})
        nombre = actual.get("codigo_grupo", "registro")
        ventana, cuerpo = dialogo(padre, f"Editar {nombre}" if pk else "Nuevo registro")
        variables = []
        inicio = None
        cuerpo.columnconfigure(1, weight=1)
        try:
            for indice, campo in enumerate(catalogo.campos):
                ttk.Label(cuerpo, text=campo.etiqueta).grid(row=indice, column=0, sticky="w", padx=(0, 12), pady=4)
                valor = actual.get(campo.clave)
                variable = tk.StringVar(value="" if valor is None else valor)
                mapa = None
                if campo.tipo == "bool" and campo.fuente == "estatus_docente":
                    estados = {nombre: pk for pk, nombre in pares(FUENTES[campo.fuente])}
                    if not {"Activo", "Inactivo"} <= estados.keys():
                        raise ValueError("Faltan los estatus Activo e Inactivo en el catálogo docente.")
                    mapa = {False: estados["Inactivo"], True: estados["Activo"]}
                    if pk is not None and valor not in mapa.values():
                        raise ValueError("El estatus del docente no corresponde a Activo o Inactivo.")
                    variable = tk.BooleanVar(master=cuerpo, value=pk is None or valor == mapa[True])
                    widget = interruptor(cuerpo, variable, textos=("Inactivo", "Activo"), ajustes=ajustes)
                elif campo.fuente:
                    parametros = (contexto.carrera,) if campo.fuente == "semestre" else ()
                    if campo.fuente == "espacio":
                        parametros = (contexto.carrera, contexto.periodo)
                    widget = ttk.Combobox(cuerpo, textvariable=variable, state="readonly", width=32)
                    mapa = opciones(widget, pares(FUENTES[campo.fuente], parametros), valor,
                                    "Sin asignar" if campo.opcional else None)
                elif campo.tipo == "bool":
                    variable = tk.BooleanVar(master=cuerpo, value=bool(valor))
                    widget = interruptor(cuerpo, variable, ajustes=ajustes)
                elif campo.tipo == "reparto":
                    widget = campo_reparto(cuerpo, variable, variables)
                elif campo.tipo == "fecha":
                    widget = campo_fecha(cuerpo, variable, inicio)
                    if campo.clave == "fecha_inicio":
                        inicio = variable
                else:
                    widget = ttk.Entry(cuerpo, textvariable=variable, width=35)
                widget.grid(row=indice, column=1, sticky="w" if campo.tipo == "bool" else "ew", pady=4)
                variables.append((campo, variable, mapa))
        except (Error, ValueError) as error:
            ventana.destroy()
            informar_error(padre, error)
            return

        def guardar():
            try:
                datos = {}
                for campo, variable, mapa in variables:
                    valor = variable.get()
                    if mapa is not None:
                        valor = mapa.get(valor)
                    elif campo.tipo == "bool":
                        valor = int(valor)
                    else:
                        valor = valor.strip()
                        if valor and campo.tipo == "int":
                            valor = int(valor)
                        if valor and campo.tipo == "fecha":
                            valor = date.fromisoformat(valor)
                    if valor in ("", None) and not campo.opcional:
                        raise ValueError(f"Completa el campo «{campo.etiqueta}».")
                    datos[campo.clave] = None if valor == "" else valor
                if catalogo.tabla == "materias":
                    validar_reparto(datos)
                if catalogo.tabla == "periodos_academicos" and datos["fecha_fin"] <= datos["fecha_inicio"]:
                    raise ValueError("La fecha de fin debe ser posterior al inicio del período.")
                if catalogo.tabla == "semestres":
                    datos["id_carrera"] = contexto.carrera
                if catalogo.tabla == "docentes":
                    datos["cedula"] = datos["cedula"].upper()
                    if pk is not None and datos["id_dedicacion"] != actual["id_dedicacion"]:
                        datos["carga_base"] = None
                if catalogo.tabla == "espacios" and "laboratorio" in datos["tipo_espacio"].casefold():
                    raise ValueError("Los laboratorios se coordinan entre docentes. Registra solo aulas de clase.")
                if catalogo.tabla == "espacios" and any(
                    datos[campo] is not None and datos[campo] < 0
                    for campo in ("capacidad_normal", "capacidad_actual")
                ):
                    raise ValueError("La capacidad del espacio no puede ser negativa.")
                if pk is None:
                    if catalogo.por_periodo:
                        datos["id_periodo"] = contexto.periodo
                    marcas = ", ".join(["%s"] * len(datos))
                    with transaccion() as cursor:
                        if catalogo.tabla == "secciones":
                            exigir_espacio(cursor, contexto, datos.get("id_espacio"))
                        cursor.execute(f"INSERT INTO {catalogo.tabla} ({', '.join(datos)}) VALUES ({marcas})",
                                       tuple(datos.values()))
                        if catalogo.tabla == "materias":
                            completar_materias(cursor, datos["id_semestre"])
                        if contexto.carrera and catalogo.tabla == "espacios":
                            cursor.execute("INSERT INTO responsables_espacios (id_espacio, id_carrera) VALUES (%s, %s)",
                                           (cursor.lastrowid, contexto.carrera))
                else:
                    cambios = ", ".join(f"{nombre} = %s" for nombre in datos)
                    sql = f"UPDATE {catalogo.tabla} SET {cambios} WHERE {catalogo.pk} = %s"
                    if catalogo.tabla == "materias":
                        with transaccion() as cursor:
                            cursor.execute(sql, (*datos.values(), pk))
                            completar_materias(cursor, datos["id_semestre"])
                    elif catalogo.por_periodo:
                        with transaccion() as cursor:
                            seccion_del_periodo(cursor, contexto, pk)
                            exigir_espacio(cursor, contexto, datos.get("id_espacio"))
                            cursor.execute(sql, (*datos.values(), pk))
                    elif not contexto.usuario.administrador and catalogo.tabla in ("docentes", "espacios"):
                        with transaccion() as cursor:
                            if catalogo.tabla == "docentes":
                                cursor.execute("SELECT id_docente FROM docentes WHERE id_docente=%s FOR UPDATE", (pk,))
                                cursor.fetchone()
                                cursor.execute("""SELECT s.id_carrera FROM docentes_materias dm
                                                  JOIN materias m USING (id_materia)
                                                  JOIN semestres s USING (id_semestre)
                                                  WHERE dm.id_docente=%s FOR UPDATE""", (pk,))
                            else:
                                cursor.execute("SELECT id_carrera FROM responsables_espacios WHERE id_espacio=%s FOR UPDATE", (pk,))
                            if {fila["id_carrera"] for fila in cursor.fetchall()} != {contexto.carrera}:
                                raise ValueError("Solo puedes editar registros exclusivos de tu carrera. Solicita el cambio al superadministrador.")
                            cursor.execute(sql, (*datos.values(), pk))
                    else:
                        escribir(sql, (*datos.values(), pk))
                ventana.grab_release()
                ventana.destroy()
                cargar()
                mostrar_guardado(entrada if filtro.get() else padre)
            except (Error, ValueError) as error:
                informar_error(ventana if ventana.winfo_exists() else padre, error)

        fila_guardar = len(variables)
        if catalogo.ayuda_formulario:
            ttk.Label(cuerpo, text=catalogo.ayuda_formulario, style="Muted.TLabel", wraplength=430).grid(
                row=fila_guardar, column=0, columnspan=2, sticky="w", pady=(4, 0))
            fila_guardar += 1
        ttk.Button(cuerpo, text="Guardar", style="Primary.TButton", command=guardar).grid(
            row=fila_guardar, column=1, sticky="e", pady=(10, 0),
        )
        ventana.bind("<Escape>", lambda _: ventana.destroy())

    operativo = catalogo.tabla in ("docentes", "materias", "semestres", "espacios", "secciones")
    puede_editar = contexto.usuario.administrador or operativo
    if puede_editar or catalogo.tabla == "periodos_academicos":
        comando = editar if nuevo is None else lambda: nuevo(padre, contexto, cargar)
        ttk.Button(barra, text="Nuevo" if nuevo is None else "Crear secciones",
                   style="Primary.TButton", command=comando).pack(side="left", padx=3)
    if puede_editar:
        ttk.Button(barra, text="Editar", command=editar_seleccion).pack(side="left", padx=3)
        if contexto.usuario.administrador or catalogo.por_periodo:
            ttk.Button(barra, text="Eliminar", style="Danger.TButton", command=eliminar).pack(side="left", padx=3)
        vista.bind("<Double-1>", lambda evento: editar_seleccion() if vista.identify_row(evento.y) else None)
    if acciones:
        for etiqueta, accion in acciones:
            ttk.Button(barra, text=etiqueta, command=lambda a=accion: ejecutar(a)).pack(side="left", padx=3)
    for etiqueta, accion in acciones_generales:
        ttk.Button(barra, text=etiqueta, command=lambda a=accion: a(cargar)).pack(side="left", padx=3)
    filtro.trace_add("write", mostrar)
    cargar()


CARRERAS = Catalogo(
    "Carreras", "carreras", "id_carrera",
    (Campo("codigo_carrera", "Código"), Campo("nombre_carrera", "Nombre")),
    (("codigo_carrera", "Código", 110), ("nombre_carrera", "Carrera", 350)),
    "SELECT * FROM carreras ORDER BY nombre_carrera",
)
SEMESTRES = Catalogo(
    "Semestres", "semestres", "id_semestre", (Campo("numero_semestre", "Número", "int"),),
    (("numero_semestre", "Semestre", 160),),
    "SELECT * FROM semestres WHERE id_carrera = %s ORDER BY numero_semestre", True,
)
PERIODOS = Catalogo(
    "Períodos académicos", "periodos_academicos", "id_periodo",
    (Campo("nombre_periodo", "Período"), Campo("fecha_inicio", "Inicio", "fecha"),
     Campo("fecha_fin", "Fin", "fecha")),
    (("nombre_periodo", "Período", 220), ("fecha_inicio", "Inicio", 140), ("fecha_fin", "Fin", 140)),
    "SELECT * FROM periodos_academicos ORDER BY fecha_inicio DESC, nombre_periodo",
)
