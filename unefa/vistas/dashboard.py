"""Panel de planificación contextualizado por carrera y período."""

import tkinter as tk
from tkinter import ttk

from unefa.conexion import consultar
from unefa.horarios import estado_visible, versiones
from unefa.vistas.interfaz import (AZUL_CLARO, AZUL_REY, BLANCO, BORDE, DORADO, FUENTE, SECUNDARIO,
                      TEXTO, fondo_institucional, icono)
from unefa.vistas.planificacion import verificar_migracion
from unefa.vistas.preparacion import diagnostico


ESTADOS = {
    "Borrador": ("#F1F3F8", "#465674"),
    "Revisado": ("#FFF3D9", "#6F4713"),
    "Publicado": ("#E3F6EC", "#185F43"),
}


def pasos_planificacion(contexto, datos, filas, espacios, recientes):
    con_secciones = bool(filas)
    pensum = datos["materias"] > 0 and all(f["nombre_asignatura"] for f in filas)
    docentes = datos["docentes"] > 0 and all(f["habilitados"] for f in filas if f["nombre_asignatura"])
    materias = con_secciones and all(f["id_ms"] for f in filas)
    disponibilidad = con_secciones and all(f["disponibles"] for f in filas)
    aulas = (espacios["total"] > 0
             and (espacios["laboratorios"] > 0 or not any(f["horas_laboratorio"] for f in filas))
             and not any(f["destino"] in ("Aulas y laboratorios", "Asignación de aulas") for f in filas))
    validado = con_secciones and all(f["destino"] is None for f in filas)
    publicado = bool(recientes) and recientes[0]["estado"] == "Publicado"
    return [
        ("Período académico", "Períodos académicos", contexto.periodo is not None),
        ("Pensum y semestres", "Pensum" if datos["semestres"] else "Semestres", pensum),
        ("Creación de secciones", "Secciones", con_secciones),
        ("Docentes habilitados", "Docentes", docentes),
        ("Asignación de materias", "Asignación de materias", materias),
        ("Disponibilidad y carga", "Disponibilidad y carga", disponibilidad),
        ("Aulas y laboratorios", "Asignación de aulas" if contexto.usuario.administrador else "Aulas y laboratorios", aulas),
        ("Validación de datos", "Validación de datos", validado),
        ("Generación de horarios", "Generar horarios", bool(recientes)),
        ("Revisión y publicación", "Horarios generados", publicado),
    ]


def vista_dashboard(padre, contexto, navegar):
    if contexto.carrera is None:
        ttk.Label(padre, text="Registra una carrera para comenzar.", style="Muted.TLabel").pack(anchor="w")
        if contexto.usuario.administrador:
            ttk.Button(padre, text="Registrar carrera", command=lambda: navegar("Carreras")).pack(anchor="w")
        return
    try:
        verificar_migracion()
    except ValueError as error:
        ttk.Label(padre, text=str(error), style="Muted.TLabel", wraplength=660).pack(anchor="w")
        return

    datos = consultar(
        """SELECT
           (SELECT COUNT(*) FROM semestres WHERE id_carrera = %s) AS semestres,
           (SELECT COUNT(*) FROM docentes d
            JOIN estatus_docentes ed USING (id_estatus_docente)
            WHERE ed.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1) AS docentes,
           (SELECT COUNT(*) FROM secciones s JOIN semestres n USING (id_semestre)
            JOIN estatus_secciones e USING (id_estatus_seccion)
            WHERE n.id_carrera = %s AND s.id_periodo = %s AND e.estatus = 'Activo') AS secciones,
           (SELECT COUNT(*) FROM materias m JOIN semestres s USING (id_semestre)
            WHERE s.id_carrera = %s) AS materias,
           (SELECT COUNT(*) FROM horarios_maestros WHERE id_carrera = %s AND id_periodo = %s) AS versiones""",
        (contexto.carrera, contexto.carrera, contexto.periodo, contexto.carrera, contexto.carrera, contexto.periodo),
    )[0]
    filas, espacios = diagnostico(contexto)
    recientes = versiones(contexto)[:3] if contexto.periodo is not None else []
    pasos = pasos_planificacion(contexto, datos, filas, espacios, recientes)
    completos = sum(listo for _, _, listo in pasos)
    siguiente = next((i for i, paso in enumerate(pasos) if not paso[2]), None)
    cabecera = fondo_institucional(padre, 100)
    cabecera.pack(fill="x", pady=(0, 12))
    cabecera.create_text(20, 21, text="UNEFA    /    PLANIFICACIÓN ACADÉMICA", fill=DORADO,
                         font=(FUENTE, 9, "bold"), anchor="w")
    cabecera.create_text(20, 57, text="Panel principal", fill=BLANCO, font=(FUENTE, 23, "bold"), anchor="w")
    if siguiente is None:
        accion, destino = "Ver reportes", "Por sección"
    else:
        accion, destino = f"Continuar · {pasos[siguiente][0]}", pasos[siguiente][1]
    boton = ttk.Button(cabecera, text=accion, style="Primary.TButton", command=lambda d=destino: navegar(d))
    boton.place(relx=1, rely=.5, x=-18, anchor="e")

    tarjetas = ttk.Frame(padre)
    tarjetas.pack(fill="x", pady=(0, 12))
    indicadores = (
        ("docentes", "Docentes activos", "\ue77b"),
        ("secciones", "Secciones activas", "\ue902"),
        ("materias", "Materias", "\ue8f1"),
        ("versiones", "Versiones", "\ue787"),
    )
    for columna, (clave, etiqueta, glifo) in enumerate(indicadores):
        tarjetas.columnconfigure(columna, weight=1, uniform="indicadores")
        tarjeta = tk.Frame(tarjetas, bg=BLANCO, highlightbackground=BORDE, highlightthickness=1, padx=12, pady=6)
        tarjeta.grid(row=0, column=columna, sticky="nsew", padx=(0, 9 if columna < len(indicadores) - 1 else 0))
        encabezado = tk.Frame(tarjeta, bg=BLANCO)
        encabezado.pack(fill="x")
        indicador = tk.Label(encabezado, text=str(datos[clave]), bg=BLANCO, fg=TEXTO, font=(FUENTE, 20, "bold"))
        indicador.pack(side="left")
        encabezado.icono = icono(encabezado, glifo, AZUL_REY)
        if encabezado.icono:
            tk.Label(encabezado, image=encabezado.icono, bg=AZUL_CLARO, padx=5, pady=5).pack(side="right")
        destino = {"docentes": "Docentes", "secciones": "Secciones",
                   "materias": "Pensum", "versiones": "Horarios generados"}[clave]
        ttk.Button(tarjeta, text=etiqueta, style="Link.TButton",
                   command=lambda d=destino: navegar(d)).pack(anchor="w")

    guia = tk.Frame(padre, bg=BLANCO, padx=16, pady=10, highlightbackground=BORDE, highlightthickness=1)
    guia.pack(fill="x", pady=(0, 12))
    encabezado = tk.Frame(guia, bg=BLANCO)
    encabezado.pack(fill="x")
    tk.Label(encabezado, text="Progreso del período", font=(FUENTE, 14, "bold"),
             fg=TEXTO, bg=BLANCO).pack(side="left")
    tk.Label(encabezado, text=f"{completos} de {len(pasos)} pasos", font=(FUENTE, 10, "bold"),
             fg=AZUL_REY, bg=BLANCO).pack(side="right")
    pista = tk.Frame(guia, height=5, bg=AZUL_CLARO)
    pista.pack(fill="x", pady=(6, 9))
    tk.Frame(pista, bg=AZUL_REY).place(relwidth=completos/len(pasos), relheight=1)
    lista = tk.Frame(guia, bg=BLANCO)
    lista.pack(fill="x")
    for col in range(2):
        lista.columnconfigure(col, weight=1, uniform="pasos")
    for i, (nombre, destino, listo) in enumerate(pasos):
        color = "#127153" if listo else AZUL_REY if i == siguiente else SECUNDARIO
        fondo = AZUL_CLARO if i == siguiente else BLANCO
        estado = "✓" if listo else "→" if i == siguiente else "○"
        tk.Button(lista, text=f"{estado}   {i+1:02d}   {nombre}", anchor="w", cursor="hand2",
                  font=(FUENTE, 10, "bold" if i == siguiente else "normal"), bg=fondo, fg=color,
                  activebackground="#DBE7FF", activeforeground=AZUL_REY, highlightthickness=0,
                  relief="flat", bd=0, padx=7, pady=4, command=lambda d=destino: navegar(d)).grid(
                      row=i % 5, column=i // 5, sticky="ew", padx=(0, 6))

    actividad = tk.Frame(padre, bg=BLANCO, highlightbackground=BORDE, highlightthickness=1)
    actividad.pack(fill="x")
    encabezado = ttk.Frame(actividad, style="Card.TFrame", padding=(16, 4))
    encabezado.pack(fill="x")
    ttk.Label(encabezado, text="Versiones recientes", style="CardTitle.TLabel").pack(side="left")
    if contexto.periodo is not None:
        ttk.Button(encabezado, text="Abrir visor", command=lambda: navegar("Horarios generados")).pack(side="right")
    if not recientes:
        texto = ("Selecciona un período para consultar sus versiones."
                 if contexto.periodo is None else "Todavía no hay horarios para el período seleccionado.")
        tk.Label(actividad, text=texto, bg=BLANCO, fg=SECUNDARIO, font=(FUENTE, 10)).pack(
            anchor="w", padx=16, pady=(0, 14),
        )
    for version in recientes[:2]:
        tk.Frame(actividad, bg=BORDE, height=1).pack(fill="x", padx=16)
        fila = tk.Frame(actividad, bg=BLANCO, padx=16, pady=3)
        fila.pack(fill="x")
        fondo, color = ESTADOS[version["estado"]]
        tk.Label(fila, text=estado_visible(version["estado"]), bg=fondo, fg=color, font=(FUENTE, 9, "bold"),
                 padx=8, pady=2).pack(side="right")
        tk.Label(fila, text=f"#{version['id_horario_maestro']}  {version['descripcion_version']}",
                 bg=BLANCO, fg=TEXTO, font=(FUENTE, 10), anchor="w").pack(side="left", fill="x", expand=True)
