from tkinter import ttk

from mysql.connector import Error

from unefa.vistas.catalogos import pares
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import dialogo, informar_error, llenar, opciones, tabla


def docentes_carrera(contexto):
    return pares(
        """SELECT id_docente, CONCAT_WS(' ', primer_nombre, primer_apellido, cedula)
           FROM docentes JOIN docentes_carreras USING (id_docente)
           WHERE id_carrera = %s ORDER BY primer_apellido, primer_nombre""", (contexto.carrera,),
    )


def vista_disponibilidad(padre, contexto):
    ttk.Label(padre, text="Selecciona los bloques confirmados por el docente. Solo los marcados como disponibles entran en la generación.").pack(
        anchor="w", pady=(0, 10),
    )
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    cabecera = ttk.Frame(padre)
    cabecera.pack(fill="x", pady=(0, 10))
    ttk.Label(cabecera, text="Docente").pack(side="left", padx=(0, 8))
    selector = ttk.Combobox(cabecera, width=42, state="readonly")
    selector.pack(side="left", padx=(0, 10))
    docentes = opciones(selector, docentes_carrera(contexto))
    carga = ttk.Frame(padre)
    carga.pack(fill="x", pady=(0, 8))
    ttk.Label(carga, text="Máximo de horas de clase por semana").pack(side="left")
    horas = ttk.Entry(carga, width=5)
    horas.pack(side="left", padx=8)
    limite = ttk.Label(carga)
    limite.pack(side="left")

    def guardar_carga():
        try:
            valor = int(horas.get())
            with transaccion() as cursor:
                cursor.execute("""SELECT t.horas_maximas FROM docentes d JOIN tipos_dedicacion t USING (id_dedicacion)
                                  JOIN docentes_carreras dc USING (id_docente)
                                  WHERE dc.id_carrera=%s AND d.id_docente=%s FOR UPDATE""",
                               (contexto.carrera, docentes.get(selector.get())))
                fila = cursor.fetchone()
                if not fila or not 0 <= valor <= fila["horas_maximas"]:
                    raise ValueError("La carga debe estar dentro del máximo de dedicación.")
                cursor.execute("""INSERT INTO carga_lectiva_periodo (id_periodo,id_docente,horas_lectivas)
                                  VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE horas_lectivas=%s""",
                               (contexto.periodo, docentes[selector.get()], valor, valor))
            cargar()
        except (Error, ValueError) as error:
            informar_error(padre, error)

    if not contexto.usuario.administrador and docentes:
        ttk.Button(carga, text="Guardar carga", command=guardar_carga).pack(side="left", padx=8)
    marco, listado = tabla(padre, (("dia", "Día", 130), ("turno", "Turno", 140),
                                   ("bloque", "Bloque", 160), ("estado", "Disponibilidad", 170)))
    listado.configure(selectmode="extended")
    marco.pack(fill="both", expand=True)
    filas = {}

    def cargar(*_):
        docente = docentes.get(selector.get())
        if docente:
            info = consultar("""SELECT t.horas_maximas, cp.horas_lectivas FROM docentes d
                                JOIN tipos_dedicacion t USING (id_dedicacion)
                                LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
                                WHERE d.id_docente=%s""", (contexto.periodo, docente))[0]
            horas.state(["!disabled"])
            horas.delete(0, "end")
            horas.insert(0, info["horas_maximas"] if info["horas_lectivas"] is None else info["horas_lectivas"])
            if contexto.usuario.administrador:
                horas.state(["disabled"])
            limite.configure(text=f"Tope por dedicación: {info['horas_maximas']} h")
        datos = consultar(
            """SELECT d.id_dia, b.id_bloque, d.nombre_dia, t.nombre_turno, b.hora_inicio, b.hora_fin,
                      dd.esta_disponible
               FROM dias_semana d CROSS JOIN bloques_horas b JOIN turnos_academicos t USING (id_turno)
               LEFT JOIN disponibilidad_docentes dd ON dd.id_dia = d.id_dia AND dd.id_bloque = b.id_bloque
                   AND dd.id_docente = %s AND dd.id_periodo = %s
               ORDER BY d.id_dia, b.hora_inicio""", (docente, contexto.periodo),
        ) if docente else []
        filas.clear()
        filas.update((f"{f['id_dia']}/{f['id_bloque']}", f) for f in datos)
        estados = {None: "Sin registrar", 0: "No disponible", 1: "Disponible"}
        llenar(listado, ((pk, (f["nombre_dia"], f["nombre_turno"],
                              f"{f['hora_inicio']} – {f['hora_fin']}", estados[f["esta_disponible"]]))
                        for pk, f in filas.items()))

    def marcar(valor):
        docente = docentes.get(selector.get())
        seleccion = listado.selection()
        if docente is None or not seleccion:
            return
        try:
            with transaccion() as cursor:
                cursor.executemany(
                    """INSERT INTO disponibilidad_docentes
                       (id_periodo, id_docente, id_dia, id_bloque, esta_disponible)
                       VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE esta_disponible = %s""",
                    [(contexto.periodo, docente, filas[pk]["id_dia"], filas[pk]["id_bloque"], valor, valor)
                     for pk in seleccion],
                )
            cargar()
            listado.selection_set(seleccion)
        except Error as error:
            informar_error(padre, error)

    def asignar():
        docente = docentes.get(selector.get())
        if docente is None:
            return
        from unefa.vistas.secciones import asignaciones

        ventana, cuerpo = dialogo(padre, "Seleccionar sección")
        ttk.Label(cuerpo, text="Sección de la carrera").pack(anchor="w")
        combo = ttk.Combobox(cuerpo, state="readonly", width=34)
        combo.pack(fill="x", pady=8)
        secciones = opciones(combo, pares(
            """SELECT s.id_seccion, s.codigo_grupo FROM secciones s JOIN semestres n USING (id_semestre)
               JOIN estatus_secciones e USING (id_estatus_seccion)
               WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo'
               ORDER BY n.numero_semestre DESC, s.codigo_grupo""", (contexto.carrera, contexto.periodo),
        ))

        def abrir():
            pk = secciones.get(combo.get())
            if pk is not None:
                ventana.destroy()
                asignaciones(padre, contexto, pk, preferido=docente)

        ttk.Button(cuerpo, text="Elegir materia", style="Primary.TButton", command=abrir).pack(anchor="e")

    if not contexto.usuario.administrador:
        ttk.Button(cabecera, text="Disponible", command=lambda: marcar(1)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="No disponible", command=lambda: marcar(0)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="Asignar materia", command=asignar).pack(side="left", padx=4)
    selector.bind("<<ComboboxSelected>>", cargar)
    cargar()
