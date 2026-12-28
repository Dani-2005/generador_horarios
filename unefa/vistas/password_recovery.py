from tkinter import messagebox


def abrir_recuperacion(padre):
    messagebox.showinfo(
        "Ayuda de acceso", "Contacta al superadministrador de la aplicación para restablecer el acceso.",
        parent=padre,
    )
