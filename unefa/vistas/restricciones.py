"""Restricciones de recursos que se pueden traducir a CP-SAT."""

import json
from tkinter import messagebox, ttk

from mysql.connector import Error

from unefa.vistas.catalogos import pares
from unefa.conexion import escribir
from unefa.vistas.disponibilidad import docentes_carrera
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo


def listar_restricciones(contexto, cursor=None):
    from unefa.vigencias import filas
    return filas(cursor,
        """SELECT * FROM restricciones_manuales
           WHERE (id_carrera = %s OR id_carrera IS NULL) AND (id_periodo = %s OR id_periodo IS NULL)
           ORDER BY id_restriccion""", (contexto.carrera, contexto.periodo),
    )


def reglas_modelo(contexto, cursor=None):
    reglas = []
    for fila in listar_restricciones(contexto, cursor):
        try:
            contenido = json.loads(fila["descripcion"])
        except (ValueError, TypeError):
            contenido = None
        valida = isinstance(contenido, dict) and contenido.get("tipo") == "bloqueo"
        recursos = [fila["id_docente_implicado"], fila["id_espacio_implicado"]]
        if not valida or sum(recurso is not None for recurso in recursos) != 1:
            raise ValueError(f"La restricción #{fila['id_restriccion']} debe registrarse como bloqueo de recurso.")
        reglas.append({"tipo_restriccion": fila["tipo_restriccion"], "id_docente": recursos[0],
                       "id_espacio": recursos[1], "dia": contenido.get("dia"), "bloque": contenido.get("bloque")})
    return reglas


def vista_restricciones(padre, contexto):
    titulo(padre, "Restricciones", "Configura bloqueos y preferencias para docentes o espacios en este período.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona una carrera y un período.").pack(anchor="w")
        return
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 10))
    docentes = docentes_carrera(contexto)
    aulas = pares("SELECT id_espacio, CONCAT(codigo_aula, ' · ', nombre_ubicacion) FROM espacios ORDER BY codigo_aula")
    dias = pares("SELECT id_dia, nombre_dia FROM dias_semana ORDER BY id_dia")
    bloques = pares(
        """SELECT b.id_bloque, CONCAT(CASE t.nombre_turno WHEN 'Diurno' THEN 'Mañana'
                      WHEN 'Vespertino' THEN 'Tarde' ELSE t.nombre_turno END, ' · ', TIME_FORMAT(b.hora_inicio, '%H:%i'))
           FROM bloques_horas b JOIN turnos_academicos t USING (id_turno) ORDER BY b.hora_inicio""",
    )
    marco, vista = tabla(padre, (("tipo", "Tipo", 84), ("alcance", "Alcance", 105), ("recurso", "Recurso", 205),
                                 ("dia", "Día", 90), ("bloque", "Bloque", 125), ("motivo", "Motivo", 170)))
    marco.pack(fill="both", expand=True)
    filas = {}

    def cargar():
        filas.clear()
        filas.update((f["id_restriccion"], f) for f in listar_restricciones(contexto))
        valores = []
        for pk, f in filas.items():
            try:
                datos = json.loads(f["descripcion"])
            except (ValueError, TypeError):
                datos = None
            if not isinstance(datos, dict):
                datos = {"motivo": f["descripcion"]}
            recurso = dict(docentes).get(f["id_docente_implicado"]) or dict(aulas).get(f["id_espacio_implicado"])
            alcance = "Este período" if f["id_periodo"] else "Compartida"
            valores.append((pk, (f["tipo_restriccion"], alcance, recurso or "Sin recurso válido",
                                dict(dias).get(datos.get("dia"), "Todos"),
                                dict(bloques).get(datos.get("bloque"), "Todos"), datos.get("motivo", ""))))
        llenar(vista, valores)

    def nuevo():
        ventana, cuerpo = dialogo(padre, "Nuevo bloqueo")
        configuracion = (
            ("Tipo", [("Dura", "Dura"), ("Blanda", "Blanda")], None),
            ("Recurso", [(("docente", pk), f"Docente · {n}") for pk, n in docentes]
             + [(("aula", pk), f"Espacio · {n}") for pk, n in aulas], None),
            ("Día", dias, "Todos"), ("Bloque", bloques, "Todos"),
        )
        campos = []
        for etiqueta, valores, vacio in configuracion:
            ttk.Label(cuerpo, text=etiqueta).pack(anchor="w")
            cb = ttk.Combobox(cuerpo, state="readonly", width=48)
            cb.pack(fill="x", pady=(3, 8))
            campos.append((cb, opciones(cb, valores, vacio=vacio)))
        ttk.Label(cuerpo, text="Motivo").pack(anchor="w")
        motivo = ttk.Entry(cuerpo)
        motivo.pack(fill="x", pady=(3, 8))

        def guardar():
            tipo, recurso, dia, bloque = (ids.get(cb.get()) for cb, ids in campos)
            if not recurso:
                informar_error(ventana, ValueError("Selecciona un recurso."))
                return
            clase, pk = recurso
            datos = json.dumps({"tipo": "bloqueo", "dia": dia, "bloque": bloque,
                                "motivo": motivo.get().strip()}, ensure_ascii=False)
            try:
                escribir(
                    """INSERT INTO restricciones_manuales
                       (id_carrera, id_periodo, tipo_restriccion, descripcion, id_docente_implicado, id_espacio_implicado)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (contexto.carrera, contexto.periodo, tipo, datos, pk if clase == "docente" else None,
                     pk if clase == "aula" else None),
                )
                ventana.destroy()
                cargar()
            except Error as error:
                informar_error(ventana, error)

        ttk.Button(cuerpo, text="Guardar", style="Primary.TButton", command=guardar).pack(anchor="e")

    def eliminar():
        seleccion = vista.selection()
        if not seleccion:
            avisar_seleccion(vista, "una restricción")
            return
        pk = int(seleccion[0])
        if filas[pk]["id_carrera"] != contexto.carrera or filas[pk]["id_periodo"] != contexto.periodo:
            informar_error(padre, ValueError("La restricción es compartida y se conserva en otros períodos o carreras."))
            return
        if messagebox.askyesno("Eliminar bloqueo", "¿Eliminar el bloqueo seleccionado?", parent=padre):
            try:
                escribir("""DELETE FROM restricciones_manuales
                            WHERE id_restriccion = %s AND id_carrera = %s AND id_periodo = %s""",
                         (pk, contexto.carrera, contexto.periodo))
                cargar()
            except Error as error:
                informar_error(padre, error)

    ttk.Button(barra, text="Nuevo bloqueo", style="Primary.TButton", command=nuevo).pack(side="left", padx=(0, 8))
    ttk.Button(barra, text="Eliminar", command=eliminar).pack(side="left")
    cargar()
