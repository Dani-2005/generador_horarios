"""Vista previa y descarga de horarios publicados."""

import csv
from tkinter import filedialog, ttk
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from unefa.horarios import celdas, versiones
from unefa.vistas.vigencia import SelectorFecha
from unefa.vistas.interfaz import mostrar_guardado
from unefa.vistas.interfaz import AZUL_OSCURO, AZUL_CLARO, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.visor_horarios import VISTAS, hora
from unefa.vistas.planificacion import verificar_migracion


ENCABEZADOS = ("Día", "Bloque", "Sección", "Asignatura", "Docente", "Espacio")


DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado")


def cuadricula(filas):
    semana = {}
    for f in filas:
        franja = (f["hora_inicio"], f["hora_fin"])
        dias = semana.setdefault(franja, [""] * len(DIAS))
        indice = f["id_dia"] - 1
        clase = f"{f.get('nombre_clase', f['nombre_asignatura'])} · {f['codigo_grupo']} · {f['docente']} · {f['codigo_aula']}"
        dias[indice] = " / ".join(filter(None, (dias[indice], clase)))
    return [(f"{hora(a)}–{hora(b)}", *dias) for (a,b), dias in sorted(semana.items())]


def exportar_pdf(ruta, version, datos, encabezados=ENCABEZADOS):
    estilos = getSampleStyleSheet()
    celda = estilos["BodyText"]
    celda.fontSize = 8
    celda.leading = 10
    doc = SimpleDocTemplate(ruta, pagesize=landscape(A4), leftMargin=28, rightMargin=28,
                            topMargin=26, bottomMargin=26)
    filas = [encabezados]
    filas.extend([Paragraph(escape(str(v)), celda) for v in fila] for fila in datos)
    anchos = [75, 83, 85, 208, 190, 68] if encabezados == ENCABEZADOS else [72] + [115] * 6
    grilla = Table(filas, colWidths=anchos, repeatRows=1)
    grilla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(AZUL_OSCURO)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(AZUL_CLARO)]),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    doc.build([
        Paragraph("UNEFA · Núcleo Falcón · Extensión Punto Fijo", estilos["Title"]),
        Paragraph(escape(version), estilos["Heading2"]), Spacer(1, 12), grilla,
    ])


def destinatarios_reporte(filas, tipo):
    opciones = {}
    for f in filas:
        if tipo == "sección":
            opciones[f["codigo_grupo"]] = ("id_seccion", f["id_seccion"])
        elif tipo == "docente" and f["id_docente"] is not None:
            opciones[f"{f['docente']} · {f['cedula']}"] = ("id_docente", f["id_docente"])
        elif tipo == "aula" and f["id_espacio"] is not None:
            opciones[f["codigo_aula"]] = ("id_espacio", f["id_espacio"])
    return {**dict(sorted(opciones.items())), "Toda la carrera": (None, None)}


def vista_reportes(padre, contexto, tipo="sección", presencial=True):
    titulo(padre, f"Reporte por {tipo}", "Exporta una cuadrícula semanal o el listado de toda la carrera en PDF o CSV.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    verificar_migracion()
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 10))
    selector = ttk.Combobox(barra, state="readonly", width=36)
    selector.pack(side="left", padx=(0, 8))
    ids = opciones(selector, ((v["id_horario_maestro"], f"#{v['id_horario_maestro']} · {v['descripcion_version']}")
                             for v in versiones(contexto, publicadas=True)))
    consulta = SelectorFecha(padre, contexto, lambda: cargar())
    filtro = ttk.Frame(padre)
    filtro.pack(fill="x", pady=(0,8))
    ttk.Label(filtro, text=tipo.capitalize()).pack(side="left", padx=(0, 8))
    destino = ttk.Combobox(filtro, state="readonly", width=39)
    destino.pack(side="left", padx=(0, 8))
    modalidad = ttk.Combobox(filtro, state="readonly", values=VISTAS, width=26)
    modalidad.current(int(presencial))
    modalidad.pack(side="left")
    destinatarios = {}
    almacen = []
    anchuras = (105, 105, 100, 215, 200, 85)
    marco, vista = tabla(padre, tuple((str(i), nombre, ancho)
                                    for i, (nombre, ancho) in enumerate(zip(ENCABEZADOS, anchuras))))
    marco.pack(fill="both", expand=True)
    datos = []
    visibles = []
    estado = ttk.Label(padre, text="")
    estado.pack(anchor="w", pady=(6, 0))

    def filtrar(*_):
        campo, valor = destinatarios.get(destino.get(), (None,None))
        seleccion = [f for f in almacen if campo is None or f[campo] == valor]
        visibles[:] = [f for f in seleccion if modalidad.current() == 0 or f["presencial"]]
        datos[:] = [
            (f["nombre_dia"], f"{hora(f['hora_inicio'])}–{hora(f['hora_fin'])}", f["codigo_grupo"],
             f.get("nombre_clase", f["nombre_asignatura"]), f["docente"], f["codigo_aula"])
            for f in visibles
        ]
        llenar(vista, enumerate(datos))
        estado.config(text=f"{len(datos)} de {len(seleccion)} bloques oficiales  ·  {modalidad.get()}"
                      if seleccion else "No hay horarios publicados para la selección actual.")
        for boton in (pdf, csv_boton):
            boton.state(["!disabled"] if datos else ["disabled"])

    def cargar(*_):
        pk = ids.get(selector.get())
        almacen[:] = celdas(contexto, pk, consulta.fecha, consulta.original) if pk else []
        destinatarios.clear()
        destinatarios.update(destinatarios_reporte(almacen, tipo))
        destino.configure(values=list(destinatarios))
        if destino.get() not in destinatarios:
            destino.current(0)
        filtrar()

    def descargar(formato):
        nombre = "SICEU" if modalidad.current() == 0 else "Presencial"
        campo, pk = destinatarios[destino.get()]
        grupo = f"{tipo}_{pk}" if campo else "carrera"
        ruta = filedialog.asksaveasfilename(parent=padre, defaultextension=f".{formato}",
                                            initialfile=f"{nombre}_{ids[selector.get()]}_{grupo}_{consulta.etiqueta}.{formato}",
                                            filetypes=[(formato.upper(), f"*.{formato}")])
        if not ruta:
            return
        try:
            filas = cuadricula(visibles) if campo else datos
            columnas = ("Bloque", *DIAS) if campo else ENCABEZADOS
            if formato == "pdf":
                exportar_pdf(ruta, f"{modalidad.get()} · {selector.get()} · {destino.get()} · {consulta.etiqueta}", filas, columnas)
            else:
                with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
                    escritor = csv.writer(archivo, delimiter=";")
                    escritor.writerow(columnas)
                    escritor.writerows(filas)
        except OSError as error:
            informar_error(padre, error)
            return
        mostrar_guardado(padre, titulo="Reporte guardado", mensaje=ruta)

    pdf = ttk.Button(barra, text="Exportar PDF", style="Primary.TButton", command=lambda: descargar("pdf"))
    pdf.pack(side="left", padx=4)
    csv_boton = ttk.Button(barra, text="Exportar CSV", command=lambda: descargar("csv"))
    csv_boton.pack(side="left", padx=4)
    selector.bind("<<ComboboxSelected>>", cargar)
    destino.bind("<<ComboboxSelected>>", filtrar)
    modalidad.bind("<<ComboboxSelected>>", filtrar)
    cargar()
