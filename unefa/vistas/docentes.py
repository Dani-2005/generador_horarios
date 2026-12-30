from tkinter import ttk
from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import confirmar_accion, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla


DOCENTES = Catalogo(
    "Docentes", "docentes", "id_docente",
    (Campo("cedula", "Cédula"), Campo("primer_nombre", "Primer nombre"),
     Campo("segundo_nombre", "Segundo nombre", opcional=True),
     Campo("primer_apellido", "Primer apellido"),
     Campo("segundo_apellido", "Segundo apellido", opcional=True),
     Campo("telefono", "Teléfono (0000-0000000)"), Campo("email", "Correo"),
     Campo("id_dedicacion", "Dedicación", fuente="dedicacion"),
     Campo("id_estatus_docente", "Estatus", fuente="estatus_docente"),
     Campo("aprobado_desarrollo_docente", "Aprobado por Desarrollo Docente", "bool"),
     Campo("requiere_planta_baja", "Requiere clases en planta baja", "bool")),
    (("cedula", "Cédula", 100), ("nombre_completo", "Docente", 225),
     ("dedicacion", "Dedicación", 235), ("aprobacion", "Aprobado", 86), ("estatus", "Estatus", 86)),
    """SELECT d.*, CONCAT_WS(' ', primer_nombre, segundo_nombre, primer_apellido, segundo_apellido)
       AS nombre_completo, IF(t.nombre='Tiempo variable','Tiempo variable · Por hora',
                           CONCAT('Planta · ',t.nombre)) AS dedicacion, e.estatus,
       IF(aprobado_desarrollo_docente = 1, 'Sí', 'No') AS aprobacion
       FROM docentes d
       JOIN tipos_dedicacion t ON t.id_dedicacion = d.id_dedicacion
       JOIN estatus_docentes e ON e.id_estatus_docente = d.id_estatus_docente
       ORDER BY d.primer_apellido, d.primer_nombre""",
    False, "SELECT 1 FROM celdas_horario WHERE id_docente = %s LIMIT 1",
)


def oferta_docente(contexto, docente):
    """Carga las opciones una vez para que los filtros se apliquen de inmediato."""
    sql = """SELECT c.id_carrera, c.nombre_carrera, s.numero_semestre,
                    m.id_materia, m.codigo_materia, m.nombre_asignatura,
                    CONCAT_WS(' ', d.primer_nombre, d.primer_apellido) AS nombre_docente,
                    dm.id_materia IS NOT NULL AS habilitada
             FROM carreras c JOIN semestres s USING (id_carrera)
             JOIN materias m USING (id_semestre)
             JOIN docentes d ON d.id_docente=%s
             LEFT JOIN docentes_materias dm ON dm.id_docente=d.id_docente AND dm.id_materia=m.id_materia"""
    args = (docente,)
    if not contexto.usuario.administrador:
        sql += " WHERE c.id_carrera=%s"
        args += (contexto.carrera,)
    return consultar(sql + " ORDER BY c.nombre_carrera, m.nombre_asignatura", args)


def guardar_habilitacion(contexto, docente, semestre, carrera, materia, habilitar):
    if not contexto.usuario.administrador and carrera != contexto.carrera:
        raise ValueError("Solo puedes gestionar materias de tu carrera.")
    with transaccion() as cursor:
        sql = """SELECT 1 FROM docentes d CROSS JOIN semestres s
                 JOIN materias m ON m.id_semestre=s.id_semestre
                 WHERE d.id_docente=%s AND s.id_carrera=%s AND s.numero_semestre=%s AND m.id_materia=%s"""
        cursor.execute(sql + " FOR SHARE", (docente, carrera, semestre, materia))
        if not cursor.fetchone():
            raise ValueError("Revisa el docente, la carrera, el semestre y la materia seleccionada.")
        if habilitar:
            cursor.execute(
                """INSERT INTO docentes_materias (id_docente, id_materia) VALUES (%s, %s)
                   ON DUPLICATE KEY UPDATE id_docente = docentes_materias.id_docente""",
                (docente, materia),
            )
        else:
            cursor.execute(
                """SELECT 1 FROM materia_seccion WHERE id_docente = %s AND id_materia = %s
                   UNION ALL SELECT 1 FROM celdas_horario WHERE id_docente = %s AND id_materia = %s
                   LIMIT 1""", (docente, materia, docente, materia),
            )
            if cursor.fetchone():
                raise ValueError("La habilitación está en uso en una asignación u horario.")
            cursor.execute("DELETE FROM docentes_materias WHERE id_docente = %s AND id_materia = %s",
                           (docente, materia))


def vista_docentes(padre, contexto, ajustes=None):
    def gestionar(pk, _cargar):
        try:
            oferta = oferta_docente(contexto, pk)
        except Error as error:
            informar_error(padre, error)
            return
        if not oferta:
            informar_error(padre, "No hay materias disponibles. Revisa el pénsum de la carrera.")
            return

        nombre = oferta[0]["nombre_docente"]
        ventana, cuerpo = dialogo(padre, f"Gestionar materias · {nombre}")
        por_id = {f["id_materia"]: f for f in oferta}
        resumen = ttk.Label(cuerpo)
        resumen.pack(anchor="w", pady=(0, 6))
        marco, vista = tabla(cuerpo, (
            ("materia", "Materia", 320), ("codigo", "Código", 115),
            ("semestre", "Semestre", 100), ("carrera", "Carrera", 215),
        ), altura=5)
        marco.pack(fill="both", expand=True)
        acciones = ttk.Frame(cuerpo)
        acciones.pack(fill="x", pady=(6, 10))
        ttk.Separator(cuerpo).pack(fill="x", pady=(0, 10))

        filtros = ttk.Frame(cuerpo)
        filtros.pack(fill="x")
        filtros.columnconfigure(1, weight=1)

        def lista(etiqueta, columna, ancho):
            ttk.Label(filtros, text=etiqueta).grid(row=0, column=columna, sticky="w")
            combo = ttk.Combobox(filtros, state="readonly", width=ancho)
            combo.grid(row=1, column=columna, sticky="ew", padx=(0, 10), pady=4)
            return combo

        semestre = lista("Semestre", 0, 22)
        carrera = lista("Carrera", 1, 30)
        ttk.Label(cuerpo, text="Materia por habilitar").pack(anchor="w", pady=(5, 0))
        fila = ttk.Frame(cuerpo)
        fila.pack(fill="x")
        selector = ttk.Combobox(fila, state="readonly", width=40)
        selector.pack(side="left", fill="x", expand=True, padx=(0, 10))
        estado = ttk.Label(cuerpo, style="Muted.TLabel")
        estado.pack(anchor="w", pady=(6, 0))
        numeros = set(range(1, 9)) | {f["numero_semestre"] for f in oferta}
        semestres = opciones(semestre, ((n, f"{n}.º semestre") for n in sorted(numeros)))
        semestre.set("Selecciona un semestre")
        carreras, materias = {}, {}

        def mostrar():
            filas = sorted((f for f in oferta if f["habilitada"]),
                           key=lambda f: (f["nombre_carrera"], f["numero_semestre"], f["nombre_asignatura"]))
            resumen.configure(text=f"Materias habilitadas ({len(filas)})" if filas else
                              "Todavía no hay materias habilitadas. Elige una abajo para comenzar.")
            llenar(vista, ((f["id_materia"], (f["nombre_asignatura"], f["codigo_materia"],
                                             f["numero_semestre"], f["nombre_carrera"])) for f in filas))

        def cargar_materias(*_):
            numero = semestres.get(semestre.get())
            elegida = carreras.get(carrera.get())
            filas = [f for f in oferta if f["numero_semestre"] == numero and f["id_carrera"] == elegida
                     and not f["habilitada"]]
            materias.clear()
            materias.update(opciones(selector, ((f["id_materia"], f"{f['codigo_materia']} · {f['nombre_asignatura']}")
                                                for f in filas)))
            selector.configure(state="readonly" if materias else "disabled")
            selector.set("Selecciona una materia" if materias else "")
            agregar.state(["disabled"])
            if numero is None:
                estado.configure(text="Selecciona el semestre para ver las carreras disponibles.")
            elif elegida is None:
                estado.configure(text="No hay materias registradas para ese semestre.")
            elif not materias:
                estado.configure(text="Todas las materias de este semestre y carrera ya están habilitadas.")
            else:
                estado.configure(text="Elige una materia y pulsa Habilitar.")

        def cargar_carreras(*_):
            numero = semestres.get(semestre.get())
            disponibles = {f["id_carrera"]: f["nombre_carrera"] for f in oferta
                           if numero is not None and f["numero_semestre"] == numero}
            previa = carreras.get(carrera.get())
            preferida = previa if previa in disponibles else contexto.carrera
            carreras.clear()
            carreras.update(opciones(carrera, disponibles.items(), preferida))
            carrera.configure(state="readonly" if carreras else "disabled")
            cargar_materias()

        def guardar(habilitar):
            if habilitar:
                materia = materias.get(selector.get())
                if materia is None:
                    return
            else:
                if not vista.selection():
                    avisar_seleccion(vista, "una materia habilitada")
                    return
                materia = int(vista.selection()[0])
            f = por_id[materia]
            if not habilitar and not confirmar_accion(
                "Quitar habilitación", f"¿Quitar la habilitación de {nombre} para {f['nombre_asignatura']} "
                f"en {f['nombre_carrera']}?", parent=ventana,
            ):
                return
            try:
                guardar_habilitacion(contexto, pk, f["numero_semestre"], f["id_carrera"], materia, habilitar)
            except (Error, ValueError) as error:
                informar_error(ventana, error)
                return
            f["habilitada"] = habilitar
            mostrar()
            cargar_materias()
            if habilitar:
                vista.selection_set(str(materia))
                vista.see(str(materia))
            mostrar_guardado(ventana, mensaje="Materia habilitada." if habilitar else "Habilitación retirada.")

        ttk.Button(acciones, text="Quitar habilitación", style="Danger.TButton",
                   command=lambda: guardar(False)).pack(side="left")
        ttk.Button(acciones, text="Cerrar", command=ventana.destroy).pack(side="right")
        agregar = ttk.Button(fila, text="Habilitar", style="Primary.TButton", command=lambda: guardar(True))
        agregar.pack(side="right")
        semestre.bind("<<ComboboxSelected>>", cargar_carreras)
        carrera.bind("<<ComboboxSelected>>", cargar_materias)
        selector.bind("<<ComboboxSelected>>", lambda _: agregar.state(["!disabled"]))
        mostrar()
        cargar_carreras()

    vista_catalogo(padre, contexto, DOCENTES, (("Gestionar materias", gestionar),), ajustes=ajustes)
