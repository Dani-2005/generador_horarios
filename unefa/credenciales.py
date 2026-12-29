"""Una cuenta de la aplicación por perfil de Windows y base de datos."""
import ctypes as ct
from ctypes import wintypes as wt
import os


CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168


class _Credential(ct.Structure):
    _fields_ = [
        ("Flags", wt.DWORD), ("Type", wt.DWORD),
        ("TargetName", wt.LPWSTR), ("Comment", wt.LPWSTR),
        ("LastWritten", wt.FILETIME), ("CredentialBlobSize", wt.DWORD),
        ("CredentialBlob", ct.c_void_p), ("Persist", wt.DWORD),
        ("AttributeCount", wt.DWORD), ("Attributes", ct.c_void_p),
        ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR),
    ]


def _destino():
    host = os.getenv("UNEFA_DB_HOST", "127.0.0.1")
    puerto = os.getenv("UNEFA_DB_PORT", "3306")
    base = os.getenv("UNEFA_DB_NAME", "sistema_horarios_unefa")
    return f"UNEFA/Horarios/{host}:{puerto}/{base}"


def _api():
    if os.name != "nt":
        raise OSError("Se requiere el Administrador de credenciales de Windows.")
    api = ct.WinDLL("advapi32.dll", use_last_error=True)
    puntero = ct.POINTER(_Credential)
    api.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.POINTER(puntero)]
    api.CredReadW.restype = wt.BOOL
    api.CredWriteW.argtypes = [puntero, wt.DWORD]
    api.CredWriteW.restype = wt.BOOL
    api.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
    api.CredDeleteW.restype = wt.BOOL
    api.CredFree.argtypes = [ct.c_void_p]
    api.CredFree.restype = None
    return api


def leer():
    api = _api()
    puntero = ct.POINTER(_Credential)()
    if not api.CredReadW(_destino(), CRED_TYPE_GENERIC, 0, ct.byref(puntero)):
        error = ct.get_last_error()
        if error == ERROR_NOT_FOUND:
            return None
        raise ct.WinError(error)
    try:
        dato = puntero.contents
        if not dato.UserName or not dato.CredentialBlob or not dato.CredentialBlobSize:
            return None
        clave = ct.string_at(dato.CredentialBlob, dato.CredentialBlobSize).decode("utf-16-le")
        return dato.UserName, clave
    finally:
        api.CredFree(puntero)


def guardar(usuario, clave):
    api = _api()
    contenido = ct.create_string_buffer(clave.encode("utf-16-le"))
    dato = _Credential(Type=CRED_TYPE_GENERIC, TargetName=_destino(), UserName=usuario,
                       Persist=CRED_PERSIST_LOCAL_MACHINE, CredentialBlobSize=ct.sizeof(contenido) - 1,
                       CredentialBlob=ct.addressof(contenido))
    try:
        if not api.CredWriteW(ct.byref(dato), 0):
            raise ct.WinError(ct.get_last_error())
    finally:
        ct.memset(contenido, 0, ct.sizeof(contenido))


def olvidar():
    api = _api()
    if not api.CredDeleteW(_destino(), CRED_TYPE_GENERIC, 0):
        error = ct.get_last_error()
        if error != ERROR_NOT_FOUND:
            raise ct.WinError(error)
