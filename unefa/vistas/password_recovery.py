from unefa.vistas.interfaz import advertir


def abrir_recuperacion(padre):
    advertir(
        "Ayuda de acceso", "Contacta al superadministrador de la aplicación para restablecer el acceso.",
        parent=padre,
    )
