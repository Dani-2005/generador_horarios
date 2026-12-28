from tkinter import ttk
from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, pares, vista_catalogo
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
     Campo("aprobado_desarrollo_docente", "Aprobado por Desarrollo Docente", "bool")),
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


def vista_docentes(padre, contexto):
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
        vinculada = consultar("SELECT 1 FROM docentes_carreras WHERE id_docente = %s AND id_carrera = %s",
                              (pk, contexto.carrera))
        if not vinculada:
            informar_error(padre, ValueError("Vincula primero el docente a la carrera seleccionada."))
            return
        ventana, cuerpo = dialogo(padre, "Habilitación por materia")
        ttk.Label(cuerpo, text="Materia de la carrera").pack(anchor="w")
        selector = ttk.Combobox(cuerpo, state="readonly", width=55)
        selector.pack(fill="x", pady=6)
        ids = opciones(selector, pares(
            """SELECT m.id_materia, CONCAT(m.codigo_materia, ' · ', m.nombre_asignatura)
               FROM materias m JOIN semestres s ON m.id_semestre = s.id_semestre
               WHERE s.id_carrera = %s ORDER BY s.numero_semestre, m.nombre_asignatura""", (contexto.carrera,),
        ))

        def guardar(habilitar_materia):
            materia = ids.get(selector.get())
            if materia is None:
                return
            try:
                with transaccion() as cursor:
                    if habilitar_materia:
                        cursor.execute(
                            """INSERT INTO docentes_materias (id_docente, id_materia) VALUES (%s, %s)
                               ON DUPLICATE KEY UPDATE id_docente = docentes_materias.id_docente""",
                            (pk, materia),
                        )
                    else:
                        cursor.execute(
                            """SELECT 1 FROM materia_seccion WHERE id_docente = %s AND id_materia = %s
                               UNION ALL SELECT 1 FROM celdas_horario WHERE id_docente = %s AND id_materia = %s
                               LIMIT 1""", (pk, materia, pk, materia),
                        )
                        if cursor.fetchone():
                            raise ValueError("La habilitación está en uso en una asignación u horario.")
                        cursor.execute("DELETE FROM docentes_materias WHERE id_docente = %s AND id_materia = %s",
                                       (pk, materia))
                ventana.destroy()
                cargar()
            except (Error, ValueError) as error:
                informar_error(ventana, error)

        ttk.Button(cuerpo, text="Habilitar", style="Primary.TButton", command=lambda: guardar(True)).pack(side="left")
        ttk.Button(cuerpo, text="Quitar habilitación", command=lambda: guardar(False)).pack(side="left", padx=8)

    vista_catalogo(padre, contexto, catalogo, acciones)
