"""Selector de fechas para los períodos académicos."""

from calendar import Calendar
from datetime import date
from tkinter import ttk

from unefa.vistas.interfaz import dialogo


MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
         "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")


def campo_fecha(padre, variable, inicio=None):
    def actualizar():
        valor = variable.get()
        texto = date.fromisoformat(valor).strftime("%d/%m/%Y") if valor else "Elegir fecha"
        boton.configure(text=f"{texto}     ▾")

    def abrir():
        seleccion = date.fromisoformat(variable.get()) if variable.get() else None
        limite = date.fromisoformat(inicio.get()) if inicio and inicio.get() else None
        hoy = date.today()
        referencia = max(seleccion, limite) if seleccion and limite else seleccion or limite or hoy
        anterior = boton.grab_current()
        ventana, cuerpo = dialogo(boton, "Fecha de fin" if inicio else "Fecha de inicio")
        ventana.resizable(False, False)

        def cerrar():
            ventana.destroy()
            if anterior is not None and anterior.winfo_exists():
                anterior.grab_set()
            boton.focus_set()

        def elegir(fecha):
            variable.set(fecha.isoformat())
            actualizar()
            cerrar()

        def mostrar(desplazamiento=0):
            nonlocal referencia
            anio, mes = divmod(referencia.month - 1 + desplazamiento, 12)
            referencia = date(referencia.year + anio, mes + 1, 1)
            titulo.configure(text=f"{MESES[mes]} {referencia.year}")
            semanas = Calendar().monthdayscalendar(referencia.year, referencia.month)
            for celda in celdas:
                celda.destroy()
            celdas.clear()
            for i, dia in enumerate(dia for semana in semanas for dia in semana):
                if not dia:
                    continue
                fecha = referencia.replace(day=dia)
                estilo = ("Primary.TButton" if fecha == seleccion else
                          "Soft.TButton" if fecha == hoy else "TButton")
                celda = ttk.Button(cuerpo, width=3, padding=(5, 4), text=str(dia),
                                   style=estilo, command=lambda f=fecha: elegir(f))
                if limite and fecha <= limite:
                    celda.state(["disabled"])
                celda.grid(row=2 + i // 7, column=i % 7, padx=2, pady=2, sticky="ew")
                celdas.append(celda)

        ttk.Button(cuerpo, text="‹", width=3, command=lambda: mostrar(-1)).grid(row=0, column=0)
        titulo = ttk.Label(cuerpo, anchor="center")
        titulo.grid(row=0, column=1, columnspan=5, sticky="ew")
        ttk.Button(cuerpo, text="›", width=3, command=lambda: mostrar(1)).grid(row=0, column=6)
        for i, dia in enumerate(("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")):
            ttk.Label(cuerpo, text=dia, style="Muted.TLabel").grid(row=1, column=i, pady=8)
        celdas = []
        mostrar()
        for fila in range(2, 8):
            cuerpo.rowconfigure(fila, minsize=celdas[0].winfo_reqheight() + 4)
        hoy_boton = ttk.Button(cuerpo, text="Hoy", command=lambda: elegir(hoy))
        hoy_boton.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 0))
        if limite and hoy <= limite:
            hoy_boton.state(["disabled"])
        ttk.Button(cuerpo, text="Cancelar", command=cerrar).grid(
            row=8, column=4, columnspan=3, sticky="e", pady=(8, 0))
        ventana.protocol("WM_DELETE_WINDOW", cerrar)
        ventana.bind("<Escape>", lambda _: cerrar())
        ventana.bind("<Left>", lambda _: mostrar(-1))
        ventana.bind("<Right>", lambda _: mostrar(1))

    boton = ttk.Button(padre, command=abrir)
    actualizar()
    return boton
