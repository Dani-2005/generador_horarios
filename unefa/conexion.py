"""Conexión y contexto de trabajo de la aplicación UNEFA."""

import os
from contextlib import contextmanager
from dataclasses import dataclass

import bcrypt
import mysql.connector


def conectar():
    return mysql.connector.connect(
        host=os.getenv("UNEFA_DB_HOST", "localhost"),
        port=int(os.getenv("UNEFA_DB_PORT", "3306")),
        user=os.getenv("UNEFA_DB_USER", "root"),
        password=os.getenv("UNEFA_DB_PASSWORD", ""),
        database=os.getenv("UNEFA_DB_NAME", "sistema_horarios_unefa"),
        connection_timeout=5,
    )


@contextmanager
def transaccion():
    with conectar() as conexion:
        with conexion.cursor(dictionary=True, buffered=True) as cursor:
            try:
                yield cursor
                conexion.commit()
            except BaseException:
                conexion.rollback()
                raise


def consultar(sql, parametros=()):
    with transaccion() as cursor:
        cursor.execute(sql, parametros)
        return cursor.fetchall()


def escribir(sql, parametros=()):
    with transaccion() as cursor:
        cursor.execute(sql, parametros)
        return cursor.lastrowid


@dataclass(frozen=True)
class Usuario:
    id: int
    nombre: str
    rol: str
    carrera: int | None

    @property
    def administrador(self):
        return self.rol == "Superadministrador"


@dataclass(frozen=True)
class Contexto:
    usuario: Usuario
    carrera: int | None
    periodo: int | None

    def __post_init__(self):
        if not self.usuario.administrador and self.usuario.carrera != self.carrera:
            raise ValueError("La carrera no corresponde a tu cuenta.")


def autenticar(nombre, clave):
    filas = consultar(
        "SELECT id_usuario, username, password_hash, rol, id_carrera "
        "FROM usuarios WHERE username = %s AND activo = 1", (nombre,),
    )
    if not filas:
        return None
    fila = filas[0]
    try:
        valido = bcrypt.checkpw(clave.encode(), fila["password_hash"].encode())
    except ValueError:
        return None
    if valido:
        return Usuario(fila["id_usuario"], fila["username"], fila["rol"], fila["id_carrera"])
    return None


def crear_usuario(nombre, correo, clave, rol, carrera=None):
    if not nombre.strip() or "@" not in correo or len(clave) < 12 or len(clave.encode()) > 72:
        raise ValueError("Indica un usuario, un correo válido y una clave de 12 caracteres a 72 bytes.")
    password_hash = bcrypt.hashpw(clave.encode(), bcrypt.gensalt()).decode()
    with transaccion() as cursor:
        cursor.execute(
            "INSERT INTO usuarios (username, email, password_hash, rol, id_carrera) "
            "VALUES (%s, %s, %s, %s, %s)",
            (nombre.strip(), correo.strip(), password_hash, rol, carrera),
        )
