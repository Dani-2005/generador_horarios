"""Formato de horario por sección de UNEFA, compartido por PDF y Excel."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from unefa.vistas.semana import DIAS, hora

RECURSOS = Path(__file__).resolve().parents[1] / "recursos"
ESCUDOS = (RECURSOS / "membrete_izq.jpg", RECURSOS / "membrete_der.png")
ANCHOS = (12, 43, 72, 64, 64, 90, 77, 70)
MEMBRETE = """REPÚBLICA BOLIVARIANA DE VENEZUELA
MINISTERIO DEL PODER POPULAR PARA LA DEFENSA
UNIVERSIDAD NACIONAL EXPERIMENTAL POLITÉCNICA
DE LA FUERZA ARMADA BOLIVARIANA
VICERRECTORADO ACADÉMICO"""
AMARILLO = "FFC000"
GRIS = "D9D9D9"


@dataclass
class Celda:
    fila: int
    col: int
    texto: str
    ancho: int = 1
    alto: int = 1
    tam: float = 5.5
    negrita: bool = True
    fondo: str = ""
    borde: str = "cuadro"


def aulas(filas):
    pares = dict.fromkeys((f["nombre_ubicacion"], f["codigo_aula"]) for f in filas if not f["terreno"])
    return tuple(" / ".join(columna) for columna in zip(*pares)) if pares else ("", "")


def plantilla(version, filas):
    primera = filas[0]
    semestre = primera["numero_semestre"]
    sufijo = {1: "ERO", 2: "DO", 3: "ERO", 4: "TO", 5: "TO", 6: "TO", 7: "MO", 8: "VO"}.get(semestre, "º")
    rotacion = semestre <= 2
    salas = Counter((f["nombre_ubicacion"], f["codigo_aula"]) for f in filas if not f["terreno"])
    ext, siceu = salas.most_common(1)[0][0] if salas and not rotacion else ("", "")
    alturas = [33, 10, 9, 9, 9, 6, 8]
    celdas = [
        Celda(0, 0, MEMBRETE, 8, tam=5, borde="cabecera"),
        Celda(1, 0, "HORARIO DE CLASES", 8, tam=7, borde="pie"),
        Celda(2, 0, "CARRERA", 2), Celda(2, 2, version["nombre_carrera"].upper(), 6),
        Celda(3, 0, "PERÍODO", 2), Celda(3, 2, version["nombre_periodo"].upper(), 4),
        Celda(3, 6, "SEMESTRE"), Celda(3, 7, f"{semestre}{sufijo}", tam=6.5),
        Celda(4, 0, "AULA EXT.", 2), Celda(4, 2, ext, negrita=False),
        Celda(4, 3, "AULA SICEU"), Celda(4, 4, siceu, negrita=False),
        Celda(4, 5, f"SECCIÓN: {primera['codigo_grupo']}", fondo=AMARILLO),
        Celda(4, 6, "RÉGIMEN"), Celda(4, 7, "DIURNO"),
        Celda(5, 0, "", 8), Celda(6, 0, "HORA", 2),
    ]
    por_materia = defaultdict(list)
    salas_materia = defaultdict(set)
    semana = {}
    for f in filas:
        por_materia[f["id_materia"]].append(f)
        if not f["terreno"]:
            salas_materia[f["id_materia"]].add(f["id_espacio"])
        semana[f["id_dia"], f["hora_inicio"]] = f
    # El modelo impreso conserva las franjas nocturnas aunque estén vacías.
    paso = timedelta(minutes=45)
    horas = [timedelta(hours=7) + i * paso for i in range(20)]
    alturas.extend([15] * 14 + [8] * 6)
    if len(semana) != len(filas) or any(
        f["id_dia"] not in range(1, 7) or f["hora_inicio"] not in horas
        or f["hora_fin"] - f["hora_inicio"] != paso for f in filas
    ):
        raise ValueError("Hay bloques superpuestos o fuera de la cuadrícula de la UNEFA.")
    for i, inicio in enumerate(horas):
        celdas.append(Celda(7+i, 0, f"{hora(inicio)} - {hora(inicio+paso)}", 2, tam=6))
    for dia, nombre in enumerate(DIAS, 1):
        celdas.append(Celda(6, dia+1, nombre.upper()))
        anterior = None
        for i, inicio in enumerate(horas):
            f = semana.get((dia, inicio))
            clave = (f["id_materia"], f["terreno"], f["id_docente"], f["id_espacio"]) if f else None
            if clave and clave == anterior:
                celdas[-1].alto += 1
            else:
                texto = f.get("nombre_clase", f["nombre_asignatura"]).upper() if f else ""
                if f and not f["terreno"] and (
                    rotacion or len(salas_materia[f["id_materia"]]) > 1
                    or (f["nombre_ubicacion"], f["codigo_aula"]) != (ext, siceu)
                ):
                    texto += "\nAULA: " + f["nombre_ubicacion"]
                celdas.append(Celda(7+i, dia+1, texto, negrita=False))
            anterior = clave
    alturas.append(7)
    columnas = [(0, 1), (1, 3), (4, 1), (5, 1), (6, 2)]
    def fila_inferior(textos, encabezado=False):
        for (col, ancho), texto in zip(columnas, textos, strict=True):
            celdas.append(Celda(len(alturas), col, texto, ancho, tam=6 if encabezado else 5.5,
                                negrita=encabezado or col <= 1, fondo=GRIS if encabezado else ""))
        alturas.append(15 if encabezado else 10)

    fila_inferior(("Nº", "UNIDADES CURRICULARES", "AULA\nEXT.", "AULA\nSICEU", "PROFESOR"), True)
    for numero, grupo in enumerate(por_materia.values(), 1):
        profesores = dict.fromkeys(f.get("docente_completo") or f["docente"] for f in grupo)
        ubicaciones = ("", "") if rotacion else aulas(grupo)
        fila_inferior((str(numero), grupo[0]["nombre_asignatura"].upper(), *ubicaciones,
                       " / ".join(profesores).upper()))
    alturas.append(22)
    celdas.extend([Celda(len(alturas), 1, "COORDINADOR DE CARRERA", 3, borde="firma"),
                   Celda(len(alturas), 5, "RESPONSABLE ÁREA ACADÉMICA", 3, borde="firma")])
    alturas.append(10)
    return alturas, celdas


def ajustar(celda, ancho, alto):
    fuente = "Helvetica-Bold" if celda.negrita else "Helvetica"
    tam = celda.tam
    while True:
        lineas = simpleSplit(celda.texto, fuente, tam, ancho - 3)
        if len(lineas)*tam*1.1 <= alto-0.5 or tam <= 3:
            return lineas, fuente, tam
        tam -= 0.25


def imprimir_pdf(ruta, alturas, celdas):
    pdf = Canvas(ruta, pagesize=letter)
    pdf.setTitle("UNEFA · Horario de clases")
    pdf.translate(52, 710)
    escala = min(1, 670 / sum(alturas))
    pdf.scale(escala, escala)
    pdf.setLineWidth(0.45)
    for c in celdas:
        x, y = sum(ANCHOS[:c.col]), -sum(alturas[:c.fila])
        w, h = sum(ANCHOS[c.col:c.col+c.ancho]), sum(alturas[c.fila:c.fila+c.alto])
        if c.fondo:
            pdf.setFillColor("#" + c.fondo)
            pdf.rect(x, y-h, w, h, stroke=0, fill=1)
            pdf.setFillColor("black")
        if c.borde == "cuadro":
            pdf.rect(x, y-h, w, h)
        elif c.borde == "cabecera":
            pdf.rect(x, y-h-alturas[1], w, h+alturas[1])
        elif c.borde == "firma":
            pdf.line(x, y, x+w, y)
        lineas, fuente, tam = ajustar(c, w, h)
        pdf.setFont(fuente, tam)
        base = y - h/2 + (len(lineas)-1)*tam*0.55 - tam*0.35
        for i, linea in enumerate(lineas):
            pdf.drawCentredString(x+w/2, base-i*tam*1.1, linea)
    for imagen, x, ancho in zip(ESCUDOS, (51, 392), (33, 23)):
        pdf.drawImage(str(imagen), x, -36, ancho, 33, mask="auto")
    pdf.save()


def imprimir_excel(ruta, alturas, celdas):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Horario de clases"
    hoja.sheet_view.showGridLines = False
    hoja.sheet_view.zoomScale = 130
    for i, ancho in enumerate(ANCHOS, 1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho / 5.1
    for i, alto in enumerate(alturas, 1):
        hoja.row_dimensions[i].height = alto
    linea = Side(style="thin", color="000000")
    bordes = {"cuadro": Border(left=linea, right=linea, top=linea, bottom=linea),
              "firma": Border(top=linea), "cabecera": Border(left=linea, right=linea, top=linea),
              "pie": Border(left=linea, right=linea, bottom=linea)}
    for c in celdas:
        celda = hoja.cell(c.fila+1, c.col+1)
        celda.border = bordes[c.borde]
        if c.ancho > 1 or c.alto > 1:
            hoja.merge_cells(start_row=c.fila+1, start_column=c.col+1,
                             end_row=c.fila+c.alto, end_column=c.col+c.ancho)
        w, h = sum(ANCHOS[c.col:c.col+c.ancho]), sum(alturas[c.fila:c.fila+c.alto])
        lineas, _, tam = ajustar(c, w, h)
        celda.value = "\n".join(lineas)
        celda.data_type = "s"
        celda.font = Font(name="Arial", size=tam, bold=c.negrita)
        celda.alignment = Alignment(horizontal="center", vertical="center",
                                    wrap_text=len(lineas) > 1, shrink_to_fit=len(lineas) == 1)
        if c.fondo:
            celda.fill = PatternFill("solid", fgColor=c.fondo)
    for ruta_logo, ancla, ancho in zip(ESCUDOS, ("C1", "G1"), (42, 30)):
        logo = Image(str(ruta_logo))
        logo.width, logo.height = ancho, 42
        hoja.add_image(logo, ancla)
    hoja.print_area = hoja.dimensions
    hoja.page_setup.paperSize = hoja.PAPERSIZE_LETTER
    hoja.page_setup.orientation = "portrait"
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.page_setup.fitToWidth = hoja.page_setup.fitToHeight = 1
    hoja.print_options.horizontalCentered = True
    hoja.page_margins.top = 1.14
    libro.save(ruta)


def exportar_seccion(ruta, formato, version, filas):
    imprimir = imprimir_pdf if formato == "pdf" else imprimir_excel
    imprimir(ruta, *plantilla(version, filas))
