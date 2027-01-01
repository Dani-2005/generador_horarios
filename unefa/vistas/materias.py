from dataclasses import replace
from tkinter import ttk

from mysql.connector import Error

from unefa.conexion import consultar
from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo
from unefa.vistas.interfaz import confirmar_accion, mostrar_guardado
from unefa.vistas.interfaz import informar_error
from unefa.pensum_sistemas import cargar_pensum_sistemas


MATERIAS = Catalogo(
    "Pensum y materias", "materias", "id_materia",
    (Campo("codigo_materia", "Código"), Campo("nombre_asignatura", "Asignatura"),
     Campo("id_semestre", "Semestre", fuente="semestre"),
     Campo("horas_teoricas", "Horas teóricas", "int"),
     Campo("horas_practicas", "Horas prácticas", "int"),
     Campo("horas_laboratorio", "Horas de laboratorio", "int"),
     Campo("reparto_bloques", "Dividir horas de materia", "reparto", opcional=True),
     Campo("requiere_laboratorio", "¿Requiere salón de laboratorio?", "bool")),
    (("codigo_materia", "Código", 95), ("nombre_asignatura", "Asignatura", 230),
     ("numero_semestre", "Semestre", 82), ("horas_teoricas", "Teoría", 72),
     ("horas_practicas", "Práctica", 72), ("horas_laboratorio", "Lab.", 72),
     ("horas_semanales", "Total", 72), ("reparto", "Reparto", 110), ("usa_lab", "Requiere lab.", 112)),
    """SELECT m.*, s.numero_semestre, IF(m.requiere_laboratorio, 'Sí', 'No') AS usa_lab
       FROM materias m JOIN semestres s USING (id_semestre)
       WHERE s.id_carrera = %s ORDER BY s.numero_semestre, m.nombre_asignatura""",
    True, "SELECT 1 FROM celdas_horario WHERE id_materia = %s LIMIT 1",
    ayuda_formulario="Actívalo para evitar cruces con otras materias que usan laboratorio. "
                     "Se aplica a todas las secciones y períodos. El horario mantiene el aula normal.",
)


SISTEMAS = replace(
    MATERIAS,
    nombre="Pensum de Sistemas · Diurno 2010",
    columnas=(*MATERIAS.columnas[:3], ("horas_teoricas", "T", 38), ("horas_practicas", "P", 38),
              ("horas_laboratorio", "L", 38), ("horas_semanales", "Total", 50),
              ("reparto", "Reparto", 110), ("uc", "UC", 42), ("usa_lab", "Requiere lab.", 112), ("requisitos", "Requisitos", 176)),
    consulta="""SELECT m.*, s.numero_semestre, IF(m.requiere_laboratorio, 'Sí', 'No') AS usa_lab,
                       p.uc, p.requisitos
                FROM materias m JOIN semestres s USING (id_semestre)
                LEFT JOIN pensum_sistemas_2010 p ON p.codigo=m.codigo_materia AND p.semestre=s.numero_semestre
                WHERE s.id_carrera=%s ORDER BY s.numero_semestre, m.nombre_asignatura""",
)


def vista_materias(padre, contexto, recargar=None, *, ajustes=None):
    if contexto.usuario.administrador and recargar:
        barra = ttk.Frame(padre)
        barra.pack(fill="x", pady=(0, 10))

        def cargar_plan():
            confirma = confirmar_accion(
                "Pensum diurno 2010",
                "¿Cargar las 59 asignaturas de Sistemas, incluidas las dos actividades complementarias y las cuatro electivas, "
                "junto con la referencia del Trabajo Especial de Grado?",
                parent=padre,
            )
            if not confirma:
                return
            try:
                resultado = cargar_pensum_sistemas()
            except (Error, OSError, ValueError) as error:
                informar_error(padre, error)
                return
            recargar()
            mostrar_guardado(padre, mensaje=resultado.resumen())

        ttk.Button(barra, text="Cargar pensum de Sistemas", style="Primary.TButton", command=cargar_plan).pack(side="right")
    sistemas = consultar("SELECT 1 FROM carreras WHERE id_carrera=%s AND codigo_carrera='SIS'", (contexto.carrera,))
    if sistemas:
        grado = consultar("""SELECT codigo, asignatura, uc, requisitos,
                             (SELECT SUM(uc) FROM pensum_sistemas_2010) AS total
                             FROM pensum_sistemas_2010 WHERE codigo='TGR-30010'""")
        if grado:
            g = grado[0]
            ttk.Label(padre, style="Muted.TLabel", wraplength=680, text=(
                f"{g['codigo']} · {g['asignatura']} · {g['uc']} UC · Requiere {g['requisitos']} · Sin horario semanal\n"
                f"Plan completo de {g['total']} UC. Las claves SIS- de las electivas son internas."
            )).pack(side="bottom", anchor="w", pady=(8, 0))
    vista_catalogo(padre, contexto, SISTEMAS if sistemas else MATERIAS, ajustes=ajustes)
