from time import monotonic
from tkinter import ttk

from mysql.connector import Error
from PIL import ImageColor

from unefa.vistas.catalogos import pares
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import avisar_seleccion, dialogo, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.interfaz import AZUL_REY, BLANCO, TEXTO
from unefa.vistas.semana import CuadriculaSemanal, DIAS


class DisponibilidadSemanal(CuadriculaSemanal):
    estados = {
        None: ("Sin registrar", BLANCO, "#596A82"),
        1: ("Disponible", "#E1F5ED", "#126348"),
        0: ("No disponible", "#FDEBED", "#983246"),
    }

    def __init__(self, padre, *, ajustes=None):
        super().__init__(padre)
        self.ajustes = ajustes
        self.transiciones = {}
        self.pendiente = None
        self.bind("<Destroy>", self.cancelar_animacion, add="+")
        self.bloques = {}
        self.seleccion = set()
        self.ancla = None
        self.tabla.configure(cursor="hand2", takefocus=True)
        self.tabla.bind("<Button-1>", self.pulsar)
        self.tabla.bind("<B1-Motion>", self.arrastrar)
        self.tabla.bind("<Control-a>", lambda _: self.seleccionar(set(self.bloques)))
        self.tabla.bind("<Escape>", lambda _: self.seleccionar(set()))

    def cargar(self, datos):
        self.seleccion.clear()
        self.ancla = None
        self.intervalos = sorted({(f["hora_inicio"], f["hora_fin"]) for f in datos})
        indices = {tramo: i for i, tramo in enumerate(self.intervalos)}
        self.bloques = {(f["id_dia"]-1, indices[f["hora_inicio"], f["hora_fin"]]): f for f in datos}
        self.columnas = [
            [(i, i+1, self.bloques[j, i]) for i in range(len(self.intervalos)) if (j, i) in self.bloques]
            for j in range(len(DIAS))
        ]
        self.dibujar()
        self.tabla.yview_moveto(0)
        self.tabla.xview_moveto(0)

    def texto_celda(self, fila):
        return self.estados[fila["esta_disponible"]][0]

    def dibujar(self, evento=None):
        self.cancelar_animacion()
        super().dibujar(evento)
        for pos in self.bloques:
            self.pintar(pos)

    def colores(self, pos):
        if pos in self.seleccion:
            return AZUL_REY, BLANCO
        return self.estados[self.bloques[pos]["esta_disponible"]][1:]

    def pintar(self, pos):
        fondo, texto = self.items_celda[pos]
        color, tinta = self.colores(pos)
        self.tabla.itemconfigure(fondo, fill=color)
        self.tabla.itemconfigure(texto, fill=tinta)

    def cancelar_animacion(self, evento=None):
        if self.pendiente is not None:
            self.after_cancel(self.pendiente)
            self.pendiente = None
        self.transiciones.clear()

    def animar(self):
        self.pendiente = None
        ahora = monotonic()
        for pos, (inicio, origen, destino) in list(self.transiciones.items()):
            t = (ahora - inicio) / 0.20
            if t >= 1:
                self.pintar(pos)
                del self.transiciones[pos]
                continue
            progreso = t * t * (3 - 2 * t)
            rgb = tuple(round(a + (b-a) * progreso) for a, b in zip(origen, destino))
            fondo, texto = self.items_celda[pos]
            self.tabla.itemconfigure(fondo, fill="#%02x%02x%02x" % rgb)
            # Evita que el texto se funda con el fondo al pasar por tonos intermedios.
            self.tabla.itemconfigure(texto, fill=BLANCO if rgb[1] < 115 else TEXTO)
        if self.transiciones:
            self.pendiente = self.after(15, self.animar)

    def seleccionar(self, nuevas):
        cambios = self.seleccion ^ nuevas
        self.seleccion = nuevas
        if self.ajustes is not None and not self.ajustes["animaciones"]:
            cambios.update(self.transiciones)
            self.cancelar_animacion()
            for pos in cambios:
                self.pintar(pos)
            return
        inicio = monotonic()
        for pos in cambios:
            fondo, _ = self.items_celda[pos]
            origen = ImageColor.getrgb(self.tabla.itemcget(fondo, "fill"))
            destino = ImageColor.getrgb(self.colores(pos)[0])
            self.transiciones[pos] = inicio, origen, destino
        if self.transiciones and self.pendiente is None:
            self.pendiente = self.after(15, self.animar)

    def posicion(self, evento):
        x, y = self.tabla.canvasx(evento.x), self.tabla.canvasy(evento.y)
        items = self.tabla.find_overlapping(x, y, x, y)
        return next((pos for pos, (fondo, _) in self.items_celda.items() if fondo in items), None)

    def pulsar(self, evento):
        pos = self.posicion(evento)
        if pos is None:
            return
        self.tabla.focus_set()
        self.previas = self.seleccion.copy()
        self.quitar = pos in self.previas
        if self.ancla is None or not evento.state & 1:
            self.ancla = pos
        self.arrastrar(evento)

    def arrastrar(self, evento):
        pos = self.posicion(evento)
        if pos is None or self.ancla is None:
            return
        x1, x2 = sorted((self.ancla[0], pos[0]))
        y1, y2 = sorted((self.ancla[1], pos[1]))
        rango = {(x, y) for x, y in self.bloques if x1 <= x <= x2 and y1 <= y <= y2}
        self.seleccionar(self.previas - rango if self.quitar else self.previas | rango)


def docentes_globales():
    return pares(
        """SELECT id_docente, CONCAT_WS(' ', primer_nombre, primer_apellido, cedula)
           FROM docentes ORDER BY primer_apellido, primer_nombre""",
    )


def validar_edicion_periodo(cursor, contexto, docente):
    """El catálogo es común. Para modificar horas se exige una materia propia."""
    if contexto.usuario.administrador:
        return
    cursor.execute(
        """SELECT 1 FROM docentes_materias dm
           JOIN materias m USING (id_materia) JOIN semestres s USING (id_semestre)
           WHERE dm.id_docente=%s AND s.id_carrera=%s LIMIT 1 FOR SHARE""",
        (docente, contexto.carrera),
    )
    if not cursor.fetchone():
        raise ValueError("Primero habilita al docente en una materia de tu carrera.")


def vista_disponibilidad(padre, contexto, *, ajustes=None):
    titulo(padre, "Disponibilidad", "Todas las carreras comparten esta disponibilidad por período. Haz clic o arrastra para seleccionar bloques.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    cabecera = ttk.Frame(padre)
    cabecera.pack(fill="x", pady=(0, 10))
    ttk.Label(cabecera, text="Docente").pack(side="left", padx=(0, 8))
    selector = ttk.Combobox(cabecera, width=25, state="readonly")
    selector.pack(side="left", fill="x", expand=True, padx=(0, 10))
    docentes = opciones(selector, docentes_globales())
    semana = DisponibilidadSemanal(padre, ajustes=ajustes)
    semana.pack(fill="both", expand=True)

    def cargar(*_):
        docente = docentes.get(selector.get())
        datos = consultar(
            """SELECT d.id_dia, b.id_bloque, b.hora_inicio, b.hora_fin, dd.esta_disponible
               FROM dias_semana d CROSS JOIN bloques_horas b JOIN turnos_academicos t USING (id_turno)
               LEFT JOIN disponibilidad_docentes dd ON dd.id_dia = d.id_dia AND dd.id_bloque = b.id_bloque
                   AND dd.id_docente = %s AND dd.id_periodo = %s
               WHERE t.nombre_turno IN ('Diurno','Vespertino')
               ORDER BY d.id_dia, b.hora_inicio""", (docente, contexto.periodo),
        ) if docente else []
        semana.cargar(datos)

    def marcar(valor):
        docente = docentes.get(selector.get())
        seleccion = [semana.bloques[pos] for pos in sorted(semana.seleccion)]
        if docente is None:
            avisar_seleccion(selector, "un docente")
            return
        if not seleccion:
            avisar_seleccion(semana.tabla, "uno o varios bloques de horario")
            return
        try:
            with transaccion() as cursor:
                validar_edicion_periodo(cursor, contexto, docente)
                cursor.executemany(
                    """INSERT INTO disponibilidad_docentes
                       (id_periodo, id_docente, id_dia, id_bloque, esta_disponible)
                       VALUES (%s, %s, %s, %s, %s) AS nuevo
                       ON DUPLICATE KEY UPDATE esta_disponible = nuevo.esta_disponible""",
                    [(contexto.periodo, docente, f["id_dia"], f["id_bloque"], valor)
                     for f in seleccion],
                )
            for pos in semana.seleccion:
                f = semana.bloques[pos]
                f["esta_disponible"] = valor
                semana.tabla.itemconfigure(semana.items_celda[pos][1], text=semana.texto_celda(f))
            semana.seleccionar(set())
        except (Error, ValueError) as error:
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
        ttk.Label(cabecera, text="Registra un docente.").pack(side="left")
    else:
        ttk.Button(cabecera, text="Disponible", command=lambda: marcar(1)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="No disponible", command=lambda: marcar(0)).pack(side="left", padx=4)
        ttk.Button(cabecera, text="Asignar materia", command=asignar).pack(side="left", padx=4)
    selector.bind("<<ComboboxSelected>>", cargar)
    cargar()


def vista_carga(padre, contexto):
    titulo(padre, "Carga académica", "Define el máximo semanal de clases por docente para todas las carreras del período.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona una carrera y un período.").pack(anchor="w")
        return
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 12))
    ttk.Label(barra, text="Horas semanales").pack(side="left")
    horas = ttk.Entry(barra, width=6)
    horas.pack(side="left", padx=8)
    estado = ttk.Label(barra, style="Muted.TLabel")
    marco, listado = tabla(padre, (("docente", "Docente", 236), ("tipo", "Dedicación", 228),
                                  ("tope", "Máximo", 88), ("carga", "Carga", 80),
                                  ("disp", "Bloques disponibles", 160)))
    marco.pack(fill="both", expand=True)
    filas = {}

    def seleccionar(*_):
        if not listado.selection():
            return
        fila = filas[int(listado.selection()[0])]
        horas.delete(0, "end")
        if fila["tipo"] != "Tiempo variable" or fila["registrada"] is not None:
            horas.insert(0, fila["carga"])
        if fila["tipo"] == "Tiempo variable":
            estado.configure(text="Indica las horas semanales contratadas (máximo 10).")
        elif (fila["registrada"] or 0) > fila["tope"]:
            estado.configure(text=f"Antes se registraron {fila['registrada']} h. El máximo actual es {fila['tope']} h.")
        else:
            estado.configure(text="")

    def cargar(preferido=None):
        datos = consultar(
            """SELECT d.id_docente, CONCAT_WS(' ', d.primer_nombre,d.primer_apellido,d.cedula) AS docente,
                      IF(t.nombre='Tiempo variable',t.nombre,CONCAT('Planta · ',t.nombre)) AS tipo,
                      t.horas_maximas AS tope, cp.horas_lectivas AS registrada,
                      LEAST(t.horas_maximas,COALESCE(cp.horas_lectivas,IF(t.nombre='Tiempo variable',0,t.horas_maximas))) AS carga,
                      (SELECT COUNT(*) FROM disponibilidad_docentes dd WHERE dd.id_docente=d.id_docente
                       AND dd.id_periodo=%s AND dd.esta_disponible=1) AS disp
               FROM docentes d
               JOIN tipos_dedicacion t USING(id_dedicacion)
               LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=%s
               ORDER BY d.primer_apellido,d.primer_nombre""",
            (contexto.periodo, contexto.periodo),
        )
        filas.clear()
        filas.update((fila["id_docente"], fila) for fila in datos)
        llenar(listado, ((pk, (f["docente"], f["tipo"], f["tope"],
                               f["carga"] if f["registrada"] is not None or f["tipo"] != "Tiempo variable" else "Pendiente",
                               f["disp"])) for pk, f in filas.items()))
        if filas:
            pk = preferido if preferido in filas else next(iter(filas))
            listado.selection_set(str(pk))
            listado.see(str(pk))
            seleccionar()
        else:
            horas.state(["disabled"])
            boton.state(["disabled"])
            estado.configure(text="Registra un docente para definir la carga.")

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
                validar_edicion_periodo(cursor, contexto, docente)
                cursor.execute("""SELECT t.horas_maximas
                                  FROM docentes d JOIN tipos_dedicacion t USING (id_dedicacion)
                                  WHERE d.id_docente=%s FOR UPDATE""",
                               (docente,))
                fila = cursor.fetchone()
                if not fila:
                    raise ValueError("Docente no encontrado.")
                if valor > fila["horas_maximas"]:
                    raise ValueError(f"El máximo para esta dedicación es de {fila['horas_maximas']} horas semanales.")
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
