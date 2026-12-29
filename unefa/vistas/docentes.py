from tkinter import ttk
from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import dialogo, informar_error, opciones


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
     ("dedicacion", "Dedicación", 145), ("aprobacion", "Aprobado", 86), ("estatus", "Estatus", 86)),
    """SELECT d.*, CONCAT_WS(' ', primer_nombre, segundo_nombre, primer_apellido, segundo_apellido)
       AS nombre_completo, t.nombre AS dedicacion, e.estatus,
       IF(aprobado_desarrollo_docente = 1, 'Sí', 'No') AS aprobacion
       FROM docentes d
       LEFT JOIN docentes_carreras dc ON dc.id_docente = d.id_docente AND dc.id_carrera = %s
       JOIN tipos_dedicacion t ON t.id_dedicacion = d.id_dedicacion
       JOIN estatus_docentes e ON e.id_estatus_docente = d.id_estatus_docente
       ORDER BY dc.id_carrera IS NULL, d.primer_apellido, d.primer_nombre""",
    True, "SELECT 1 FROM celdas_horario WHERE id_docente = %s LIMIT 1",
)


def oferta_docente(contexto, docente):
    """Carga las opciones una vez para que los filtros se apliquen de inmediato."""
    sql = """SELECT c.id_carrera, c.nombre_carrera, s.numero_semestre,
                    m.id_materia, m.codigo_materia, m.nombre_asignatura,
                    dm.id_materia IS NOT NULL AS habilitada
             FROM docentes_carreras dc JOIN carreras c USING (id_carrera)
             LEFT JOIN semestres s USING (id_carrera)
             LEFT JOIN materias m USING (id_semestre)
             LEFT JOIN docentes_materias dm ON dm.id_docente=dc.id_docente AND dm.id_materia=m.id_materia
             WHERE dc.id_docente=%s"""
    args = (docente,)
    if not contexto.usuario.administrador:
        sql += " AND dc.id_carrera=%s"
        args += (contexto.carrera,)
    return consultar(sql + " ORDER BY c.nombre_carrera, m.nombre_asignatura", args)


def guardar_habilitacion(contexto, docente, semestre, carrera, materia, habilitar):
    if not contexto.usuario.administrador and carrera != contexto.carrera:
        raise ValueError("Solo puedes gestionar materias de tu carrera.")
    with transaccion() as cursor:
        cursor.execute(
            """SELECT 1 FROM docentes_carreras dc JOIN semestres s USING (id_carrera)
               JOIN materias m USING (id_semestre)
               WHERE dc.id_docente=%s AND dc.id_carrera=%s AND s.numero_semestre=%s AND m.id_materia=%s
               FOR SHARE""", (docente, carrera, semestre, materia),
        )
        if not cursor.fetchone():
            raise ValueError("Revisa la vinculación del docente, el semestre y la materia seleccionada.")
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
    if not contexto.usuario.administrador:
        from dataclasses import replace
        catalogo = replace(DOCENTES, consulta=DOCENTES.consulta.replace(
            "ORDER BY dc.id_carrera IS NULL,", "WHERE dc.id_carrera IS NOT NULL ORDER BY",
        ))
    if contexto.usuario.administrador:
        acciones = (("Vincular a carrera", lambda pk, cargar: vincular(pk, cargar)),
                    ("Habilitar materia", lambda pk, cargar: habilitar(pk, cargar)))
    else:
        acciones = (("Habilitar materia", lambda pk, cargar: habilitar(pk, cargar)),)

    def vincular(pk, cargar):
        if not pk:
            return
        try:
            with transaccion() as cursor:
                cursor.execute("SELECT 1 FROM docentes_carreras WHERE id_docente = %s AND id_carrera = %s",
                               (pk, contexto.carrera))
                if not cursor.fetchone():
                    cursor.execute("INSERT INTO docentes_carreras (id_docente, id_carrera) VALUES (%s, %s)",
                                   (pk, contexto.carrera))
            cargar()
        except Error as error:
            informar_error(padre, error)

    def habilitar(pk, cargar):
        if not pk:
            return
        try:
            oferta = oferta_docente(contexto, pk)
        except Error as error:
            informar_error(padre, error)
            return
        if not oferta:
            informar_error(padre, "Vincula primero el docente a una carrera.")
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
                estado.config(text="Selecciona el semestre para ver las carreras del docente.")
            elif not carreras:
                estado.config(text="El docente no tiene carreras vinculadas con ese semestre.")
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
        quitar = ttk.Button(cuerpo, text="Quitar habilitación", command=lambda: guardar(False))
        quitar.pack(side="left", padx=8)
        semestre.bind("<<ComboboxSelected>>", cargar_carreras)
        carrera.bind("<<ComboboxSelected>>", cargar_materias)
        selector.bind("<<ComboboxSelected>>", actualizar_botones)
        cargar_carreras()

    vista_catalogo(padre, contexto, catalogo, acciones, ajustes=ajustes)
