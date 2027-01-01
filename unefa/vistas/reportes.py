"""Vista previa y descarga de horarios publicados."""

import re
from tkinter import filedialog, ttk
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from unefa.horarios import celdas, versiones
from unefa.vistas.formato_unefa import exportar_seccion
from unefa.vistas.interfaz import mostrar_guardado
from unefa.vistas.interfaz import AZUL_OSCURO, AZUL_CLARO, informar_error, llenar, opciones, tabla, titulo
from unefa.vistas.semana import DIAS, HorarioSemanal, hora
from unefa.vistas.planificacion import verificar_migracion


ENCABEZADOS = ("Día", "Bloque", "Sección", "Asignatura", "Docente", "Espacio")


def espacio(fila):
    if fila.get("terreno"):
        return ""
    return fila.get("nombre_ubicacion") or fila["codigo_aula"]


def cuadricula(filas):
    semana = {}
    for f in filas:
        franja = (f["hora_inicio"], f["hora_fin"])
        dias = semana.setdefault(franja, [""] * len(DIAS))
        indice = f["id_dia"] - 1
        clase = f"{f.get('nombre_clase', f['nombre_asignatura'])} · {f['codigo_grupo']} · {f['docente']}"
        if aula := espacio(f):
            clase += f" · {aula}"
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


def exportar_excel(ruta, version, datos, encabezados=ENCABEZADOS):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from textwrap import wrap

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Horario"
    listado = encabezados == ENCABEZADOS
    anchos = (16, 18, 19, 46, 32, 20) if listado else (17,) + (28,) * len(DIAS)
    for i, ancho in enumerate(anchos, 1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(anchos))
    hoja["A1"] = f"UNEFA · {version}"
    hoja.append(encabezados)
    for fila in datos:
        hoja.append(fila)
    for n, fila in enumerate(hoja.rows, 1):
        fondo = AZUL_OSCURO if n <= 2 else AZUL_CLARO if n % 2 == 0 else "#FFFFFF"
        lineas = 1
        for celda, ancho in zip(fila, anchos):
            if isinstance(celda.value, str):
                celda.data_type = "s"
                if n > 2:
                    lineas = max(lineas, len(wrap(celda.value, ancho - 4)))
            celda.fill = PatternFill("solid", fgColor=fondo.lstrip("#"))
            celda.font = Font(name="Calibri", size=11, bold=n <= 2, color="FFFFFF" if n <= 2 else "14284B")
            celda.alignment = Alignment(horizontal="left" if listado and n > 2 else "center",
                                        vertical="center", wrap_text=True)
        hoja.row_dimensions[n].height = min(409, 12 + 16 * lineas)
    hoja.freeze_panes = "B3"
    if listado:
        hoja.auto_filter.ref = f"A2:F{hoja.max_row}"
    hoja.print_title_rows = "1:2"
    hoja.page_setup.orientation = "landscape"
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0 if listado else 1
    libro.save(ruta)


def nombre_reporte(version, campo, fila, formato):
    if campo == "id_seccion":
        destino = fila["codigo_grupo"]
    elif campo == "id_docente":
        destino = f"Docente {fila['docente']}"
    elif campo == "id_espacio":
        destino = f"Aula {espacio(fila)}"
    else:
        destino = version["nombre_carrera"]
    nombre = f"Horario - {destino} - {version['nombre_periodo']}"
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", nombre)
    return f"{' '.join(nombre.split())[:180].rstrip(' .')}.{formato}"


def destinatarios_reporte(filas, tipo):
    opciones = {}
    for f in filas:
        if tipo == "sección":
            opciones[f["codigo_grupo"]] = ("id_seccion", f["id_seccion"])
        elif tipo == "docente" and f["id_docente"] is not None:
            opciones[f"{f['docente']} · {f['cedula']}"] = ("id_docente", f["id_docente"])
        elif tipo == "aula" and f["id_espacio"] is not None:
            nombre = espacio(f)
            etiqueta = nombre if nombre == f["codigo_aula"] else f"{nombre} · {f['codigo_aula']}"
            opciones[etiqueta] = ("id_espacio", f["id_espacio"])
    return {**dict(sorted(opciones.items())), "Toda la carrera": (None, None)}


def vista_reportes(padre, contexto, tipo="sección"):
    titulo(padre, f"Reporte por {tipo}", "Exporta una cuadrícula semanal o el listado de toda la carrera en PDF o Excel.")
    if contexto.carrera is None or contexto.periodo is None:
        ttk.Label(padre, text="Selecciona la carrera y el período académico.").pack(anchor="w")
        return
    verificar_migracion()
    barra = ttk.Frame(padre)
    barra.pack(fill="x", pady=(0, 10))
    selector = ttk.Combobox(barra, state="readonly", width=36)
    selector.pack(side="left", padx=(0, 8))
    publicadas = {v["id_horario_maestro"]: v for v in versiones(contexto, publicadas=True)}
    ids = opciones(selector, ((pk, f"#{pk} · {v['descripcion_version']}") for pk, v in publicadas.items()))
    filtro = ttk.Frame(padre)
    filtro.pack(fill="x", pady=(0,8))
    ttk.Label(filtro, text=tipo.capitalize()).pack(side="left", padx=(0, 8))
    destino = ttk.Combobox(filtro, state="readonly", width=39)
    destino.pack(side="left", padx=(0, 8))
    destinatarios = {}
    almacen = []
    anchuras = (105, 105, 100, 215, 200, 85)
    panel = ttk.Frame(padre)
    panel.pack(fill="both", expand=True)
    semana = HorarioSemanal(panel)
    marco, vista = tabla(panel, tuple((str(i), nombre, ancho)
                                    for i, (nombre, ancho) in enumerate(zip(ENCABEZADOS, anchuras))))
    datos = []
    visibles = []
    estado = ttk.Label(padre, text="")
    estado.pack(anchor="w", pady=(6, 0))

    def filtrar(*_):
        campo, valor = destinatarios.get(destino.get(), (None,None))
        visibles[:] = [f for f in almacen if campo is None or f[campo] == valor]
        datos[:] = [
            (f["nombre_dia"], f"{hora(f['hora_inicio'])}–{hora(f['hora_fin'])}", f["codigo_grupo"],
             f.get("nombre_clase", f["nombre_asignatura"]), f["docente"], espacio(f))
            for f in visibles
        ]
        if campo:
            marco.pack_forget()
            semana.pack(fill="both", expand=True)
            semana.mostrar(visibles)
        else:
            semana.pack_forget()
            marco.pack(fill="both", expand=True)
            llenar(vista, enumerate(datos))
        estado.config(text=f"{len(datos)} bloques"
                      if datos else "No hay horarios publicados para la selección actual.")
        for boton in (pdf, excel_boton):
            boton.state(["!disabled"] if datos else ["disabled"])

    def cargar(*_):
        pk = ids.get(selector.get())
        almacen[:] = celdas(contexto, pk) if pk else []
        destinatarios.clear()
        destinatarios.update(destinatarios_reporte(almacen, tipo))
        destino.configure(values=list(destinatarios))
        if destino.get() not in destinatarios:
            destino.current(0)
        filtrar()

    def descargar(formato):
        campo, _ = destinatarios[destino.get()]
        version = publicadas[ids[selector.get()]]
        ruta = filedialog.asksaveasfilename(parent=padre, defaultextension=f".{formato}",
                                            initialfile=nombre_reporte(version, campo, visibles[0], formato),
                                            filetypes=[(formato.upper(), f"*.{formato}")])
        if not ruta:
            return
        try:
            if campo == "id_seccion":
                exportar_seccion(ruta, formato, version, visibles)
            else:
                filas = cuadricula(visibles) if campo else datos
                columnas = ("Bloque", *DIAS) if campo else ENCABEZADOS
                exportar = exportar_pdf if formato == "pdf" else exportar_excel
                exportar(ruta, f"{selector.get()} · {destino.get()}", filas, columnas)
        except (OSError, ValueError) as error:
            informar_error(padre, error)
            return
        mostrar_guardado(padre, titulo="Reporte guardado", mensaje=ruta)

    pdf = ttk.Button(barra, text="Exportar PDF", style="Primary.TButton", command=lambda: descargar("pdf"))
    pdf.pack(side="left", padx=4)
    excel_boton = ttk.Button(barra, text="Exportar Excel", command=lambda: descargar("xlsx"))
    excel_boton.pack(side="left", padx=4)
    selector.bind("<<ComboboxSelected>>", cargar)
    destino.bind("<<ComboboxSelected>>", filtrar)
    cargar()
