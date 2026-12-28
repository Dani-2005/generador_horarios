"""Carga inicial del plan diurno 2010 de Ingeniería de Sistemas."""

import csv
from dataclasses import dataclass
from pathlib import Path
import unicodedata

from unefa.conexion import transaccion


ARCHIVO = Path(__file__).resolve().parents[1] / "datos" / "pensum" / "pensum_sistemas_diurno_2010.csv"
NOMBRE_CARRERA = "Ingeniería de Sistemas"
CODIGO_CARRERA = "SIS"
NOMBRES_SISTEMAS = {"ingenieria de sistemas", "ingenieria en sistemas", "sistemas"}


def normalizar(texto):
    base = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join("".join(c for c in base if not unicodedata.combining(c)).split())


@dataclass(frozen=True)
class MateriaPensum:
    semestre: int
    codigo: str
    nombre: str
    horas: tuple[int, int, int]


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


def leer_pensum(ruta=ARCHIVO):
    materias = []
    codigos = set()
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        requeridas = {"semestre", "codigo_materia", "nombre_asignatura", "horas_teoricas",
                      "horas_practicas", "horas_laboratorio", "horas_semanales"}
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
                if codigo == "PSI-30010" and not fila["semestre"].strip() and total == 0:
                    continue
                semestre = int(fila["semestre"])
                if not codigo and semestre in (7, 8) and normalizar(nombre) in (
                    "electiva tecnica", "electiva no tecnica",
                ):
                    continue
                if not (1 <= semestre <= 8 and 1 <= len(codigo) <= 20
                        and 1 <= len(nombre) <= 150 and 1 <= total <= 127):
                    raise ValueError("La materia tiene código, semestre, nombre u horas fuera del rango permitido.")
                if codigo.casefold() in codigos:
                    raise ValueError(f"El código {codigo} está repetido.")
                codigos.add(codigo.casefold())
                materias.append(MateriaPensum(semestre, codigo, nombre, horas))
            except (AttributeError, TypeError, ValueError) as error:
                raise ValueError(f"Fila {lector.line_num} del pensum: {error}") from error
    if len(materias) != 53 or {m.semestre for m in materias} != set(range(1, 9)):
        raise ValueError("El plan diurno 2010 debe contener 53 materias con código, de 1.º a 8.º semestre.")
    return materias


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
    materias = leer_pensum()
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
        if nuevas:
            cursor.executemany(
                """INSERT INTO materias (codigo_materia, nombre_asignatura, id_semestre,
                                         horas_teoricas, horas_practicas, horas_laboratorio)
                   VALUES (%s, %s, %s, %s, %s, %s)""", nuevas,
            )
        return ResultadoPensum(nombre_carrera, len(faltantes), len(nuevas), len(materias) - len(nuevas))
