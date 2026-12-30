from time import monotonic
import tkinter as tk
from tkinter import ttk

from mysql.connector import Error
from PIL import ImageColor

from unefa.vistas.catalogos import pares
from unefa.conexion import consultar, transaccion
from unefa.vistas.interfaz import advertir, avisar_seleccion, icono_pregunta, mostrar_aviso, mostrar_guardado, informar_error, opciones, titulo
from unefa.vistas.interfaz import AZUL_REY, BLANCO, TEXTO, FUENTE, SECUNDARIO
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


def carga_valida(texto, tope):
    return texto.isdecimal() and len(texto) <= 3 and 1 <= int(texto) <= tope


def validar_disponibilidad(actuales, cambios, tope):
    disponibles = set(actuales)
    for bloque, valor in cambios.items():
        if valor == 1:
            disponibles.add(bloque)
        else:
            disponibles.discard(bloque)
    if len(disponibles) > tope:
        raise ValueError(f"El máximo semanal es de {tope} bloques. Con esta selección quedarían "
                         f"{len(disponibles)} disponibles. Reduce la selección o marca otros bloques como no disponibles.")


def cobertura(horas, disponibles, tope):
    if disponibles > tope:
        return 0, f"Hay {disponibles} bloques disponibles. Reduce la disponibilidad a {tope} o menos.", "#B32238"
    if not horas.strip().isdecimal() or len(horas.strip()) > 3:
        return 0, "Indica la carga semanal en horas enteras.", "#975409"
    carga = int(horas)
    if carga > tope:
        return 0, f"El máximo es de {tope} horas semanales.", "#B32238"
    if not carga:
        return 0, "La carga mínima es de 1 hora académica.", "#B32238"
    if disponibles < carga:
        faltan = carga - disponibles
        texto = "Falta 1 bloque" if faltan == 1 else f"Faltan {faltan} bloques"
        return disponibles / carga, texto + " para cubrir la carga.", "#B32238"
    if disponibles == carga:
        return 1, "Carga cubierta sin margen.", "#975409"
    return 1, f"Carga cubierta · {disponibles - carga} h de margen.", "#126348"


def guardar_semana(contexto, docente, horas, cambios, *, actualizar_carga=True):
    if not horas.strip().isdecimal() or len(horas.strip()) > 3:
        raise ValueError("Indica las horas semanales con un número entero.")
    valor = int(horas)
    if valor < 1:
        raise ValueError("La carga mínima es de 1 hora académica semanal.")
    with transaccion() as cursor:
        validar_edicion_periodo(cursor, contexto, docente)
        cursor.execute("""SELECT t.horas_maximas FROM docentes d
                          JOIN tipos_dedicacion t USING (id_dedicacion)
                          WHERE d.id_docente=%s FOR UPDATE""", (docente,))
        fila = cursor.fetchone()
        if not fila:
            raise ValueError("Docente no encontrado.")
        if valor > fila["horas_maximas"]:
            raise ValueError(f"El máximo para esta dedicación es de {fila['horas_maximas']} horas semanales.")
        cursor.execute("""SELECT id_dia, id_bloque FROM disponibilidad_docentes
                          WHERE id_periodo=%s AND id_docente=%s AND esta_disponible=1 FOR UPDATE""",
                       (contexto.periodo, docente))
        actuales = {(r["id_dia"], r["id_bloque"]) for r in cursor.fetchall()}
        validar_disponibilidad(actuales, cambios, fila["horas_maximas"])
        if actualizar_carga:
            cursor.execute("""INSERT INTO carga_lectiva_periodo (id_periodo,id_docente,horas_lectivas)
                              VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE horas_lectivas=%s""",
                           (contexto.periodo, docente, valor, valor))
        if cambios:
            cursor.executemany(
                """INSERT INTO disponibilidad_docentes
                   (id_periodo, id_docente, id_dia, id_bloque, esta_disponible)
                   VALUES (%s, %s, %s, %s, %s) AS nuevo
                   ON DUPLICATE KEY UPDATE esta_disponible = nuevo.esta_disponible""",
                [(contexto.periodo, docente, dia, bloque, valor_bloque)
                 for (dia, bloque), valor_bloque in cambios.items()],
            )


def vista_disponibilidad(padre, contexto, *, ajustes=None):
    titulo(padre, "Disponibilidad y carga", "Cada bloque equivale a 45 minutos. Todas las carreras comparten estos datos durante el período.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    docentes = docentes_globales()
    if not docentes:
        ttk.Label(padre, text="Registra un docente para empezar.").pack(anchor="w")
        return
    cabecera = ttk.Frame(padre)
    cabecera.pack(fill="x", pady=(0, 8))
    ttk.Label(cabecera, text="Docente").pack(side="left", padx=(0, 8))
    selector = ttk.Combobox(cabecera, width=22, state="readonly")
    selector.pack(side="left", fill="x", expand=True, padx=(0, 10))
    docentes = opciones(selector, docentes)
    ficha = ttk.Frame(padre, style="Card.TFrame", padding=(14, 9))
    ficha.pack(fill="x")
    for i, nombre in enumerate(("Dedicación", "Máximo semanal", "Carga semanal", "Disponible")):
        ficha.columnconfigure(i, weight=1)
        ttk.Label(ficha, text=nombre, style="Card.TLabel", foreground=SECUNDARIO).grid(row=0, column=i, sticky="w")

    def dato(columna):
        etiqueta = ttk.Label(ficha, style="Card.TLabel", font=(FUENTE, 11, "bold"))
        etiqueta.grid(row=1, column=columna, sticky="w")
        return etiqueta

    tipo, maximo, disponibles = dato(0), dato(1), dato(3)
    horas = tk.StringVar(master=padre)
    entrada = ttk.Entry(ficha, textvariable=horas, width=6, justify="center")
    entrada.grid(row=1, column=2, sticky="w", pady=3)
    pista = tk.Canvas(ficha, height=7, width=90, bg="#E6ECF6", highlightthickness=0)
    pista.grid(row=2, column=0, sticky="ew", padx=(0, 10), pady=(6, 0))
    relleno = pista.create_rectangle(0, 0, 0, 7, outline="")
    aviso = ttk.Label(ficha, style="Card.TLabel")
    aviso.grid(row=2, column=1, columnspan=3, sticky="w", pady=(6, 0))
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=7)
    estado = ttk.Label(barra, style="Muted.TLabel")
    semana = DisponibilidadSemanal(padre, ajustes=ajustes)
    semana.pack(fill="both", expand=True)
    actual = ""
    nombre_docente = ""
    tope = 0
    inicial = ""
    rechazo = ""
    originales = {}
    animacion = None
    fraccion = 0.0

    def valores():
        return {(f["id_dia"], f["id_bloque"]): f["esta_disponible"] for f in semana.bloques.values()}

    def cambios():
        return {k: v for k, v in valores().items() if originales.get(k) != v}

    def pendiente():
        return horas.get() != inicial or bool(cambios())

    def pintar(*_):
        pista.coords(relleno, 0, 0, pista.winfo_width() * fraccion, 7)

    def detener_animacion(*_):
        nonlocal animacion
        if animacion is not None:
            pista.after_cancel(animacion)
            animacion = None

    def actualizar(*_):
        nonlocal animacion
        cantidad = sum(v == 1 for v in valores().values())
        disponibles.configure(text=f"{cantidad} h")
        meta, texto, color = cobertura(horas.get(), cantidad, tope)
        if rechazo:
            meta, color = 0, "#B32238"
        aviso.configure(text=rechazo or f"{int(meta * 100)} %   ·   {texto}", foreground=color)
        pista.itemconfigure(relleno, fill=color)
        detener_animacion()
        inicio, origen = monotonic(), fraccion

        def avanzar():
            nonlocal fraccion, animacion
            t = min(1, (monotonic() - inicio) / .20) if ajustes is None or ajustes["animaciones"] else 1
            fraccion = origen + (meta - origen) * t * t * (3 - 2*t)
            pintar()
            animacion = pista.after(15, avanzar) if t < 1 else None

        avanzar()
        sucio = pendiente()
        valido = not rechazo and carga_valida(horas.get(), tope) and cantidad <= tope
        boton.state(["!disabled"] if sucio and valido else ["disabled"])
        estado.configure(text="Cambios sin guardar" if sucio else "Haz clic o arrastra para seleccionar bloques.")

    def validar_entrada(texto):
        nonlocal rechazo
        rechazo = ""
        if not texto or carga_valida(texto, tope):
            return True
        rechazo = f"Valor rechazado. Escribe una carga entre 1 y {tope} horas semanales."
        actualizar()
        return False

    def guardar():
        nonlocal originales, inicial
        if rechazo:
            advertir("Carga semanal", rechazo, parent=padre)
            return False
        try:
            guardar_semana(contexto, docentes[actual], horas.get(), cambios(), actualizar_carga=horas.get() != inicial)
        except (Error, ValueError) as error:
            informar_error(padre, error)
            return False
        inicial, originales = horas.get(), valores()
        actualizar()
        mostrar_guardado(padre.winfo_toplevel())
        return True

    confirmando = False

    def confirmar():
        nonlocal confirmando
        if confirmando:
            return False
        if not pendiente():
            return True
        confirmando = True
        try:
            respuesta = mostrar_aviso(
                padre, "Cambios sin guardar", icono_pregunta,
                animar=ajustes is None or ajustes["animaciones"],
                mensaje=f"¿Quieres guardar los cambios de {nombre_docente} antes de continuar?",
                acciones=(("Guardar", "Soft.TButton", "guardar"),
                          ("Descartar", "Danger.TButton", "descartar"),
                          ("Cancelar", "TButton", None)),
            )
            if respuesta == "guardar":
                return guardar()
            return respuesta == "descartar"
        finally:
            confirmando = False

    def cargar(*_):
        nonlocal actual, nombre_docente, tope, originales, inicial, rechazo
        elegido = selector.get()
        if elegido == actual:
            return
        if actual and not confirmar():
            selector.set(actual)
            return
        try:
            datos = consultar(
                """SELECT d.id_dia, b.id_bloque, b.hora_inicio, b.hora_fin, dd.esta_disponible,
                          CONCAT_WS(' ', p.primer_nombre, p.primer_apellido) AS nombre_docente,
                          t.nombre AS tipo, t.horas_maximas AS tope, cp.horas_lectivas AS registrada
                   FROM docentes p JOIN tipos_dedicacion t USING (id_dedicacion)
                   CROSS JOIN dias_semana d CROSS JOIN bloques_horas b
                   JOIN turnos_academicos turno ON turno.id_turno=b.id_turno
                   LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=p.id_docente AND cp.id_periodo=%s
                   LEFT JOIN disponibilidad_docentes dd ON dd.id_dia=d.id_dia AND dd.id_bloque=b.id_bloque
                       AND dd.id_docente=p.id_docente AND dd.id_periodo=%s
                   WHERE p.id_docente=%s AND turno.nombre_turno IN ('Diurno','Vespertino')
                   ORDER BY d.id_dia,b.hora_inicio""", (contexto.periodo, contexto.periodo, docentes[elegido]))
            if not datos:
                raise ValueError("No se encontraron bloques para este docente.")
        except (Error, ValueError) as error:
            selector.set(actual)
            if not actual:
                entrada.state(["disabled"])
            informar_error(padre, error)
            return
        entrada.state(["!disabled"])
        fila = datos[0]
        actual, tope = elegido, fila["tope"]
        nombre_docente = fila["nombre_docente"]
        variable = fila["tipo"] == "Tiempo variable"
        tipo.configure(text=fila["tipo"] if variable else "Planta · " + fila["tipo"])
        maximo.configure(text=f"{tope} h")
        carga = fila["registrada"]
        inicial = ("" if variable else str(tope)) if carga is None else str(min(carga, tope))
        semana.cargar(datos)
        originales = valores()
        rechazo = ""
        horas.set(inicial)
        if carga is not None and carga > tope:
            estado.configure(text=f"Carga anterior de {carga} h limitada a {tope} h.")

    def marcar(valor):
        if not semana.seleccion:
            avisar_seleccion(semana.tabla, "uno o varios bloques de horario")
            return
        if valor:
            actuales = {pos for pos, fila in semana.bloques.items() if fila["esta_disponible"] == 1}
            try:
                validar_disponibilidad(actuales, dict.fromkeys(semana.seleccion, 1), tope)
            except ValueError as error:
                advertir("Máximo semanal", str(error), parent=padre)
                return
        for pos in semana.seleccion:
            fila = semana.bloques[pos]
            fila["esta_disponible"] = valor
            semana.tabla.itemconfigure(semana.items_celda[pos][1], text=semana.texto_celda(fila))
        semana.seleccionar(set())
        actualizar()

    boton = ttk.Button(cabecera, text="Guardar cambios", style="Primary.TButton", command=guardar)
    boton.pack(side="left")
    boton.state(["disabled"])
    ttk.Button(barra, text="Disponible", command=lambda: marcar(1)).pack(side="left", padx=(0, 6))
    ttk.Button(barra, text="No disponible", command=lambda: marcar(0)).pack(side="left")
    estado.pack(side="left", padx=10)
    pista.bind("<Configure>", pintar)
    pista.bind("<Destroy>", detener_animacion)
    selector.bind("<<ComboboxSelected>>", cargar)
    entrada.configure(validate="key", validatecommand=(entrada.register(validar_entrada), "%P"))
    horas.trace_add("write", actualizar)
    cargar()
    return confirmar
