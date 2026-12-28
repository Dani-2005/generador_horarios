from tkinter import BooleanVar, messagebox, ttk

from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, SEMESTRES, pares, vista_catalogo
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import dialogo, informar_error, llenar, opciones, tabla
from unefa.vistas.planificacion import abrir_copia, seccion_del_periodo


SECCIONES = Catalogo(
    "Secciones", "secciones", "id_seccion",
    (Campo("codigo_grupo", "Código de grupo"), Campo("identificador", "Identificador"),
     Campo("id_semestre", "Semestre", fuente="semestre"),
     Campo("id_turno", "Turno", fuente="turno"),
     Campo("id_estatus_seccion", "Estatus", fuente="estatus_seccion"),
     Campo("id_espacio", "Espacio base", fuente="espacio", opcional=True)),
    (("codigo_grupo", "Grupo", 135), ("identificador", "Sección", 85),
     ("numero_semestre", "Semestre", 100), ("nombre_turno", "Turno", 120),
     ("codigo_aula", "Espacio base", 120), ("estatus", "Estatus", 92)),
    """SELECT s.*, n.numero_semestre, t.nombre_turno, e.estatus, a.codigo_aula
       FROM secciones s JOIN semestres n USING (id_semestre)
       JOIN turnos_academicos t USING (id_turno)
       JOIN estatus_secciones e USING (id_estatus_seccion)
       LEFT JOIN espacios a USING (id_espacio)
       WHERE n.id_carrera = %s AND s.id_periodo = %s ORDER BY n.numero_semestre DESC, s.identificador""",
    True, "SELECT 1 FROM celdas_horario WHERE id_seccion = %s LIMIT 1",
    por_periodo=True,
)


def vista_semestres(padre, contexto):
    def ver_secciones(semestre, _):
        if semestre is None or contexto.periodo is None:
            messagebox.showinfo("Secciones", "Selecciona un período y un semestre para ver sus secciones.", parent=padre)
            return
        try:
            filas = consultar(
                """SELECT n.numero_semestre, s.id_seccion, s.codigo_grupo, s.identificador,
                          t.nombre_turno, a.codigo_aula, e.estatus
                   FROM semestres n
                   LEFT JOIN secciones s ON s.id_semestre = n.id_semestre AND s.id_periodo = %s
                   LEFT JOIN turnos_academicos t USING (id_turno)
                   LEFT JOIN espacios a USING (id_espacio)
                   LEFT JOIN estatus_secciones e USING (id_estatus_seccion)
                   WHERE n.id_semestre = %s AND n.id_carrera = %s ORDER BY s.identificador""",
                (contexto.periodo, semestre, contexto.carrera),
            )
        except Error as error:
            informar_error(padre, error)
            return
        if not filas:
            messagebox.showinfo("Semestres", "El semestre ya no está disponible.", parent=padre)
            return
        ventana, cuerpo = dialogo(padre, f"Secciones del {filas[0]['numero_semestre']}.º semestre")
        if filas[0]["id_seccion"] is None:
            ttk.Label(cuerpo, text="Este semestre aún no tiene secciones en el período seleccionado.").pack()
        else:
            columnas = tuple(col for col in SECCIONES.columnas if col[0] != "numero_semestre")
            marco, listado = tabla(cuerpo, columnas, altura=7)
            marco.pack(fill="both", expand=True)
            llenar(listado, ((f["id_seccion"], [f[k] for k, _, _ in columnas]) for f in filas))
        ttk.Button(cuerpo, text="Cerrar", command=ventana.destroy).pack(anchor="e", pady=(10, 0))

    vista_catalogo(padre, contexto, SEMESTRES, (("Ver secciones", ver_secciones),))


def vista_secciones(padre, contexto):
    acciones = () if contexto.usuario.administrador else (
        ("Materias y docentes", lambda pk, _: asignaciones(padre, contexto, pk) if pk else None),
        ("Copiar período", lambda _, recargar: abrir_copia(padre, contexto, recargar)),
    )
    vista_catalogo(padre, contexto, SECCIONES, acciones, mostrar_titulo=False)


def asignaciones(padre, contexto, seccion, preferido=None, al_guardar=None):
    if contexto.usuario.administrador:
        return
    try:
        with transaccion() as cursor:
            semestre = seccion_del_periodo(cursor, contexto, seccion)
    except (Error, ValueError) as error:
        informar_error(padre, error)
        return
    ventana, cuerpo = dialogo(padre, "Materias y docentes de la sección")
    ttk.Label(cuerpo, text="Selecciona una materia del semestre y su docente preferido.").pack(anchor="w")
    marco, listado = tabla(cuerpo, (("materia", "Asignatura", 270), ("docente", "Docente", 230)), 8)
    marco.pack(fill="both", expand=True, pady=8)
    controles = ttk.Frame(cuerpo)
    controles.pack(fill="x", pady=5)
    cb_materia = ttk.Combobox(controles, state="readonly", width=35)
    cb_materia.pack(side="left", padx=(0, 6))
    cb_docente = ttk.Combobox(controles, state="readonly", width=30)
    cb_docente.pack(side="left")
    compartida = BooleanVar(value=False)
    ttk.Checkbutton(cuerpo, text="Permitir que varios docentes compartan esta materia en esta sección",
                    variable=compartida).pack(anchor="w", pady=5)
    docentes = {}
    materias = opciones(cb_materia, pares(
        """SELECT id_materia, CONCAT(codigo_materia, ' · ', nombre_asignatura)
           FROM materias WHERE id_semestre = %s ORDER BY nombre_asignatura""", (semestre,),
    ))
    seleccionadas = {}

    def cargar():
        filas = consultar(
            """SELECT ms.id_ms, ms.id_materia, ms.id_docente, cm.id_ms IS NOT NULL AS compartida, m.nombre_asignatura,
                      CONCAT_WS(' ', d.primer_nombre, d.primer_apellido) AS docente
               FROM materia_seccion ms JOIN materias m USING (id_materia)
               LEFT JOIN docencia_compartida cm USING (id_ms)
               LEFT JOIN docentes d USING (id_docente)
               WHERE ms.id_seccion = %s ORDER BY m.nombre_asignatura""", (seccion,),
        )
        seleccionadas.clear()
        seleccionadas.update((fila["id_ms"], fila) for fila in filas)
        llenar(listado, ((f["id_ms"], (f["nombre_asignatura"], f["docente"])) for f in filas))

    def cargar_docentes(valor=None):
        actual = next((f for f in seleccionadas.values() if f["id_materia"] == materias.get(cb_materia.get())), {})
        compartida.set(bool(actual.get("compartida")))
        if valor is None:
            valor = actual.get("id_docente")
        docentes.clear()
        docentes.update(opciones(cb_docente, pares(
            """SELECT d.id_docente, CONCAT_WS(' ', d.primer_nombre, d.primer_apellido, d.cedula)
               FROM docentes d JOIN docentes_materias dm USING (id_docente)
               JOIN docentes_carreras dc USING (id_docente)
               JOIN estatus_docentes ed USING (id_estatus_docente)
               WHERE dc.id_carrera = %s AND dm.id_materia = %s AND ed.estatus = 'Activo'
                 AND d.aprobado_desarrollo_docente = 1
               ORDER BY d.primer_apellido, d.primer_nombre""",
            (contexto.carrera, materias.get(cb_materia.get())),
        ), valor, "Sin preferencia"))

    def seleccionar(_):
        elegida = listado.selection()
        if elegida:
            fila = seleccionadas[int(elegida[0])]
            cb_materia.set(next((etiqueta for etiqueta, pk in materias.items()
                                 if pk == fila["id_materia"]), ""))
            cargar_docentes(fila["id_docente"])

    def guardar():
        materia = materias.get(cb_materia.get())
        if materia is None:
            return
        try:
            docente = docentes.get(cb_docente.get())
            with transaccion() as cursor:
                actual = seccion_del_periodo(cursor, contexto, seccion)
                cursor.execute("SELECT 1 FROM materias WHERE id_materia = %s AND id_semestre = %s", (materia, actual))
                if not cursor.fetchone():
                    raise ValueError("La materia ya no pertenece al semestre de la sección.")
                if docente is not None:
                    cursor.execute(
                        """SELECT 1 FROM docentes d JOIN docentes_materias dm USING (id_docente)
                           JOIN docentes_carreras dc USING (id_docente)
                           JOIN estatus_docentes e USING (id_estatus_docente)
                           WHERE d.id_docente = %s AND dm.id_materia = %s AND dc.id_carrera = %s
                             AND e.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1""",
                        (docente, materia, contexto.carrera),
                    )
                    if not cursor.fetchone():
                        raise ValueError("El docente ya no está habilitado para esta materia y carrera.")
                cursor.execute(
                    """INSERT INTO materia_seccion (id_seccion, id_materia, id_docente)
                       VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE id_docente = %s""",
                    (seccion, materia, docente, docente),
                )
                if compartida.get():
                    cursor.execute("""INSERT INTO docencia_compartida (id_ms)
                                   SELECT id_ms FROM materia_seccion WHERE id_seccion=%s AND id_materia=%s
                                   ON DUPLICATE KEY UPDATE id_ms=docencia_compartida.id_ms""", (seccion, materia))
                else:
                    cursor.execute("""DELETE cm FROM docencia_compartida cm JOIN materia_seccion ms USING(id_ms)
                                   WHERE ms.id_seccion=%s AND ms.id_materia=%s""", (seccion, materia))
            cargar()
            if al_guardar:
                al_guardar()
        except (Error, ValueError) as error:
            informar_error(ventana, error)

    def cargar_pensum():
        try:
            with transaccion() as cursor:
                seccion_del_periodo(cursor, contexto, seccion)
                cursor.execute(
                    """INSERT INTO materia_seccion (id_seccion, id_materia)
                       SELECT s.id_seccion, m.id_materia FROM secciones s JOIN materias m USING (id_semestre)
                       LEFT JOIN materia_seccion ms ON ms.id_seccion = s.id_seccion AND ms.id_materia = m.id_materia
                       WHERE s.id_seccion = %s AND ms.id_ms IS NULL""", (seccion,),
                )
            cargar()
            if al_guardar:
                al_guardar()
        except (Error, ValueError) as error:
            informar_error(ventana, error)

    listado.bind("<<TreeviewSelect>>", seleccionar)
    cb_materia.bind("<<ComboboxSelected>>", lambda _: cargar_docentes(preferido))
    botones = ttk.Frame(cuerpo)
    botones.pack(fill="x", pady=6)
    ttk.Button(botones, text="Cargar materias del semestre", command=cargar_pensum).pack(side="left")
    ttk.Button(botones, text="Guardar asignación", style="Primary.TButton", command=guardar).pack(side="right")
    cargar()
    cargar_docentes(preferido)
