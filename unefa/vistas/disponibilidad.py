from tkinter import ttk

from mysql.connector import Error

from unefa.vistas.catalogos import pares
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo


def docentes_carrera(contexto):
    return pares(
        """SELECT id_docente, CONCAT_WS(' ', primer_nombre, primer_apellido, cedula)
           FROM docentes JOIN docentes_carreras USING (id_docente)
           WHERE id_carrera = %s ORDER BY primer_apellido, primer_nombre""", (contexto.carrera,),
    )


def vista_disponibilidad(padre, contexto):
    titulo(padre, "Disponibilidad", "Marca los bloques confirmados por el docente para este período.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    cabecera = ttk.Frame(padre)
    cabecera.pack(fill="x", pady=(0, 10))
    ttk.Label(cabecera, text="Docente").pack(side="left", padx=(0, 8))
    selector = ttk.Combobox(cabecera, width=25, state="readonly")
    selector.pack(side="left", fill="x", expand=True, padx=(0, 10))
    docentes = opciones(selector, docentes_carrera(contexto))
    marco, listado = tabla(padre, (("dia", "Día", 130), ("turno", "Franja", 140),
                                   ("bloque", "Bloque", 160), ("estado", "Disponibilidad", 170)))
    listado.configure(selectmode="extended")
    marco.pack(fill="both", expand=True)
    filas = {}

    def cargar(*_):
        docente = docentes.get(selector.get())
        datos = consultar(
            """SELECT d.id_dia, b.id_bloque, d.nombre_dia,
                      CASE t.nombre_turno WHEN 'Diurno' THEN 'Mañana' WHEN 'Vespertino' THEN 'Tarde'
                           ELSE t.nombre_turno END AS nombre_turno, b.hora_inicio, b.hora_fin,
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
        if docente is None:
            avisar_seleccion(selector, "un docente")
            return
        if not seleccion:
            avisar_seleccion(listado, "uno o varios bloques de horario")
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
            avisar_seleccion(selector, "un docente")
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
            else:
                avisar_seleccion(combo, "una sección")

        ttk.Button(cuerpo, text="Elegir materia", style="Primary.TButton", command=abrir).pack(anchor="e")

    if not docentes:
        ttk.Label(cabecera, text="Vincula docentes a esta carrera en Docentes.").pack(side="left")
    else:
        ttk.Button(cabecera, text="Disponible", command=lambda: marcar(1)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="No disponible", command=lambda: marcar(0)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="Asignar materia", command=asignar).pack(side="left", padx=4)
    selector.bind("<<ComboboxSelected>>", cargar)
    cargar()


def vista_carga(padre, contexto):
    titulo(padre, "Carga académica", "Define el máximo semanal de clases de cada docente en este período.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona una carrera y un período.").pack(anchor="w")
        return
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 12))
    ttk.Label(barra, text="Horas semanales").pack(side="left")
    horas = ttk.Entry(barra, width=6)
    horas.pack(side="left", padx=8)
    estado = ttk.Label(barra, style="Muted.TLabel")
    marco, listado = tabla(padre, (("docente", "Docente", 236), ("tipo", "Dedicación", 160),
                                  ("tope", "Máximo", 88), ("carga", "Carga", 80),
                                  ("disp", "Bloques disponibles", 160)))
    marco.pack(fill="both", expand=True)
    filas = {}

    def seleccionar(*_):
        if not listado.selection():
            return
        fila = filas[int(listado.selection()[0])]
        horas.delete(0, "end")
        horas.insert(0, fila["carga"])

    def cargar(preferido=None):
        datos = consultar(
            """SELECT d.id_docente, CONCAT_WS(' ', d.primer_nombre,d.primer_apellido,d.cedula) AS docente,
                      t.nombre AS tipo, t.horas_maximas AS tope,
                      LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,t.horas_maximas)) AS carga,
                      (SELECT COUNT(*) FROM disponibilidad_docentes dd WHERE dd.id_docente=d.id_docente
                       AND dd.id_periodo=%s AND dd.esta_disponible=1) AS disp
               FROM docentes d JOIN docentes_carreras dc USING(id_docente)
               JOIN tipos_dedicacion t USING(id_dedicacion)
               LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
               WHERE dc.id_carrera=%s ORDER BY d.primer_apellido,d.primer_nombre""",
            (contexto.periodo, contexto.periodo, contexto.carrera),
        )
        filas.clear()
        filas.update((fila["id_docente"], fila) for fila in datos)
        llenar(listado, ((pk, [f[k] for k in ("docente", "tipo", "tope", "carga", "disp")])
                         for pk, f in filas.items()))
        if filas:
            pk = preferido if preferido in filas else next(iter(filas))
            listado.selection_set(str(pk))
            listado.see(str(pk))
            seleccionar()
        else:
            horas.state(["disabled"])
            boton.state(["disabled"])
            estado.configure(text="Vincula docentes a la carrera para definir la carga.")

    def guardar_carga():
        if not listado.selection():
            avisar_seleccion(listado, "un docente")
            return
        docente = int(listado.selection()[0])
        try:
            if not horas.get().strip().isdecimal():
                raise ValueError("Indica las horas semanales con un número entero.")
            valor = int(horas.get())
            with transaccion() as cursor:
                cursor.execute("""SELECT t.horas_maximas FROM docentes d JOIN tipos_dedicacion t USING (id_dedicacion)
                                  JOIN docentes_carreras dc USING (id_docente)
                                  WHERE dc.id_carrera=%s AND d.id_docente=%s FOR UPDATE""",
                               (contexto.carrera, docente))
                fila = cursor.fetchone()
                if not fila or not 0 <= valor <= fila["horas_maximas"]:
                    raise ValueError("La carga debe estar dentro del máximo de dedicación.")
                cursor.execute("""INSERT INTO carga_lectiva_periodo (id_periodo,id_docente,horas_lectivas)
                                  VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE horas_lectivas=%s""",
                               (contexto.periodo, docente, valor, valor))
            cargar(docente)
            estado.configure(text="Carga guardada.")
        except (Error, ValueError) as error:
            informar_error(padre, error)

    boton = ttk.Button(barra, text="Guardar carga", style="Primary.TButton", command=guardar_carga)
    boton.pack(side="left")
    estado.pack(side="left", padx=12)
    listado.bind("<<TreeviewSelect>>", seleccionar)
    cargar()
