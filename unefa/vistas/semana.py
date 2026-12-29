"""Cuadrícula semanal compartida por el generador y el visor."""
from collections import defaultdict
import tkinter as tk
from tkinter import ttk

from unefa.conexion import consultar
from unefa.vistas.interfaz import AZUL_CLARO, AZUL_OSCURO, BLANCO, FUENTE, TEXTO

DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado")
BORDE = "#9BAAC3"


def hora(valor):
    segundos = int(valor.total_seconds())
    return f"{segundos // 3600:02d}:{segundos // 60 % 60:02d}"


def agrupar(horas, clases):
    """Combina tramos contiguos mientras se mantengan todas las clases de la celda."""
    por_dia = defaultdict(list)
    intervalos = set(horas)
    for f in clases:
        tramo = (f["hora_inicio"], f["hora_fin"])
        intervalos.add(tramo)
        por_dia[f["id_dia"], tramo].append(f)
    intervalos = sorted(intervalos)
    columnas = []
    for dia in range(1, len(DIAS) + 1):
        grupos = []
        anterior = None
        for i, tramo in enumerate(intervalos):
            filas = sorted(por_dia[dia, tramo], key=lambda f: f["codigo_grupo"])
            clave = [(f["codigo_grupo"], f["id_materia"], f["id_docente"], f["id_espacio"],
                      f.get("presencial", True)) for f in filas]
            if clave and clave == anterior and intervalos[i-1][1] == tramo[0]:
                grupos[-1][1] = i + 1
            else:
                grupos.append([i, i + 1, filas])
            anterior = clave
        columnas.append(grupos)
    return intervalos, columnas


def rotulo(f, varios):
    prefijo = f["codigo_grupo"] + " · " if varios else ""
    if not f.get("presencial", True):
        prefijo += "Solo SICEU · "
    docente = f["docente"] if f["id_docente"] is not None else "Vacante"
    return f"{prefijo}{f.get('nombre_clase', f['nombre_asignatura'])}\n{docente} · {f['nombre_ubicacion']}"


class CuadriculaSemanal(ttk.Frame):
    def __init__(self, padre, al_elegir=None):
        super().__init__(padre)
        self.al_elegir = al_elegir
        self.intervalos = []
        self.columnas = [[] for _ in DIAS]
        self.items_celda = {}
        self.rowconfigure(1, weight=1)
        self.columnconfigure(1, weight=1)
        self.ancho_hora = int(self.winfo_fpixels("82p"))
        alto = int(self.winfo_fpixels("24p"))
        tk.Label(self, text="Hora", bg=AZUL_OSCURO, fg=BLANCO,
                 font=(FUENTE, 10, "bold")).grid(row=0, column=0, sticky="nsew")

        def lienzo(fila, columna, ancho, altura):
            canvas = tk.Canvas(self, width=ancho, height=altura, highlightthickness=0, bg=BLANCO)
            canvas.grid(row=fila, column=columna, sticky="nsew")
            return canvas

        self.dias = lienzo(0, 1, 1, alto)
        self.reloj = lienzo(1, 0, self.ancho_hora, 1)
        self.tabla = lienzo(1, 1, 1, 1)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tabla.xview)
        vertical = ttk.Scrollbar(self, command=self.tabla.yview)
        horizontal.grid(row=2, column=1, sticky="ew")
        vertical.grid(row=1, column=2, sticky="ns")

        def sincronizar(barra, mover):
            def actualizar(inicio, fin):
                barra.set(inicio, fin)
                mover(inicio)
            return actualizar

        self.tabla.configure(xscrollcommand=sincronizar(horizontal, self.dias.xview_moveto),
                             yscrollcommand=sincronizar(vertical, self.reloj.yview_moveto))
        for canvas in (self.tabla, self.reloj):
            canvas.bind("<MouseWheel>", lambda e: self.tabla.yview_scroll(-int(e.delta / 120), "units"))
            canvas.bind("<Shift-MouseWheel>", lambda e: self.tabla.xview_scroll(-int(e.delta / 120), "units"))
        self.detalles = {}
        if al_elegir:
            self.tabla.bind("<Button-1>", self.elegir)
        self.tabla.bind("<Configure>", self.dibujar)
        # Tk puede asignar el tamaño del encabezado después del cuerpo de la tabla.
        self.dias.bind("<Configure>", self.dibujar)

    def elegir(self, evento):
        for item in self.tabla.find_withtag("current"):
            if item in self.detalles:
                self.al_elegir(self.detalles[item])

    def texto_celda(self, filas):
        raise NotImplementedError

    def dibujar(self, evento=None):
        self.detalles.clear()
        self.items_celda.clear()
        for canvas in (self.tabla, self.dias, self.reloj):
            canvas.delete("all")
        ancho = max(int(self.winfo_fpixels("90p")), self.tabla.winfo_width() // len(DIAS))
        alto = max(self.dias.winfo_height(), self.dias.winfo_reqheight())
        alturas = [int(self.winfo_fpixels("26p"))] * len(self.intervalos)
        celdas = []
        for j, grupos in enumerate(self.columnas):
            x = j * ancho
            self.dias.create_rectangle(x, 0, x + ancho, alto, fill=AZUL_OSCURO, outline=BORDE)
            self.dias.create_text(x + ancho/2, alto/2, text=DIAS[j], fill=BLANCO, font=(FUENTE, 10, "bold"))
            for inicio, fin, filas in grupos:
                texto = self.texto_celda(filas)
                item = self.tabla.create_text(x + ancho/2, 0, text=texto, width=ancho-10,
                                              justify="center", fill=TEXTO, font=(FUENTE, 9))
                # Ajustar la altura a nombres largos y secciones simultáneas.
                if texto:
                    _, y1, _, y2 = self.tabla.bbox(item)
                    extra = y2 - y1 + 10 - sum(alturas[inicio:fin])
                    if extra > 0:
                        for i in range(inicio, fin):
                            alturas[i] += (extra + fin - inicio - 1) // (fin - inicio)
                celdas.append((x, inicio, fin, filas, item))

        posiciones = [0]
        for i, (inicio, fin) in enumerate(self.intervalos):
            y = posiciones[-1]
            posiciones.append(y + alturas[i])
            self.reloj.create_rectangle(0, y, self.ancho_hora, posiciones[-1], fill=AZUL_CLARO, outline=BORDE)
            self.reloj.create_text(self.ancho_hora/2, y + alturas[i]/2, text=f"{hora(inicio)} – {hora(fin)}",
                                   fill=TEXTO, font=(FUENTE, 9, "bold"))
        for x, inicio, fin, filas, item in celdas:
            y1, y2 = posiciones[inicio], posiciones[fin]
            fondo = self.tabla.create_rectangle(x, y1, x + ancho, y2, fill=BLANCO, outline=BORDE)
            self.tabla.coords(item, x + ancho/2, (y1 + y2)/2)
            self.tabla.tag_raise(item)
            self.items_celda[x // ancho, inicio] = fondo, item
            if filas and self.al_elegir:
                self.detalles[fondo] = self.detalles[item] = filas
        total = ancho * len(DIAS)
        for i in range(1, len(self.intervalos)):
            if self.intervalos[i-1][1] < self.intervalos[i][0]:
                y = posiciones[i]
                for canvas, largo in ((self.tabla, total), (self.reloj, self.ancho_hora)):
                    canvas.create_line(0, y, largo, y, width=3, fill=AZUL_OSCURO)
        # Tk permite desplazar el origen a valores negativos si la región es
        # menor que el área visible, aunque la barra indique que todo cabe.
        ancho_region = max(total, self.tabla.winfo_width())
        alto_region = max(posiciones[-1], self.tabla.winfo_height())
        self.tabla.configure(scrollregion=(0, 0, ancho_region, alto_region))
        self.dias.configure(scrollregion=(0, 0, ancho_region, alto))
        self.reloj.configure(scrollregion=(0, 0, self.ancho_hora, alto_region))


class HorarioSemanal(CuadriculaSemanal):
    def __init__(self, padre, al_elegir=None):
        super().__init__(padre, al_elegir)
        self.horas = [(f["hora_inicio"], f["hora_fin"]) for f in consultar(
            """SELECT DISTINCT b.hora_inicio, b.hora_fin FROM bloques_horas b
               JOIN turnos_academicos USING (id_turno)
               WHERE nombre_turno IN ('Diurno','Vespertino')"""
        )]
        self.mostrar([])

    def texto_celda(self, filas):
        return "\n\n".join(rotulo(f, self.varios) for f in filas)

    def mostrar(self, clases):
        self.intervalos, self.columnas = agrupar(self.horas, clases)
        self.varios = len({f["codigo_grupo"] for f in clases}) > 1
        self.dibujar()
        self.tabla.yview_moveto(0)
        self.tabla.xview_moveto(0)
