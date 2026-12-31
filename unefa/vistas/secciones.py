from collections import defaultdict
from tkinter import Listbox, StringVar, ttk

from mysql.connector import Error

from unefa.asignacion_aulas import ASIGNADOS, exigir_espacio
from unefa.vistas.catalogos import Campo, Catalogo, SEMESTRES, pares, vista_catalogo
from unefa.conexion import consultar, transaccion
from unefa.distribucion import es_defensa, es_matematica, leer_reparto
from unefa.secciones import (aplicar_sugerencias, codigos_secciones, crear_secciones,
                             periodos_anteriores, sugerencias_aulas)
from unefa.vistas.interfaz import advertir, mostrar_guardado
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.planificacion import abrir_copia, seccion_del_periodo


SECCIONES = Catalogo(
    "Secciones", "secciones", "id_seccion",
    (Campo("id_estatus_seccion", "Estatus", fuente="estatus_seccion"),
     Campo("id_espacio", "Espacio base", fuente="espacio", opcional=True)),
    (("codigo_grupo", "Grupo", 135), ("identificador", "Sección", 85),
     ("numero_semestre", "Semestre", 100), ("nombre_turno", "Turno", 120),
     ("codigo_aula", "Espacio base", 120), ("estatus", "Estatus", 92)),
    """SELECT s.*, n.numero_semestre, t.nombre_turno, e.estatus,
              CONCAT(a.nombre_ubicacion, ' · ', a.codigo_aula) AS codigo_aula
       FROM secciones s JOIN semestres n USING (id_semestre)
       JOIN turnos_academicos t USING (id_turno)
       JOIN estatus_secciones e USING (id_estatus_seccion)
       LEFT JOIN espacios a USING (id_espacio)
       WHERE n.id_carrera = %s AND s.id_periodo = %s
       ORDER BY n.numero_semestre, LENGTH(s.identificador), s.identificador""",
    True, "SELECT 1 FROM celdas_horario WHERE id_seccion = %s LIMIT 1",
    por_periodo=True,
)


def nuevas_secciones(padre, contexto, recargar):
    try:
        filas = consultar(
            """SELECT n.id_semestre, n.numero_semestre, c.codigo_carrera, c.nombre_carrera,
                      p.nombre_periodo, s.identificador
               FROM semestres n JOIN carreras c USING (id_carrera)
               JOIN periodos_academicos p ON p.id_periodo=%s
               LEFT JOIN secciones s ON s.id_semestre=n.id_semestre AND s.id_periodo=p.id_periodo
               WHERE n.id_carrera=%s ORDER BY n.numero_semestre""",
            (contexto.periodo, contexto.carrera),
        )
        if not filas:
            raise ValueError("Comprueba el período y registra los semestres de la carrera.")
    except (Error, ValueError) as error:
        informar_error(padre, error)
        return
    datos = filas[0]
    semestres = {f["id_semestre"]: f["numero_semestre"] for f in filas}
    existentes = defaultdict(list)
    for fila in filas:
        if fila["identificador"]:
            existentes[fila["id_semestre"]].append(fila["identificador"])

    ventana, cuerpo = dialogo(padre, "Crear secciones")
    ttk.Label(cuerpo, text=f"{datos['nombre_carrera']} · {datos['nombre_periodo']}").pack(anchor="w")
    ttk.Label(cuerpo, text="Regular (S) · Diurno (D) · Mañana y tarde",
              style="Muted.TLabel").pack(anchor="w", pady=(2, 14))
    campos = ttk.Frame(cuerpo)
    campos.pack(fill="x")
    ttk.Label(campos, text="Semestre").grid(row=0, column=0, sticky="w")
    ttk.Label(campos, text="Cantidad a crear").grid(row=0, column=1, sticky="w")
    combo = ttk.Combobox(campos, state="readonly", width=23)
    combo.grid(row=1, column=0, padx=(0, 12), pady=4)
    ids = opciones(combo, [(pk, f"{numero}.º semestre") for pk, numero in semestres.items()])
    cantidad = StringVar(value="1")
    ttk.Spinbox(campos, from_=1, to=9999, width=14, textvariable=cantidad).grid(row=1, column=1)
    ttk.Label(cuerpo, text="Códigos que se crearán").pack(anchor="w", pady=(12, 4))
    marco = ttk.Frame(cuerpo)
    marco.pack(fill="x")
    lista = Listbox(marco, height=5, font=("Consolas", 11), exportselection=False)
    scroll = ttk.Scrollbar(marco, command=lista.yview)
    lista.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    lista.pack(fill="x", expand=True)
    ttk.Label(cuerpo, text="Las materias del semestre se agregan automáticamente.",
              style="Muted.TLabel").pack(anchor="w", pady=12)
    previstas = []

    def actualizar(*_):
        semestre = ids[combo.get()]
        lista.delete(0, "end")
        previstas.clear()
        try:
            valor = cantidad.get().strip()
            if not valor.isdecimal() or len(valor) > 4:
                raise ValueError("Indica una cantidad entre 1 y 9999.")
            previstas.extend(codigos_secciones(datos["codigo_carrera"], semestres[semestre],
                                               existentes[semestre], int(valor)))
            lista.insert("end", *(codigo for codigo, _ in previstas))
            boton.state(["!disabled"])
        except ValueError as error:
            lista.insert("end", str(error))
            boton.state(["disabled"])

    def guardar():
        try:
            crear_secciones(contexto, ids[combo.get()], previstas)
            ventana.destroy()
            recargar()
            mostrar_guardado(padre)
        except (Error, ValueError) as error:
            informar_error(ventana if ventana.winfo_exists() else padre, error)

    boton = ttk.Button(cuerpo, text="Crear secciones", style="Primary.TButton", command=guardar)
    boton.pack(side="right")
    ttk.Button(cuerpo, text="Cancelar", command=ventana.destroy).pack(side="right", padx=8)
    ventana.bind("<Escape>", lambda _: ventana.destroy())
    cantidad.trace_add("write", actualizar)
    combo.bind("<<ComboboxSelected>>", actualizar)
    actualizar()


def vista_semestres(padre, contexto):
    def ver_secciones(semestre, _):
        if semestre is None or contexto.periodo is None:
            advertir("Secciones", "Selecciona un período y un semestre para ver sus secciones.", parent=padre)
            return
        try:
            filas = consultar(
                """SELECT n.numero_semestre, s.id_seccion, s.codigo_grupo, s.identificador,
                          t.nombre_turno, CONCAT(a.nombre_ubicacion, ' · ', a.codigo_aula) AS codigo_aula, e.estatus
                   FROM semestres n
                   LEFT JOIN secciones s ON s.id_semestre = n.id_semestre AND s.id_periodo = %s
                   LEFT JOIN turnos_academicos t USING (id_turno)
                   LEFT JOIN espacios a USING (id_espacio)
                   LEFT JOIN estatus_secciones e USING (id_estatus_seccion)
                   WHERE n.id_semestre = %s AND n.id_carrera = %s
                   ORDER BY LENGTH(s.identificador), s.identificador""",
                (contexto.periodo, semestre, contexto.carrera),
            )
        except Error as error:
            informar_error(padre, error)
            return
        if not filas:
            advertir("Semestres", "El semestre ya no está disponible.", parent=padre)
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


def sugerir_aulas(padre, contexto, recargar):
    try:
        periodos = periodos_anteriores(contexto)
    except (Error, ValueError) as error:
        informar_error(padre, error)
        return
    if not periodos:
        advertir("Sugerir aulas", "No hay períodos anteriores con secciones de esta carrera.", parent=padre)
        return
    ventana, cuerpo = dialogo(padre, "Sugerir aulas del período anterior")
    ttk.Label(cuerpo, text=f"Período de destino · {periodos[0]['destino']}", style="CardTitle.TLabel").pack(anchor="w")
    ttk.Label(cuerpo, text="Período de origen").pack(anchor="w", pady=(12, 3))
    combo = ttk.Combobox(cuerpo, state="readonly", width=35)
    combo.pack(anchor="w")
    ids = opciones(combo, [(p["id_periodo"], p["nombre_periodo"]) for p in periodos])
    ttk.Label(cuerpo, text="Haz clic en cada propuesta que quieras aceptar. Solo cambiarán las aulas base marcadas.",
              wraplength=720).pack(anchor="w", pady=10)
    marco, lista = tabla(cuerpo, (("usar", "Aceptar", 90), ("antes", "Sección anterior", 160),
                                 ("ahora", "Sección actual", 150), ("base", "Aula actual", 140),
                                 ("nueva", "Aula sugerida", 150)), altura=7)
    marco.pack(fill="both", expand=True)
    estado = ttk.Label(cuerpo, wraplength=690, style="Muted.TLabel")
    estado.pack(anchor="w", pady=10)
    filas = {}
    marcadas = set()

    def actualizar():
        guardar.state(["!disabled"] if marcadas else ["disabled"])
        if not filas:
            estado.configure(text="Sin propuestas nuevas. Se comparan secciones desde 3.º → 4.º con el mismo D. "
                             "El origen debe tener aula base u horario publicado y el aula debe estar asignada "
                             "a la carrera en el destino. Se omiten las aulas que ya coinciden.")
        else:
            nota = "   * Aula más usada en el horario publicado." if any(f["inferida"] for f in filas.values()) else ""
            estado.configure(text=f"{len(marcadas)} de {len(filas)} seleccionadas.{nota}")

    def cargar(*_):
        marcadas.clear()
        filas.clear()
        try:
            for fila in sugerencias_aulas(contexto, ids[combo.get()]):
                filas[str(fila["id_seccion"])] = fila
        except (Error, ValueError) as error:
            informar_error(ventana, error)
        llenar(lista, ((pk, ("☐", f["origen"], f["destino"], f["nombre_actual"] or "Sin aula",
                             f["nombre_aula"] + (" *" if f["inferida"] else ""))) for pk, f in filas.items()))
        actualizar()

    def alternar(evento):
        pk = lista.focus() if evento.keysym == "space" else lista.identify_row(evento.y)
        if pk in filas:
            marcadas.symmetric_difference_update({pk})
            lista.set(pk, "usar", "☑ Sí" if pk in marcadas else "☐")
            actualizar()

    def aplicar():
        try:
            aplicar_sugerencias(contexto, ids[combo.get()], [f for pk, f in filas.items() if pk in marcadas])
        except (Error, ValueError) as error:
            informar_error(ventana, error)
            return
        ventana.destroy()
        recargar()
        mostrar_guardado(padre, mensaje=f"Aulas base actualizadas en {len(marcadas)} secciones.")

    guardar = ttk.Button(cuerpo, text="Aplicar seleccionadas", command=aplicar, style="Primary.TButton")
    guardar.pack(side="right")
    ttk.Button(cuerpo, text="Cancelar", command=ventana.destroy).pack(side="right", padx=8)
    combo.bind("<<ComboboxSelected>>", cargar)
    lista.bind("<Button-1>", alternar)
    lista.bind("<space>", alternar)
    ventana.bind("<Escape>", lambda _: ventana.destroy())
    cargar()


def vista_secciones(padre, contexto):
    acciones = (("Materias y docentes", lambda pk, _: asignaciones(padre, contexto, pk)),)
    generales = (("Copiar período", lambda recargar: abrir_copia(padre, contexto, recargar)),
                 ("Sugerir aulas", lambda recargar: sugerir_aulas(padre, contexto, recargar)))
    vista_catalogo(padre, contexto, SECCIONES, acciones, nuevo=nuevas_secciones, acciones_generales=generales)


def vista_asignaciones(padre, contexto):
    titulo(padre, "Asignación de materias", "Selecciona una sección para gestionar sus materias y docentes preferidos.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona una carrera y un período.").pack(anchor="w")
        return
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 10))
    marco, listado = tabla(padre, (("grupo", "Sección", 168), ("semestre", "Semestre", 100),
                                  ("materias", "Materias del pensum", 178),
                                  ("preferencias", "Con docente preferido", 200)))
    marco.pack(fill="both", expand=True)
    resumen = ttk.Label(barra, style="Muted.TLabel")

    def cargar():
        seleccion = listado.selection()
        filas = consultar(
            """SELECT s.id_seccion, s.codigo_grupo, n.numero_semestre, COUNT(m.id_materia) AS total,
                      COUNT(ms.id_ms) AS asignadas, COUNT(ms.id_docente) AS preferidas
               FROM secciones s JOIN semestres n USING (id_semestre)
               JOIN estatus_secciones e USING (id_estatus_seccion)
               LEFT JOIN materias m USING (id_semestre)
               LEFT JOIN materia_seccion ms ON ms.id_seccion=s.id_seccion AND ms.id_materia=m.id_materia
               WHERE n.id_carrera=%s AND s.id_periodo=%s AND e.estatus='Activo'
               GROUP BY s.id_seccion,n.numero_semestre
               ORDER BY n.numero_semestre, LENGTH(s.identificador), s.identificador""",
            (contexto.carrera, contexto.periodo),
        )
        llenar(listado, ((f["id_seccion"], (f["codigo_grupo"], f["numero_semestre"],
                          f"{f['asignadas']} de {f['total']}", f["preferidas"])) for f in filas))
        resumen.configure(text=f"{len(filas)} secciones activas" if filas else "Crea una sección activa en Secciones.")
        if filas:
            pk = seleccion[0] if seleccion and listado.exists(seleccion[0]) else str(filas[0]["id_seccion"])
            listado.selection_set(pk)
            listado.see(pk)
        boton.state(["!disabled"] if filas else ["disabled"])

    def abrir(*_):
        if listado.selection():
            asignaciones(padre, contexto, int(listado.selection()[0]), al_guardar=cargar)
        else:
            avisar_seleccion(listado, "una sección")

    boton = ttk.Button(barra, text="Materias y docentes", style="Primary.TButton", command=abrir)
    boton.pack(side="left")
    resumen.pack(side="left", padx=12)
    listado.bind("<Double-1>", abrir)
    listado.bind("<Return>", abrir)
    cargar()


def asignaciones(padre, contexto, seccion, preferido=None, al_guardar=None):
    try:
        with transaccion() as cursor:
            semestre = seccion_del_periodo(cursor, contexto, seccion)
            cursor.execute("SELECT codigo_grupo FROM secciones WHERE id_seccion=%s", (seccion,))
            grupo = cursor.fetchone()["codigo_grupo"]
    except (Error, ValueError) as error:
        informar_error(padre, error)
        return
    ventana, cuerpo = dialogo(padre, f"Materias y docentes · {grupo}")
    ttk.Label(cuerpo, text="Escribe los bloques de 45 minutos por día. Deja las casillas vacías para usar el reparto automático.").pack(anchor="w")
    marco, listado = tabla(cuerpo, (("materia", "Asignatura", 260), ("docente", "Docente", 190),
                                  ("aula", "Salón obligatorio", 150), ("reparto", "Reparto", 120)), 5)
    marco.pack(fill="both", expand=True, pady=8)
    controles = ttk.Frame(cuerpo)
    controles.pack(fill="x", pady=5)
    cb_materia = ttk.Combobox(controles, state="readonly", width=35)
    cb_materia.pack(side="left", padx=(0, 6))
    cb_docente = ttk.Combobox(controles, state="readonly", width=30)
    cb_docente.pack(side="left")
    espacios = ttk.Frame(cuerpo)
    espacios.pack(fill="x", pady=4)
    ttk.Label(espacios, text="Salón para todos los bloques de esta materia").pack(side="left", padx=(0, 8))
    cb_aula = ttk.Combobox(espacios, state="readonly", width=38)
    cb_aula.pack(side="left", fill="x", expand=True)
    aulas = opciones(cb_aula, pares(
        "SELECT id_espacio, CONCAT(nombre_ubicacion,' · ',codigo_aula) " + ASIGNADOS +
        " ORDER BY nombre_ubicacion", (contexto.carrera, contexto.periodo)
    ), vacio="Automático (preferir el aula base)")
    docentes = {}
    ficha = {f["id_materia"]: f for f in consultar(
        """SELECT id_materia, codigo_materia, nombre_asignatura, horas_semanales
           FROM materias WHERE id_semestre = %s ORDER BY nombre_asignatura""", (semestre,),
    )}
    materias = opciones(cb_materia, ((pk, f"{f['codigo_materia']} · {f['nombre_asignatura']}")
                                     for pk, f in ficha.items()))
    reparto = ttk.Frame(cuerpo)
    reparto.pack(fill="x", pady=4)
    ttk.Label(reparto, text="Dividir horas de materia").pack(side="left", padx=(0, 8))
    campos = ttk.Frame(reparto)
    campos.pack(side="left")
    carga = ttk.Label(reparto, style="Muted.TLabel")
    carga.pack(side="left", padx=8)
    entradas = []
    validar = (campos.register(lambda texto: not texto or
                               (texto.isascii() and texto.isdecimal() and len(texto) <= 2)), "%P")

    def leer_campos():
        return "+".join(v.get() for v in entradas if v.get()) or None

    def editar_reparto(materia, guardado):
        for widget in campos.winfo_children():
            widget.destroy()
        entradas.clear()
        total = materia["horas_semanales"]
        if es_defensa(materia):
            carga.configure(text="2 de terreno + 2 de teoría · Fijo")
            return
        if total < 4 and not guardado:
            carga.configure(text=f"{total} bloques · Una sola sesión" if total else "Elige una materia")
            return

        def actualizar_total(*_):
            usados = sum(int(v.get() or 0) for v in entradas)
            faltan = total - usados
            if not leer_campos():
                estado = "Automático"
            elif any(v.get() and not 2 <= int(v.get()) <= 14 for v in entradas):
                estado = "De 2 a 14 por día"
            elif faltan > 0:
                estado = "Falta 1" if faltan == 1 else f"Faltan {faltan}"
            elif faltan < 0:
                estado = "Sobra 1" if faltan == -1 else f"Sobran {-faltan}"
            else:
                estado = "Completo"
            carga.configure(text=f"{usados} de {total} · {estado}")

        partes = guardado.split("+") if guardado else []
        limite = min(total // 2, 5 if es_matematica(materia) else 6)
        for i in range(max(limite, len(partes))):
            if i:
                ttk.Label(campos, text="+").pack(side="left", padx=2)
            valor = StringVar(campos, value=partes[i] if i < len(partes) else "")
            entradas.append(valor)
            ttk.Entry(campos, width=3, justify="center", textvariable=valor,
                      validate="key", validatecommand=validar).pack(side="left")
            valor.trace_add("write", actualizar_total)
        actualizar_total()

    seleccionadas = {}

    def cargar():
        filas = consultar(
            """SELECT ms.id_ms, ms.id_materia, ms.id_docente, m.nombre_asignatura,
                      CONCAT_WS(' ', d.primer_nombre, d.primer_apellido) AS docente,
                      ms.id_aula_obligatoria, a.nombre_ubicacion AS aula, ms.reparto_bloques
               FROM materia_seccion ms JOIN materias m USING (id_materia)
               LEFT JOIN espacios a ON a.id_espacio=ms.id_aula_obligatoria
               LEFT JOIN docentes d USING (id_docente)
               WHERE ms.id_seccion = %s AND m.id_semestre = %s ORDER BY m.nombre_asignatura""", (seccion, semestre),
        )
        seleccionadas.clear()
        seleccionadas.update((fila["id_ms"], fila) for fila in filas)
        llenar(listado, ((f["id_ms"], (f["nombre_asignatura"], f["docente"], f["aula"] or "Automático",
                                      f["reparto_bloques"] or ("2+2 fijo" if es_defensa(f) else "Automático")))
                         for f in filas))

    def cargar_docentes(valor=None):
        actual = next((f for f in seleccionadas.values() if f["id_materia"] == materias.get(cb_materia.get())), {})
        materia = ficha.get(materias.get(cb_materia.get()), {"horas_semanales": 0})
        editar_reparto(materia, actual.get("reparto_bloques"))
        cb_aula.set(next((nombre for nombre, pk in aulas.items() if pk == actual.get("id_aula_obligatoria")),
                         "Aula inactiva · elige otra opción"))
        if valor is None:
            valor = actual.get("id_docente")
        docentes.clear()
        docentes.update(opciones(cb_docente, pares(
            """SELECT d.id_docente, CONCAT_WS(' ', d.primer_nombre, d.primer_apellido, d.cedula)
               FROM docentes d JOIN docentes_materias dm USING (id_docente)
               JOIN estatus_docentes ed USING (id_estatus_docente)
               JOIN materias mat ON mat.id_materia=dm.id_materia
               JOIN semestres sem ON sem.id_semestre=mat.id_semestre
               WHERE sem.id_carrera = %s AND dm.id_materia = %s AND ed.estatus = 'Activo'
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
            avisar_seleccion(cb_materia, "una materia")
            return
        try:
            docente = docentes.get(cb_docente.get())
            if cb_aula.get() not in aulas:
                raise ValueError("Cambia el salón inactivo o selecciona Automático.")
            aula = aulas[cb_aula.get()]
            division = leer_campos()
            partes = leer_reparto(ficha[materia], division)
            if partes is None:
                total = ficha[materia]["horas_semanales"]
                raise ValueError(f"Distribuye los {total} bloques semanales en sesiones de al menos dos bloques "
                                 "o deja todas las casillas vacías para usar el reparto automático.")
            if partes:
                division = "+".join(map(str, partes))
            with transaccion() as cursor:
                actual = seccion_del_periodo(cursor, contexto, seccion)
                cursor.execute("SELECT horas_laboratorio, horas_semanales, nombre_asignatura FROM materias "
                               "WHERE id_materia = %s AND id_semestre = %s FOR SHARE",
                               (materia, actual))
                asignatura = cursor.fetchone()
                if not asignatura:
                    raise ValueError("La materia ya no pertenece al semestre de la sección.")
                if leer_reparto(asignatura, division) is None:
                    raise ValueError("La carga de la materia cambió. Vuelve a abrir la asignación.")
                if aula is not None:
                    exigir_espacio(cursor, contexto, aula)
                    cursor.execute("""SELECT tipo_espacio FROM espacios JOIN estatus_espacios USING(id_estatus_espacio)
                                      WHERE id_espacio=%s AND estatus='Activo'
                                      AND TRIM(tipo_espacio) NOT IN ('Ambiente','Referencia SICEU') FOR SHARE""", (aula,))
                    espacio = cursor.fetchone()
                    if not espacio:
                        raise ValueError("El salón ya no está disponible.")
                    if asignatura["horas_laboratorio"] and "laboratorio" not in espacio["tipo_espacio"].casefold():
                        raise ValueError("Esta materia requiere laboratorio. Elige uno o usa Automático.")
                if docente is not None:
                    cursor.execute(
                        """SELECT 1 FROM docentes d JOIN docentes_materias dm USING (id_docente)
                           JOIN estatus_docentes e USING (id_estatus_docente)
                           JOIN materias mat ON mat.id_materia=dm.id_materia
                           JOIN semestres sem ON sem.id_semestre=mat.id_semestre
                           WHERE d.id_docente = %s AND dm.id_materia = %s AND sem.id_carrera = %s
                             AND e.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1""",
                        (docente, materia, contexto.carrera),
                    )
                    if not cursor.fetchone():
                        raise ValueError("El docente ya no está habilitado para esta materia y carrera.")
                cursor.execute(
                    """INSERT INTO materia_seccion (id_seccion, id_materia, id_docente, id_aula_obligatoria, reparto_bloques)
                       VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE
                       id_docente=%s, id_aula_obligatoria=%s, reparto_bloques=%s""",
                    (seccion, materia, docente, aula, division, docente, aula, division),
                )
            cargar()
            if al_guardar:
                al_guardar()
            mostrar_guardado(ventana)
        except (Error, ValueError) as error:
            informar_error(ventana, error)

    listado.bind("<<TreeviewSelect>>", seleccionar)
    cb_materia.bind("<<ComboboxSelected>>", lambda _: cargar_docentes(preferido))
    botones = ttk.Frame(cuerpo)
    botones.pack(fill="x", pady=6)
    ttk.Button(botones, text="Guardar asignación", style="Primary.TButton", command=guardar).pack(side="right")
    cargar()
    cargar_docentes(preferido)
