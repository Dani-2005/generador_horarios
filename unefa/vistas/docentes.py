from tkinter import ttk
from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import dialogo, informar_error, llenar, opciones, tabla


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
    catalogo = DOCENTES

    def ver_habilitadas(pk, _cargar):
        try:
            oferta = oferta_docente(contexto, pk)
            filas = [f for f in oferta if f["habilitada"]]
        except Error as error:
            informar_error(padre, error)
            return
        nombre = f" · {oferta[0]['nombre_docente']}" if oferta else ""
        ventana, cuerpo = dialogo(padre, "Materias habilitadas" + nombre)
        if filas:
            filas.sort(key=lambda f: (f["nombre_carrera"], f["numero_semestre"], f["nombre_asignatura"]))
            marco, vista = tabla(cuerpo, (
                ("materia", "Materia", 320), ("codigo", "Código", 115),
                ("semestre", "Semestre", 100), ("carrera", "Carrera", 215),
            ), altura=min(10, len(filas)))
            marco.pack(fill="both", expand=True, pady=(0, 12))
            llenar(vista, ((f["id_materia"], (f["nombre_asignatura"], f["codigo_materia"],
                                             f["numero_semestre"], f["nombre_carrera"])) for f in filas))
        else:
            alcance = "" if contexto.usuario.administrador else " en tu carrera"
            ttk.Label(cuerpo, text=f"Este docente aún no tiene materias habilitadas{alcance}.").pack(pady=(0, 12))
        ttk.Button(cuerpo, text="Cerrar", command=ventana.destroy).pack(side="right")

    def habilitar(pk, cargar):
        if not pk:
            return
        try:
            oferta = oferta_docente(contexto, pk)
        except Error as error:
            informar_error(padre, error)
            return
        if not oferta:
            informar_error(padre, "No hay materias disponibles para habilitar. Revisa el pénsum de la carrera.")
            return
        ventana, cuerpo = dialogo(padre, "Habilitación por materia")

        def lista(etiqueta):
            ttk.Label(cuerpo, text=etiqueta).pack(anchor="w")
            combo = ttk.Combobox(cuerpo, state="readonly", width=55)
            combo.pack(fill="x", pady=(4, 10))
            return combo

        semestre = lista("Semestre")
        carrera = lista("Carrera")
        selector = lista("Materia de la carrera")
        estado = ttk.Label(cuerpo, style="Muted.TLabel")
        estado.pack(anchor="w", pady=(0, 10))
        numeros = set(range(1, 9)) | {f["numero_semestre"] for f in oferta if f["numero_semestre"]}
        semestres = opciones(semestre, ((n, f"{n}.º semestre") for n in sorted(numeros)))
        semestre.set("Selecciona un semestre")
        carreras, materias = {}, {}
        habilitadas = {f["id_materia"] for f in oferta if f["habilitada"]}

        def actualizar_botones(*_):
            materia = materias.get(selector.get())
            activa = materia in habilitadas
            agregar.state(["!disabled"] if materia is not None and not activa else ["disabled"])
            quitar.state(["!disabled"] if activa else ["disabled"])
            if materia is not None:
                estado.config(text="Materia habilitada para este docente." if activa else "Materia sin habilitar.")
            elif materias:
                estado.config(text="Selecciona una materia.")

        def cargar_materias(*_):
            numero = semestres.get(semestre.get())
            elegida = carreras.get(carrera.get())
            filas = [f for f in oferta if f["numero_semestre"] == numero and f["id_carrera"] == elegida
                     and f["id_materia"] is not None]
            materias.clear()
            materias.update(opciones(selector, ((f["id_materia"], f"{f['codigo_materia']} · {f['nombre_asignatura']}")
                                                for f in filas)))
            selector.configure(state="readonly" if materias else "disabled")
            selector.set("Selecciona una materia" if materias else "")
            if elegida is not None and not materias:
                estado.config(text="Esta carrera no tiene materias registradas en ese semestre.")
            actualizar_botones()

        def cargar_carreras(*_):
            numero = semestres.get(semestre.get())
            disponibles = {f["id_carrera"]: f["nombre_carrera"] for f in oferta
                           if numero is not None and f["numero_semestre"] == numero}
            previa = carreras.get(carrera.get())
            preferida = previa if previa in disponibles else contexto.carrera
            carreras.clear()
            carreras.update(opciones(carrera, disponibles.items(), preferida))
            carrera.configure(state="readonly" if carreras else "disabled")
            if numero is None:
                estado.config(text="Selecciona el semestre para ver las carreras disponibles.")
            elif not carreras:
                estado.config(text="No hay materias registradas para ese semestre.")
            cargar_materias()

        def guardar(habilitar_materia):
            materia = materias.get(selector.get())
            if materia is None:
                return
            try:
                guardar_habilitacion(contexto, pk, semestres[semestre.get()], carreras[carrera.get()],
                                     materia, habilitar_materia)
                ventana.destroy()
                cargar()
            except (Error, ValueError) as error:
                informar_error(ventana, error)

        agregar = ttk.Button(cuerpo, text="Habilitar", style="Primary.TButton", command=lambda: guardar(True))
        agregar.pack(side="left")
        quitar = ttk.Button(cuerpo, text="Quitar habilitación", style="Danger.TButton", command=lambda: guardar(False))
        quitar.pack(side="left", padx=8)
        semestre.bind("<<ComboboxSelected>>", cargar_carreras)
        carrera.bind("<<ComboboxSelected>>", cargar_materias)
        selector.bind("<<ComboboxSelected>>", actualizar_botones)
        cargar_carreras()

    acciones = (("Habilitar materia", habilitar), ("Materias habilitadas", ver_habilitadas))
    vista_catalogo(padre, contexto, catalogo, acciones, ajustes=ajustes)
