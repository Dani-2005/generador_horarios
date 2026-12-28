"""Panel de planificación contextualizado por carrera y período."""

import tkinter as tk
from tkinter import ttk

from unefa.conexion import consultar
from unefa.horarios import versiones
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_REY, BLANCO, BORDE, DORADO, FUENTE, LEMA, SECUNDARIO,
                      TEXTO, fondo_institucional, icono)
from unefa.vistas.planificacion import verificar_migracion


ESTADOS = {
    "Borrador": ("#F1F3F8", "#465674"),
    "Revisado": ("#FFF3D9", "#6F4713"),
    "Publicado": ("#E3F6EC", "#185F43"),
}


def vista_dashboard(padre, contexto, navegar=None):
    cabecera = fondo_institucional(padre, 168)
    cabecera.pack(fill="x", pady=(0, 17))
    cabecera.create_text(22, 25, text=LEMA, fill=DORADO, font=(FUENTE, 10, "italic"), anchor="w")
    cabecera.create_text(22, 59, text="Resumen de planificación", fill=BLANCO,
                         font=(FUENTE, 25, "bold"), anchor="w")
    cabecera.create_text(23, 91, text="Coordinación académica · UNEFA Núcleo Falcón",
                         fill=AZUL_CLARO, font=(FUENTE, 10), anchor="w")
    if navegar:
        if contexto.usuario.administrador:
            accion, destino = ("Gestionar pensum", "Pensum") if contexto.carrera else ("Registrar carrera", "Carreras")
        elif contexto.periodo is None:
            accion, destino = "Registrar período", "Períodos"
        else:
            accion, destino = "Preparar período", "Preparación"
        boton = ttk.Button(cabecera, text=accion, style="Primary.TButton", command=lambda: navegar(destino))
        cabecera.create_window(23, 116, window=boton, anchor="nw")

    if contexto.carrera is None:
        ttk.Label(padre, text="Registra o selecciona una carrera para comenzar.", style="Muted.TLabel").pack(anchor="w")
        return
    try:
        verificar_migracion()
    except ValueError as error:
        ttk.Label(padre, text=str(error), style="Muted.TLabel", wraplength=660).pack(anchor="w")
        return

    datos = consultar(
        """SELECT
           (SELECT COUNT(*) FROM docentes d JOIN docentes_carreras dc USING (id_docente)
            JOIN estatus_docentes ed USING (id_estatus_docente)
            WHERE dc.id_carrera = %s AND ed.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1) AS docentes,
           (SELECT COUNT(*) FROM secciones s JOIN semestres n USING (id_semestre)
            JOIN estatus_secciones e USING (id_estatus_seccion)
            WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo') AS secciones,
           (SELECT COUNT(*) FROM materias m JOIN semestres s USING (id_semestre)
            WHERE s.id_carrera = %s) AS materias,
           (SELECT COUNT(*) FROM horarios_maestros WHERE id_carrera = %s AND id_periodo = %s) AS versiones""",
        (contexto.carrera, contexto.carrera, contexto.periodo, contexto.carrera, contexto.carrera, contexto.periodo),
    )[0]
    tarjetas = ttk.Frame(padre)
    tarjetas.pack(fill="x", pady=(0, 17))
    indicadores = (
        ("docentes", "Docentes habilitados", "\ue77b"),
        ("secciones", "Secciones activas", "\ue902"),
        ("materias", "Materias en pensum", "\ue8f1"),
        ("versiones", "Versiones del período", "\ue787"),
    )
    for columna, (clave, etiqueta, glifo) in enumerate(indicadores):
        tarjetas.columnconfigure(columna, weight=1, uniform="indicadores")
        tarjeta = tk.Frame(tarjetas, bg=BLANCO, highlightbackground=BORDE, highlightthickness=1, padx=13, pady=10)
        tarjeta.grid(row=0, column=columna, sticky="nsew", padx=(0, 9 if columna < len(indicadores) - 1 else 0))
        encabezado = tk.Frame(tarjeta, bg=BLANCO)
        encabezado.pack(fill="x")
        indicador = tk.Label(encabezado, text=str(datos[clave]), bg=BLANCO, fg=TEXTO, font=(FUENTE, 24, "bold"))
        indicador.pack(side="left")
        encabezado.icono = icono(encabezado, glifo, AZUL_REY)
        if encabezado.icono:
            tk.Label(encabezado, image=encabezado.icono, bg=AZUL_CLARO, padx=5, pady=5).pack(side="right")
        if navegar:
            destino = {"docentes": "Docentes", "secciones": "Planificación",
                       "materias": "Pensum", "versiones": "Horarios"}[clave]
            ttk.Button(tarjeta, text=etiqueta, style="Link.TButton",
                       command=lambda d=destino: navegar(d)).pack(anchor="w")
        else:
            ttk.Label(tarjeta, text=etiqueta, style="Card.TLabel").pack(anchor="w")

    actividad = tk.Frame(padre, bg=BLANCO, highlightbackground=BORDE, highlightthickness=1)
    actividad.pack(fill="x")
    encabezado = ttk.Frame(actividad, style="Card.TFrame", padding=(16, 8))
    encabezado.pack(fill="x")
    ttk.Label(encabezado, text="Versiones recientes", style="CardTitle.TLabel").pack(side="left")
    if navegar and contexto.periodo is not None:
        ttk.Button(encabezado, text="Abrir visor", command=lambda: navegar("Horarios")).pack(side="right")
    recientes = versiones(contexto)[:3] if contexto.periodo is not None else []
    if not recientes:
        texto = ("Selecciona un período para consultar sus versiones."
                 if contexto.periodo is None else "Todavía no hay horarios para el período seleccionado.")
        tk.Label(actividad, text=texto, bg=BLANCO, fg=SECUNDARIO, font=(FUENTE, 10)).pack(
            anchor="w", padx=16, pady=(0, 14),
        )
    for version in recientes:
        tk.Frame(actividad, bg=BORDE, height=1).pack(fill="x", padx=16)
        fila = tk.Frame(actividad, bg=BLANCO, padx=16, pady=7)
        fila.pack(fill="x")
        fondo, color = ESTADOS[version["estado"]]
        tk.Label(fila, text=version["estado"], bg=fondo, fg=color, font=(FUENTE, 9, "bold"),
                 padx=8, pady=2).pack(side="right")
        tk.Label(fila, text=f"#{version['id_horario_maestro']}  {version['descripcion_version']}",
                 bg=BLANCO, fg=TEXTO, font=(FUENTE, 10), anchor="w").pack(side="left", fill="x", expand=True)
