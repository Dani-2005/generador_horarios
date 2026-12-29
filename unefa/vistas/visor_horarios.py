from collections import defaultdict
from tkinter import messagebox, ttk

from mysql.connector import Error

from unefa.horarios import avanzar_estado, celdas, guardar_presencialidad, mover_bloque, versiones
from unefa.vistas.vigencia import SelectorFecha
from unefa.vistas.catalogos import pares
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.planificacion import verificar_migracion


VISTAS = ("SICEU · Completo", "Presencial · Para entregar")


def hora(valor):
    segundos = int(valor.total_seconds())
    return f"{segundos // 3600:02d}:{segundos // 60 % 60:02d}"


def decidir_presenciales(padre, contexto, version, filas, recargar, grupo=None):
    ventana, cuerpo = dialogo(padre, "Horas presenciales del borrador")
    ttk.Label(cuerpo, text="Elige la sección y la materia. Selecciona los bloques que deseas cambiar.").pack(anchor="w")
    ttk.Label(cuerpo, text="Solo SICEU conserva el bloque oficial y lo excluye del horario para entregar.",
              style="Muted.TLabel").pack(anchor="w", pady=(3, 10))
    filtros = ttk.Frame(cuerpo)
    filtros.pack(fill="x")
    seccion = ttk.Combobox(filtros, state="readonly", width=19)
    seccion.pack(side="left", padx=(0, 8))
    materia = ttk.Combobox(filtros, state="readonly", width=48)
    materia.pack(side="left", fill="x", expand=True)
    grupos = opciones(seccion, sorted({(f["id_seccion"], f["codigo_grupo"]) for f in filas},
                                     key=lambda par: par[1]), grupo)
    marco, lista = tabla(cuerpo, (("dia", "Día", 95), ("hora", "Bloque", 111), ("doc", "Docente", 180),
                                  ("aula", "Aula", 71), ("estado", "Se muestra en", 135)), altura=8)
    lista.configure(selectmode="extended")
    marco.pack(fill="both", expand=True, pady=8)
    resumen = ttk.Label(cuerpo)
    resumen.pack(anchor="w", pady=(0, 8))
    originales = {f["id_celda"]: bool(f["presencial"]) for f in filas}
    estados = originales.copy()
    materias = {}

    def mostrar(*_):
        clases = [f for f in filas if f["id_seccion"] == grupos.get(seccion.get())
                  and f["id_materia"] == materias.get(materia.get())]
        llenar(lista, ((f["id_celda"], (f["nombre_dia"], f"{hora(f['hora_inicio'])}–{hora(f['hora_fin'])}",
                       f["docente"], f["codigo_aula"], "Ambos horarios" if estados[f["id_celda"]] else "Solo SICEU"))
                       for f in clases))
        cantidad = sum(estados[f["id_celda"]] for f in clases)
        resumen.config(text=f"{cantidad} de {len(clases)} bloques presenciales  ·  {len(clases)-cantidad} solo SICEU")

    def elegir_seccion(*_):
        materias.clear()
        materias.update(opciones(materia, sorted({(f["id_materia"], f["nombre_asignatura"]) for f in filas
                                                 if f["id_seccion"] == grupos.get(seccion.get())},
                                                key=lambda par: par[1])))
        mostrar()

    def marcar(presencial):
        seleccion = lista.selection()
        if not seleccion:
            avisar_seleccion(lista, "uno o varios bloques")
            return
        for pk in seleccion:
            estados[int(pk)] = presencial
        mostrar()
        lista.selection_set(seleccion)

    def guardar():
        cambios = {pk: valor for pk, valor in estados.items() if valor != originales[pk]}
        if cambios:
            try:
                guardar_presencialidad(contexto, version, cambios)
            except (Error, ValueError) as error:
                informar_error(ventana, error)
                return
        ventana.destroy()
        recargar(version)

    acciones = ttk.Frame(cuerpo)
    acciones.pack(fill="x")
    ttk.Button(acciones, text="Presencial", command=lambda: marcar(True)).pack(side="left")
    ttk.Button(acciones, text="Solo SICEU", command=lambda: marcar(False)).pack(side="left", padx=6)
    ttk.Button(acciones, text="Guardar cambios", style="Primary.TButton", command=guardar).pack(side="right")
    seccion.bind("<<ComboboxSelected>>", elegir_seccion)
    materia.bind("<<ComboboxSelected>>", mostrar)
    elegir_seccion()


def vista_visor_horarios(padre, contexto):
    titulo(padre, "Horarios generados", "Consulta, revisa y publica las versiones del período seleccionado.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return

    verificar_migracion()
    fila_version = ttk.Frame(padre)
    fila_version.pack(fill="x", pady=(0, 8))
    ttk.Label(fila_version, text="Versión").pack(side="left", padx=(0, 8))
    selector = ttk.Combobox(fila_version, state="readonly", width=32)
    selector.pack(side="left", padx=(0, 8))
    consulta = SelectorFecha(padre, contexto, lambda: cargar_version(conservar=True))
    filtro_frame = ttk.Frame(padre)
    filtro_frame.pack(fill="x", pady=(0, 10))
    filtros = {
        "Sección": ("id_seccion", "codigo_grupo"),
        "Docente": ("id_docente", "docente"),
        "Semestre": ("numero_semestre", "numero_semestre"),
        "Espacio": ("id_espacio", "codigo_aula"),
        "Laboratorio": ("id_espacio", "codigo_aula"),
    }
    tipo = ttk.Combobox(filtro_frame, state="readonly", values=list(filtros), width=14)
    tipo.set("Sección")
    tipo.pack(side="left", padx=(0, 8))
    elemento = ttk.Combobox(filtro_frame, state="readonly", width=33)
    elemento.pack(side="left")
    modalidad = ttk.Combobox(filtro_frame, state="readonly", values=VISTAS, width=26)
    modalidad.current(0)
    modalidad.pack(side="left", padx=8)
    columnas = [("hora", "Bloque", 104)]
    columnas.extend((str(i), nombre, 100) for i, nombre in enumerate(
        ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"), start=1,
    ))
    marco, vista = tabla(padre, columnas)
    marco.pack(fill="both", expand=True)
    detalle = ttk.Label(padre, text="", justify="left", wraplength=850)
    detalle.pack(anchor="w", pady=(8, 0))
    almacen = []
    versiones_por_etiqueta = {}
    grupos = {}
    detalle_bloques = {}

    def seleccionadas():
        pk = grupos.get(elemento.get())
        campo, _ = filtros[tipo.get()]
        return [f for f in almacen if (elemento.get() == "Todos" or f[campo] == pk)
                and (tipo.get() != "Laboratorio" or "laboratorio" in f["tipo_espacio"].casefold())]

    def render(*_):
        por_bloque = defaultdict(lambda: defaultdict(list))
        detalle_bloques.clear()
        clases = seleccionadas()
        for f in clases:
            if modalidad.current() == 1 and not f["presencial"]:
                continue
            franja = (f["hora_inicio"], f["hora_fin"])
            por_bloque[franja][f["id_dia"]].append(f)
        filas = []
        for i, (franja, dias) in enumerate(sorted(por_bloque.items())):
            valores = [f"{hora(franja[0])}–{hora(franja[1])}"]
            for dia in range(1, 7):
                celdas_dia = dias.get(dia, ())
                valores.append(" / ".join(("Vacante · " if f["id_docente"] is None else "") +
                                         ("Solo SICEU · " if not f["presencial"] else "") +
                                         f"{f['nombre_asignatura']} · {f['nombre_ubicacion']}" for f in celdas_dia))
                detalle_bloques[str(i), dia] = "\n".join(
                    f"{f['codigo_grupo']} · {f['nombre_asignatura']} · {f['docente']} · "
                    f"{f['nombre_ubicacion']} ({f['codigo_aula']})"
                    for f in celdas_dia
                )
            filas.append((i, valores))
        llenar(vista, filas)
        detalle.config(text=f"{len(clases)} bloques oficiales  ·  {sum(f['presencial'] for f in clases)} presenciales"
                       if clases else "Sin bloques para la selección actual.")

    def cargar_filtro(*_):
        campo, etiqueta = filtros[tipo.get()]
        def texto(fila):
            if campo == "numero_semestre":
                return f"{fila[etiqueta]}.º semestre"
            if campo == "id_docente":
                if fila[campo] is None:
                    return fila[etiqueta]
                return f"{fila[etiqueta]} · {fila['cedula']}"
            if campo == "id_espacio":
                return f"{fila['nombre_ubicacion']} · {fila['codigo_aula']}"
            return str(fila[etiqueta])

        items = {
            f[campo]: texto(f)
            for f in almacen if tipo.get() != "Laboratorio" or "laboratorio" in f["tipo_espacio"].casefold()
        }
        grupos.clear()
        grupos.update(opciones(elemento, sorted(items.items(), key=lambda item: item[1]), vacio="Todos"))
        render()

    def cargar_version(*_, conservar=False):
        previo = elemento.get() if conservar else None
        version = versiones_por_etiqueta.get(selector.get())
        almacen[:] = celdas(contexto, version["id_horario_maestro"], consulta.fecha, consulta.original) if version else []
        siguiente = {"Borrador": "Marcar como revisado", "Revisado": "Publicar"}
        texto = siguiente.get(version["estado"]) if version else None
        ajustar.state(["!disabled"] if version and version["estado"] == "Borrador" else ["disabled"])
        presencial.state(["!disabled"] if version and version["estado"] == "Borrador" and almacen else ["disabled"])
        if texto:
            boton.config(text=texto)
            boton.state(["!disabled"])
        else:
            boton.config(text="Cambiar estado")
            boton.state(["disabled"])
        cargar_filtro()
        if previo in grupos:
            elemento.set(previo)
            render()

    def cargar(preferida=None):
        filas = versiones(contexto)
        versiones_por_etiqueta.clear()
        versiones_por_etiqueta.update(
            (f"#{f['id_horario_maestro']} · {f['descripcion_version']} · {f['estado']}", f) for f in filas
        )
        opciones(selector, ((f["id_horario_maestro"], e) for e, f in versiones_por_etiqueta.items()), preferida)
        cargar_version()

    def cambiar_estado():
        version = versiones_por_etiqueta.get(selector.get())
        aviso = ("\nLas sustituciones de versiones anteriores se conservarán solo en esas versiones."
                 if version and version["estado"] == "Revisado" else "")
        if not version or not messagebox.askyesno(
            "Estado de la versión", f"¿Confirmas la acción «{boton.cget('text')}»?{aviso}", parent=padre,
        ):
            return
        try:
            pk = version["id_horario_maestro"]
            avanzar_estado(contexto, pk)
            cargar(pk)
        except (Error, ValueError) as error:
            informar_error(padre, error)

    def ver_celda(evento):
        fila = vista.identify_row(evento.y)
        columna = vista.identify_column(evento.x)
        if fila and columna:
            detalle.config(text=detalle_bloques.get((fila, int(columna[1:]) - 1), ""))

    def editar_bloque():
        ventana, cuerpo = dialogo(padre, "Ajustar bloque del borrador")
        def selector_dato(nombre, valores):
            ttk.Label(cuerpo,text=nombre).pack(anchor="w")
            combo = ttk.Combobox(cuerpo, state="readonly", width=70)
            combo.pack(fill="x", pady=(2, 8))
            return combo, opciones(combo,valores)
        clases = [(f["id_celda"], f"{f['nombre_dia']} {hora(f['hora_inicio'])} · {f['codigo_grupo']} · {f['nombre_asignatura']}")
                  for f in seleccionadas() if modalidad.current() == 0 or f["presencial"]]
        clase, clases = selector_dato("Clase que deseas mover", clases)
        dia, dias = selector_dato("Día de destino", pares("SELECT id_dia,nombre_dia FROM dias_semana ORDER BY id_dia"))
        bloque, bloques = selector_dato("Bloque de destino", pares("SELECT id_bloque,CONCAT(hora_inicio,' – ',hora_fin) FROM bloques_horas ORDER BY hora_inicio"))
        aula, aulas = selector_dato("Aula de destino", pares("""SELECT id_espacio,CONCAT(codigo_aula,' · ',nombre_ubicacion)
            FROM espacios JOIN estatus_espacios USING(id_estatus_espacio) WHERE estatus='Activo'
            AND tipo_espacio NOT IN ('Ambiente','Referencia SICEU') ORDER BY codigo_aula"""))
        def seleccionar(*_):
            f = next((f for f in almacen if f["id_celda"]==clases.get(clase.get())), None)
            if f:
                for combo, mapa, clave in ((dia,dias,"id_dia"),(bloque,bloques,"id_bloque"),(aula,aulas,"id_espacio")):
                    combo.set(next((k for k,v in mapa.items() if v==f[clave]),""))
        def guardar():
            try:
                version = versiones_por_etiqueta[selector.get()]["id_horario_maestro"]
                mover_bloque(contexto,version,clases.get(clase.get()),dias.get(dia.get()),bloques.get(bloque.get()),aulas.get(aula.get()))
                ventana.destroy()
                cargar(version)
            except (Error,ValueError) as error:
                informar_error(padre,error)
        clase.bind("<<ComboboxSelected>>", seleccionar)
        seleccionar()
        ttk.Button(cuerpo,text="Guardar ajuste",style="Primary.TButton",command=guardar).pack(anchor="e")

    def configurar_presenciales():
        version = versiones_por_etiqueta[selector.get()]["id_horario_maestro"]
        grupo = grupos.get(elemento.get()) if tipo.get() == "Sección" else None
        decidir_presenciales(padre, contexto, version, almacen, cargar, grupo)

    presencial = ttk.Button(fila_version, text="Horas presenciales", command=configurar_presenciales)
    ajustar = ttk.Button(fila_version, text="Ajustar bloque", command=editar_bloque)
    boton = ttk.Button(fila_version, text="Cambiar estado", style="Primary.TButton", command=cambiar_estado)
    boton.pack(side="left")
    ajustar.pack(side="left", padx=6)
    presencial.pack(side="left")
    selector.bind("<<ComboboxSelected>>", cargar_version)
    tipo.bind("<<ComboboxSelected>>", cargar_filtro)
    elemento.bind("<<ComboboxSelected>>", render)
    modalidad.bind("<<ComboboxSelected>>", render)
    vista.bind("<ButtonRelease-1>", ver_celda)
    cargar()
