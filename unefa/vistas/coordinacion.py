"""Coincidencias entre materias marcadas para coordinar el laboratorio."""
from collections import defaultdict
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from unefa.vistas.interfaz import AZUL_OSCURO, FUENTE, TEXTO, dialogo
from unefa.vistas.semana import DIAS, hora


def coincidencias(filas):
    por_hora = defaultdict(list)
    for f in filas:
        if f.get("requiere_laboratorio"):
            clave = f["id_dia"], f["hora_inicio"], f["hora_fin"]
            por_hora[clave].append((f["codigo_grupo"], f["nombre_asignatura"], f["docente"]))

    tramos = []
    for (dia, inicio, fin), clases in sorted(por_hora.items()):
        if len(clases) < 2:
            continue
        clases.sort()
        if tramos and tramos[-1][0] == dia and tramos[-1][2:] == (inicio, clases):
            inicio = tramos.pop()[1]
        tramos.append((dia, inicio, fin, clases))
    return tramos


class AvisoLaboratorio(ttk.Button):
    def __init__(self, padre):
        super().__init__(padre, command=self.abrir)
        self.tramos = []

    def actualizar(self, filas):
        self.tramos = coincidencias(filas)
        if self.tramos:
            self.configure(text=f"Ver cruces de laboratorio ({len(self.tramos)})")
            self.pack(side="left", padx=10)
        else:
            self.pack_forget()

    def abrir(self):
        ventana, cuerpo = dialogo(self, "Coordinación de laboratorio")
        ttk.Label(cuerpo, wraplength=620, text=(
            "Estas materias coinciden y están marcadas para usar el laboratorio. "
            "Las clases se programan en aulas normales. Los docentes pueden acordar "
            "cuándo usar el laboratorio. Estos avisos no impiden guardar ni publicar."
        )).pack(anchor="w", pady=(0, 12))
        lista = ScrolledText(cuerpo, width=75, height=18, wrap="word", font=(FUENTE, 10),
                             fg=TEXTO, padx=12, pady=6, relief="flat")
        lista.pack(fill="both", expand=True)
        lista.tag_configure("hora", foreground=AZUL_OSCURO, font=(FUENTE, 11, "bold"),
                            spacing1=10, spacing3=4)
        for dia, inicio, fin, clases in self.tramos:
            lista.insert("end", f"{DIAS[dia-1]}  {hora(inicio)} – {hora(fin)}\n", "hora")
            for seccion, materia, docente in clases:
                lista.insert("end", f"{seccion}  ·  {materia}  ·  {docente}\n")
        lista.configure(state="disabled")
        ttk.Button(cuerpo, text="Cerrar", command=ventana.destroy).pack(anchor="e", pady=(12, 0))
        ventana.bind("<Escape>", lambda _: ventana.destroy())
