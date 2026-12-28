from tkinter import messagebox, ttk

from mysql.connector import Error

from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo
from unefa.vistas.interfaz import informar_error
from unefa.pensum_sistemas import cargar_pensum_sistemas


MATERIAS = Catalogo(
    "Pensum y materias", "materias", "id_materia",
    (Campo("codigo_materia", "Código"), Campo("nombre_asignatura", "Asignatura"),
     Campo("id_semestre", "Semestre", fuente="semestre"),
     Campo("horas_teoricas", "Horas teóricas", "int"),
     Campo("horas_practicas", "Horas prácticas", "int"),
     Campo("horas_laboratorio", "Horas de laboratorio", "int")),
    (("codigo_materia", "Código", 95), ("nombre_asignatura", "Asignatura", 230),
     ("numero_semestre", "Semestre", 82), ("horas_teoricas", "Teoría", 72),
     ("horas_practicas", "Práctica", 72), ("horas_laboratorio", "Lab.", 72),
     ("horas_semanales", "Total", 72)),
    """SELECT m.*, s.numero_semestre
       FROM materias m JOIN semestres s USING (id_semestre)
       WHERE s.id_carrera = %s ORDER BY s.numero_semestre, m.nombre_asignatura""",
    True, "SELECT 1 FROM celdas_horario WHERE id_materia = %s LIMIT 1",
)


def vista_materias(padre, contexto, recargar=None):
    if contexto.usuario.administrador and recargar:
        barra = ttk.Frame(padre)
        barra.pack(fill="x", pady=(0, 10))

        def cargar_plan():
            confirma = messagebox.askyesno(
                "Pensum diurno 2010",
                "¿Cargar las 53 materias con código del pensum diurno de Ingeniería de Sistemas?",
                parent=padre,
            )
            if not confirma:
                return
            try:
                resultado = cargar_pensum_sistemas()
            except (Error, OSError, ValueError) as error:
                informar_error(padre, error)
                return
            messagebox.showinfo("Pensum de Sistemas", resultado.resumen(), parent=padre)
            recargar()

        ttk.Button(barra, text="Cargar pensum de Sistemas", style="Primary.TButton", command=cargar_plan).pack(side="right")
    vista_catalogo(padre, contexto, MATERIAS)
