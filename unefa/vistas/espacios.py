from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo


ESPACIOS = Catalogo(
    "Aulas", "espacios", "id_espacio",
    (Campo("codigo_aula", "Código"), Campo("nombre_ubicacion", "Ubicación (ej. 1-15 o 2-09)"),
     Campo("tipo_espacio", "Tipo de espacio"),
     Campo("capacidad_normal", "Capacidad normal", "int"),
     Campo("capacidad_actual", "Capacidad actual", "int", opcional=True),
     Campo("id_estatus_espacio", "Estatus", fuente="estatus_espacio")),
    (("codigo_aula", "Código", 80), ("nombre_ubicacion", "Espacio", 180), ("nivel", "Planta", 125),
     ("tipo_espacio", "Tipo", 120),
     ("capacidad_normal", "Cap. normal", 95), ("capacidad_actual", "Cap. actual", 95), ("estatus", "Estatus", 85)),
    """SELECT e.*, s.estatus, CASE e.planta WHEN 1 THEN 'Baja' WHEN 2 THEN 'Alta'
                                  ELSE 'Sin identificar' END AS nivel
       FROM espacios e JOIN estatus_espacios s USING (id_estatus_espacio)
       WHERE LOWER(e.tipo_espacio) NOT LIKE '%laboratorio%'
       ORDER BY e.codigo_aula""",
    historico="SELECT 1 FROM celdas_horario WHERE id_espacio = %s LIMIT 1",
)


def vista_espacios(padre, contexto):
    vista_catalogo(padre, contexto, ESPACIOS)
