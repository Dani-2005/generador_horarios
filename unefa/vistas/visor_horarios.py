from tkinter import ttk

from mysql.connector import Error

from unefa.asignacion_aulas import ASIGNADOS
from unefa.conexion import consultar
from unefa.horarios import FRANJAS_AJUSTE, firma_sesion, sesiones_ajustables, tramos_destino
from unefa.horarios import avanzar_estado, celdas, eliminar_version, estado_visible, mover_bloque, versiones
from unefa.vistas.semana import HorarioSemanal, hora
from unefa.vistas.coordinacion import AvisoLaboratorio
from unefa.vistas.catalogos import pares
from unefa.vistas.interfaz import confirmar_accion, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, opciones, titulo
from unefa.vistas.planificacion import verificar_migracion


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
    filtro_frame = ttk.Frame(padre)
    filtro_frame.pack(fill="x", pady=(0, 10))
    filtros = {
        "Sección": ("id_seccion", "codigo_grupo"),
        "Docente": ("id_docente", "docente"),
        "Semestre": ("numero_semestre", "numero_semestre"),
        "Espacio": ("id_espacio", "codigo_aula"),
    }
    tipo = ttk.Combobox(filtro_frame, state="readonly", values=list(filtros), width=14)
    tipo.set("Sección")
    tipo.pack(side="left", padx=(0, 8))
    elemento = ttk.Combobox(filtro_frame, state="readonly", width=33)
    elemento.pack(side="left")
    aviso_lab = AvisoLaboratorio(filtro_frame)

    def ver_celda(filas):
        detalle.config(text="\n".join(
            f"{f['codigo_grupo']} · {f.get('nombre_clase', f['nombre_asignatura'])} · {f['docente']} · "
            f"{f['nombre_ubicacion']} ({f['codigo_aula']})" for f in filas
        ))

    vista = HorarioSemanal(padre, ver_celda)
    vista.pack(fill="both", expand=True)
    detalle = ttk.Label(padre, text="", justify="left", wraplength=850)
    detalle.pack(anchor="w", pady=(8, 0))
    almacen = []
    versiones_por_etiqueta = {}
    grupos = {}

    def seleccionadas():
        pk = grupos.get(elemento.get())
        campo, _ = filtros[tipo.get()]
        return [f for f in almacen if elemento.get() == "Todos" or f[campo] == pk]

    def render(*_):
        clases = seleccionadas()
        vista.mostrar(clases)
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
            for f in almacen if (campo != "id_espacio" or f[campo] is not None)
        }
        grupos.clear()
        grupos.update(opciones(elemento, sorted(items.items(), key=lambda item: item[1]), vacio="Todos"))
        render()

    def cargar_version(*_):
        version = versiones_por_etiqueta.get(selector.get())
        almacen[:] = celdas(contexto, version["id_horario_maestro"]) if version else []
        aviso_lab.actualizar(almacen)
        siguiente = {"Borrador": "Marcar como revisado", "Revisado": "Publicar"}
        texto = siguiente.get(version["estado"]) if version else None
        ajustar.state(["!disabled"] if version and version["estado"] == "Borrador" else ["disabled"])
        borrar.state(["!disabled"] if version else ["disabled"])
        if texto:
            boton.config(text=texto)
            boton.state(["!disabled"])
        else:
            boton.config(text="Cambiar estado")
            boton.state(["disabled"])
        cargar_filtro()

    def cargar(preferida=None):
        filas = versiones(contexto)
        versiones_por_etiqueta.clear()
        versiones_por_etiqueta.update(
            (f"#{f['id_horario_maestro']} · {f['descripcion_version']} · {estado_visible(f['estado'])}", f) for f in filas
        )
        opciones(selector, ((f["id_horario_maestro"], e) for e, f in versiones_por_etiqueta.items()), preferida)
        cargar_version()

    def eliminar():
        version = versiones_por_etiqueta.get(selector.get())
        if not version:
            return
        aviso = (f"{selector.get()}\n{version['nombre_carrera']} · {version['nombre_periodo']}\n\n"
                 "Se borrarán los horarios de todas las secciones de esta versión, incluso las que "
                 "no muestra el filtro. Esta acción no se puede deshacer.")
        if version["estado"] == "Publicado":
            aviso += ("\n\nSi es la publicación vigente, la anterior volverá a estar vigente. "
                      "Si no hay otra, el período quedará sin horario publicado para esta carrera.")
        if not confirmar_accion("¿Eliminar horario?", aviso, parent=padre, eliminar=True):
            return
        try:
            eliminar_version(contexto, version["id_horario_maestro"], version["estado"])
        except (Error, ValueError) as error:
            informar_error(padre, error, al_eliminar="el horario")
            return
        cargar()
        mostrar_guardado(padre, titulo="Horario eliminado")

    def cambiar_estado():
        version = versiones_por_etiqueta.get(selector.get())
        aviso = ("\nLas sustituciones de versiones anteriores se conservarán solo en esas versiones."
                 if version and version["estado"] == "Revisado" else "")
        if not version or not confirmar_accion(
            "Estado de la versión", f"¿Confirmas la acción «{boton.cget('text')}»?{aviso}", parent=padre,
        ):
            return
        try:
            pk = version["id_horario_maestro"]
            avanzar_estado(contexto, pk)
            cargar(pk)
            mostrar_guardado(padre)
        except (Error, ValueError) as error:
            informar_error(padre, error)

    def editar_bloque():
        visibles = {f["id_celda"] for f in seleccionadas()}
        sesiones = {g[0]["id_celda"]: g for g in sesiones_ajustables(almacen)
                    if any(f["id_celda"] in visibles for f in g)}
        if not sesiones:
            avisar_seleccion(padre, "una clase que se pueda ajustar")
            return
        franjas = consultar(FRANJAS_AJUSTE)
        disponibles = {(f["id_docente"], f["id_dia"], f["id_bloque"]) for f in consultar(
            "SELECT id_docente,id_dia,id_bloque FROM disponibilidad_docentes WHERE id_periodo=%s AND esta_disponible=1",
            (contexto.periodo,))}
        ventana, cuerpo = dialogo(padre, "Ajustar clase del horario guardado")

        def selector_dato(nombre, valores):
            ttk.Label(cuerpo, text=nombre).pack(anchor="w")
            combo = ttk.Combobox(cuerpo, state="readonly", width=70)
            combo.pack(fill="x", pady=(2, 8))
            return combo, opciones(combo, valores)

        def intervalo(grupo):
            return f"{hora(grupo[0]['hora_inicio'])} – {hora(grupo[-1]['hora_fin'])}"

        etiquetas = []
        for pk, grupo in sesiones.items():
            f = grupo[0]
            etiquetas.append((pk, f"{f['nombre_dia']} {intervalo(grupo)} · {f['codigo_grupo']} · "
                                  f"{f.get('nombre_clase', f['nombre_asignatura'])}"))
        clase, clases = selector_dato("Clase completa que deseas mover", etiquetas)
        dia, dias = selector_dato("Día de destino", pares("SELECT id_dia,nombre_dia FROM dias_semana ORDER BY id_dia"))
        bloque, bloques = selector_dato("Horario de destino", [])
        aula, aulas = selector_dato("Aula de destino", [(None, "Conservar el aula de cada bloque")] + pares(
            "SELECT id_espacio,CONCAT(codigo_aula,' · ',nombre_ubicacion) " + ASIGNADOS +
            " ORDER BY codigo_aula", (contexto.carrera, contexto.periodo)))
        nota = ttk.Label(cuerpo, wraplength=560)
        nota.pack(anchor="w", pady=(0, 8))

        def actualizar_horas(*_):
            grupo = sesiones[clases[clase.get()]]
            destino = dias[dia.get()]
            opciones_hora = []
            for tramo in tramos_destino(franjas, len(grupo)):
                if all((f["id_docente"], destino, b["id_bloque"]) in disponibles for f, b in zip(grupo, tramo)):
                    opciones_hora.append((tramo[0]["id_bloque"], intervalo(tramo)))
            bloques.clear()
            bloques.update(opciones(bloque, opciones_hora, grupo[0]["id_bloque"]))
            if bloques:
                nota.configure(text=f"La clase se mueve completa ({len(grupo)} × 45 min). "
                                    "Se muestran franjas con disponibilidad docente.")
                guardar_btn.state(["!disabled"])
            else:
                nota.configure(text="El docente no tiene suficientes bloques consecutivos ese día. Elige otro día.")
                guardar_btn.state(["disabled"])

        def seleccionar(*_):
            grupo = sesiones[clases[clase.get()]]
            dia.set(next(nombre for nombre, pk in dias.items() if pk == grupo[0]["id_dia"]))
            salas = {f["id_espacio"] for f in grupo}
            aula.set(next((nombre for nombre, pk in aulas.items() if salas == {pk}), next(iter(aulas))))
            actualizar_horas()

        def guardar():
            try:
                version = versiones_por_etiqueta[selector.get()]["id_horario_maestro"]
                pk = clases[clase.get()]
                mover_bloque(contexto, version, pk, dias[dia.get()], bloques.get(bloque.get()),
                             aulas[aula.get()], origen=firma_sesion(sesiones[pk]))
                ventana.destroy()
                cargar(version)
                mostrar_guardado(padre)
            except (Error,ValueError) as error:
                informar_error(ventana if ventana.winfo_exists() else padre, error)
        clase.bind("<<ComboboxSelected>>", seleccionar)
        dia.bind("<<ComboboxSelected>>", actualizar_horas)
        guardar_btn = ttk.Button(cuerpo, text="Guardar ajuste", style="Primary.TButton", command=guardar)
        guardar_btn.pack(anchor="e")
        seleccionar()

    ajustar = ttk.Button(fila_version, text="Ajustar bloque", command=editar_bloque)
    boton = ttk.Button(fila_version, text="Cambiar estado", style="Primary.TButton", command=cambiar_estado)
    borrar = ttk.Button(fila_version, text="Eliminar horario", style="Danger.TButton", command=eliminar)
    borrar.pack(side="right")
    ajustar.pack(side="right", padx=6)
    boton.pack(side="right")
    selector.pack(side="left", fill="x", expand=True, padx=(0, 8))
    selector.bind("<<ComboboxSelected>>", cargar_version)
    tipo.bind("<<ComboboxSelected>>", cargar_filtro)
    elemento.bind("<<ComboboxSelected>>", render)
    cargar()
