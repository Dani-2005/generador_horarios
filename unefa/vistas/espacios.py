from unefa.vistas.catalogos import Campo, Catalogo, vista_catalogo


ESPACIOS = Catalogo(
    "Espacios", "espacios", "id_espacio",
    (Campo("codigo_aula", "Código"), Campo("nombre_ubicacion", "Ubicación"),
     Campo("tipo_espacio", "Tipo (aula, laboratorio, etc.)"),
     Campo("capacidad_normal", "Capacidad normal", "int"),
     Campo("capacidad_actual", "Capacidad actual", "int", opcional=True),
     Campo("id_estatus_espacio", "Estatus", fuente="estatus_espacio")),
    (("codigo_aula", "Código", 95), ("nombre_ubicacion", "Espacio", 220), ("tipo_espacio", "Tipo", 130),
     ("capacidad_normal", "Cap. normal", 95), ("capacidad_actual", "Cap. actual", 95), ("estatus", "Estatus", 85)),
    """SELECT e.*, s.estatus FROM espacios e JOIN estatus_espacios s USING (id_estatus_espacio)
       ORDER BY e.codigo_aula""",
    historico="SELECT 1 FROM celdas_horario WHERE id_espacio = %s LIMIT 1",
)


def vista_espacios(padre, contexto):
    vista_catalogo(padre, contexto, ESPACIOS)
