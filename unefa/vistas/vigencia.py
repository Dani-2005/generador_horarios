"""Consulta de la semana tipo vigente en una fecha del período."""
from datetime import date
from tkinter import ttk

from unefa.vigencias import limites
from unefa.vistas.interfaz import informar_error


def leer_fecha(texto):
    try:
        return date.fromisoformat(texto.strip())
    except ValueError:
        raise ValueError("Escribe la fecha con el formato AAAA-MM-DD.") from None


class SelectorFecha:
    def __init__(self, padre, contexto, recargar):
        inicio, fin = limites(contexto)
        self.fecha = min(max(date.today(), inicio), fin)
        self.original = False
        barra = ttk.Frame(padre)
        barra.pack(fill="x", pady=(0, 8))
        ttk.Label(barra, text="Fecha de consulta").pack(side="left")
        entrada = ttk.Entry(barra, width=12)
        entrada.insert(0, self.fecha.isoformat())
        entrada.pack(side="left", padx=8)
        estado = ttk.Label(barra)

        def aplicar(evento=None, original=False):
            try:
                fecha = self.fecha if original else leer_fecha(entrada.get())
                if not inicio <= fecha <= fin:
                    raise ValueError(f"Elige una fecha entre {inicio} y {fin}.")
            except ValueError as error:
                informar_error(padre, error)
                return
            self.fecha, self.original = fecha, original
            recargar()
            estado.config(text=self.etiqueta)

        entrada.bind("<Return>", aplicar)
        ttk.Button(barra, text="Consultar", command=aplicar).pack(side="left")
        ttk.Button(barra, text="Ver original", command=lambda: aplicar(original=True)).pack(side="left", padx=8)
        estado.config(text=self.etiqueta)
        estado.pack(side="left")

    @property
    def etiqueta(self):
        return "Original" if self.original else f"Vigente al {self.fecha}"
