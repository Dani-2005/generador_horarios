"""Carga inicial del plan diurno 2010 de Ingeniería de Sistemas."""

import csv
from dataclasses import dataclass
from pathlib import Path
import unicodedata

from unefa.conexion import transaccion
from unefa.secciones import completar_materias


ARCHIVO = Path(__file__).resolve().parents[1] / "datos" / "pensum" / "pensum_sistemas_diurno_2010.csv"
NOMBRE_CARRERA = "Ingeniería de Sistemas"
CODIGO_CARRERA = "SIS"
NOMBRES_SISTEMAS = {"ingenieria de sistemas", "ingenieria en sistemas", "sistemas"}
ELECTIVAS = {"Electiva Técnica": "ET", "Electiva No Técnica": "ENT"}
CODIGO_CULTURA = "ACT-13010"
COMPLEMENTARIAS = {
    CODIGO_CULTURA: (6, "Cultura y Comunicación"),
    "ACT-11010": (8, "Tradición, Cultura y Folklore Local"),
}
# Teoría, práctica, laboratorio y unidades de crédito impresas en el plan.
TOTALES = ((17, 14, 0, 23), (17, 14, 5, 25), (17, 13, 5, 24), (21, 14, 6, 28),
           (22, 13, 6, 29), (23, 14, 6, 30), (24, 9, 6, 30), (21, 10, 0, 25))


def normalizar(texto):
    base = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join("".join(c for c in base if not unicodedata.combining(c)).split())


@dataclass(frozen=True)
class MateriaPensum:
    semestre: int | None
    codigo: str
    nombre: str
    horas: tuple[int, int, int]
    uc: int
    requisitos: str

    def registro(self):
        return self.codigo, self.nombre, self.semestre, *self.horas, self.uc, self.requisitos


@dataclass(frozen=True)
class ResultadoPensum:
    carrera: str
    semestres_creados: int
    materias_creadas: int
    materias_existentes: int

    def resumen(self):
        return (f"{self.carrera}\n"
                f"Semestres creados: {self.semestres_creados}\n"
                f"Materias agregadas: {self.materias_creadas}\n"
                f"Materias que ya estaban registradas: {self.materias_existentes}")


def leer_plan(ruta=ARCHIVO):
    materias = []
    codigos = set()
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        requeridas = {"semestre", "codigo_materia", "nombre_asignatura", "horas_teoricas",
                      "horas_practicas", "horas_laboratorio", "horas_semanales", "unidades_credito", "requisitos"}
        if not requeridas.issubset(lector.fieldnames or ()):
            raise ValueError("Al CSV del pensum le faltan las columnas requeridas.")
        for fila in lector:
            try:
                codigo = fila["codigo_materia"].strip()
                nombre = fila["nombre_asignatura"].strip()
                horas = (int(fila["horas_teoricas"]), int(fila["horas_practicas"]),
                         int(fila["horas_laboratorio"]))
                total = int(fila["horas_semanales"])
                if sum(horas) != total or min(horas) < 0:
                    raise ValueError("Las horas totales no coinciden con el desglose.")
                uc = int(fila["unidades_credito"])
                requisitos = fila["requisitos"].strip()
                semestre = int(fila["semestre"]) if fila["semestre"].strip() else None
                if codigo == "TGR-30010":
                    if (semestre, nombre, total, uc, requisitos) != (None, "Trabajo Especial de Grado", 0, 10, "214 UC"):
                        raise ValueError("Revisa los datos del Trabajo Especial de Grado.")
                elif semestre not in range(1, 9) or not 1 <= total <= 127:
                    raise ValueError("La materia debe tener semestre y horas semanales.")
                if not codigo and semestre in (7, 8) and nombre in ELECTIVAS:
                    codigo = f"SIS-{semestre:02d}-{ELECTIVAS[nombre]}"
                if codigo in COMPLEMENTARIAS:
                    if (semestre, nombre) != COMPLEMENTARIAS[codigo] or uc != 0 or horas != (2, 0, 0):
                        raise ValueError(f"Revisa el semestre, nombre, créditos y horas de {codigo}.")
                elif not 1 <= uc <= 10:
                    raise ValueError("Revisa las unidades de crédito.")
                if not (1 <= len(codigo) <= 20 and 1 <= len(nombre) <= 150 and len(requisitos) <= 80):
                    raise ValueError("Revisa el código, nombre, créditos y requisitos.")
                if codigo.casefold() in codigos:
                    raise ValueError(f"El código {codigo} está repetido.")
                codigos.add(codigo.casefold())
                materias.append(MateriaPensum(semestre, codigo, nombre, horas, uc, requisitos))
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError(f"Fila {lector.line_num} del pensum: {error}") from error
    claves = {f"sis-{n:02d}-{sufijo.lower()}" for n in (7, 8) for sufijo in ELECTIVAS.values()}
    claves.update(codigo.casefold() for codigo in COMPLEMENTARIAS)
    claves.add("tgr-30010")
    if len(materias) != 58 + len(COMPLEMENTARIAS) or not claves <= codigos:
        raise ValueError("Revisa las 53 materias, las cuatro electivas, las actividades complementarias y el Trabajo Especial de Grado.")
    # Las actividades complementarias del núcleo se suman a la carga impresa en el PDF.
    for n, esperado in enumerate(TOTALES, 1):
        filas = [(*m.horas, m.uc) for m in materias if m.semestre == n and m.codigo not in COMPLEMENTARIAS]
        if tuple(map(sum, zip(*filas))) != esperado:
            raise ValueError(f"Las horas o créditos del semestre {n} no coinciden con el pensum.")
    return materias


def leer_pensum(ruta=ARCHIVO):
    """Asignaturas que requieren bloques semanales."""
    return [m for m in leer_plan(ruta) if m.semestre is not None]


def _carrera_sistemas(cursor):
    cursor.execute("SELECT id_carrera, codigo_carrera, nombre_carrera FROM carreras FOR UPDATE")
    carreras = cursor.fetchall()
    candidatas = [fila for fila in carreras if normalizar(fila["nombre_carrera"]) in NOMBRES_SISTEMAS]
    if len(candidatas) > 1:
        raise ValueError("Hay más de una carrera registrada con un nombre de Ingeniería de Sistemas.")
    if candidatas:
        return candidatas[0]["id_carrera"], candidatas[0]["nombre_carrera"]
    if any(fila["codigo_carrera"].casefold() == CODIGO_CARRERA.casefold() for fila in carreras):
        raise ValueError("El código SIS ya pertenece a otra carrera.")
    cursor.execute("INSERT INTO carreras (codigo_carrera, nombre_carrera) VALUES (%s, %s)",
                   (CODIGO_CARRERA, NOMBRE_CARRERA))
    return cursor.lastrowid, NOMBRE_CARRERA


def cargar_pensum_sistemas():
    plan = leer_plan()
    materias = [m for m in plan if m.semestre is not None]
    with transaccion() as cursor:
        cursor.execute("SELECT GET_LOCK('unefa:pensum:diurno-2010:sis', 8) AS obtenido")
        if cursor.fetchone()["obtenido"] != 1:
            raise ValueError("Hay otra carga del pensum de Sistemas en curso.")
        carrera, nombre_carrera = _carrera_sistemas(cursor)

        cursor.execute("SELECT id_semestre, numero_semestre FROM semestres WHERE id_carrera = %s FOR UPDATE",
                       (carrera,))
        semestres = {fila["numero_semestre"]: fila["id_semestre"] for fila in cursor.fetchall()}
        faltantes = sorted({m.semestre for m in materias}.difference(semestres))
        for numero in faltantes:
            cursor.execute("INSERT INTO semestres (id_carrera, numero_semestre) VALUES (%s, %s)",
                           (carrera, numero))
            semestres[numero] = cursor.lastrowid

        marcas = ", ".join(["%s"] * len(materias))
        cursor.execute(
            f"""SELECT codigo_materia, nombre_asignatura, id_semestre,
                       horas_teoricas, horas_practicas, horas_laboratorio
                FROM materias WHERE codigo_materia IN ({marcas}) FOR UPDATE""",
            tuple(m.codigo for m in materias),
        )
        registradas = {fila["codigo_materia"].casefold(): fila for fila in cursor.fetchall()}
        discrepancias = []
        nuevas = []
        for materia in materias:
            existente = registradas.get(materia.codigo.casefold())
            semestre = semestres[materia.semestre]
            if existente is None:
                nuevas.append((materia.codigo, materia.nombre, semestre, *materia.horas))
                continue
            coincide = (existente["id_semestre"] == semestre
                        and normalizar(existente["nombre_asignatura"]) == normalizar(materia.nombre)
                        and (existente["horas_teoricas"], existente["horas_practicas"],
                             existente["horas_laboratorio"]) == materia.horas)
            if not coincide:
                discrepancias.append(materia.codigo)
        if discrepancias:
            codigos = ", ".join(discrepancias)
            raise ValueError(f"La carga se canceló. Revisa estos códigos con datos distintos: {codigos}.")
        cursor.executemany(
            """INSERT INTO pensum_sistemas_2010
               (codigo, asignatura, semestre, teoria, practica, laboratorio, uc, requisitos)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) AS nuevo
               ON DUPLICATE KEY UPDATE asignatura=nuevo.asignatura, semestre=nuevo.semestre,
               teoria=nuevo.teoria, practica=nuevo.practica, laboratorio=nuevo.laboratorio,
               uc=nuevo.uc, requisitos=nuevo.requisitos""",
            [m.registro() for m in plan],
        )
        if nuevas:
            cursor.executemany(
                """INSERT INTO materias (codigo_materia, nombre_asignatura, id_semestre,
                                         horas_teoricas, horas_practicas, horas_laboratorio)
                   VALUES (%s, %s, %s, %s, %s, %s)""", nuevas,
            )
        for numero in sorted({m.semestre for m in materias}):
            completar_materias(cursor, semestres[numero])
        return ResultadoPensum(nombre_carrera, len(faltantes), len(nuevas), len(materias) - len(nuevas))
