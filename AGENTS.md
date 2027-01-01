# Guía de trabajo para agentes

Este archivo se aplica a todo el repositorio `generador_horarios`. El proyecto es una aplicación de escritorio para la planificación académica de la UNEFA, Núcleo Falcón, Extensión Punto Fijo. Trabaja y comunica los cambios en español.

## Instrucciones del usuario

- **Mantén los cambios en esta PC. No subas nada a GitHub hasta que el usuario lo autorice explícitamente.** Esto incluye `git push`, publicar ramas, abrir solicitudes de incorporación y subir archivos por otros medios. Pedir una modificación local no autoriza publicarla.
- Antes de editar, revisa `git status --short`. Conserva el trabajo local del usuario y de sesiones anteriores, incluidos los archivos sin seguimiento. Evita descartar cambios o sobrescribir configuraciones locales.
- No incluyas contraseñas, credenciales, datos personales de docentes ni volcados de la base local en código, documentación, pruebas o mensajes. Revisa los cambios en la configuración de conexión antes de preparar una entrega.
- Mantén esta guía al día cuando cambien las reglas de negocio, la arquitectura o las instrucciones de trabajo. Documenta los pasos de uso en `README.md`.

La carga semanal registrada debe ser positiva. La suma de bloques disponibles por docente y período no puede superar el máximo de la dedicación. Comprueba los cambios en conjunto y vuelve a validarlos en la transacción. No recortes automáticamente disponibilidades existentes.

## Mapa del proyecto

Cada materia puede ocupar como máximo cuatro bloques de 45 minutos por sección y día. Aplica el límite en el pénsum, la generación automática, los ajustes y las sustituciones.

**Prioridad obligatoria del aula base**. Cuando varias secciones compitan por el mismo salón, respeta el orden 8.º → 7.º → 6.º → 5.º → 4.º → 3.º → 2.º → 1.º. La sección del semestre superior conserva su aula base. Reorganiza primero los salones y, si hace falta, las horas de las secciones inferiores. Respeta la accesibilidad docente y el terreno de Defensa Integral. Mantén un único salón para cada sesión completa.

**Pendiente de implementación completa**. Actualmente `mejorar_continuidad` fija horas y docentes, maximiza los bloques en aula base de 8.º a 3.º y valida el resultado con el modelo completo. Todavía puede ceder el aula del semestre superior si necesita mover horas de los inferiores. Verifica especialmente el caso de 8.º D3 del martes con Tradición, Cultura y Folklore Local y el del viernes con Sistemas Avanzados de Bases de Datos.

En los reportes PDF y Excel de Defensa Integral, identifica terreno y teoría y muestra solo el aula de teoría. Al borrar una versión de horario, confirma el alcance para todas las secciones de esa versión.

La preferencia local del superadministrador `otro_horario` empieza desactivada. La búsqueda alternativa excluye la distribución de la vista previa y de todas las versiones guardadas de esa carrera y período. Distingue los horarios por sección, materia, día y bloque. Mantén las mismas reglas y conserva la propuesta anterior si la búsqueda falla.

La sesión de la aplicación mantiene las vistas previas y las búsquedas en curso por carrera y período. Al destruir la pantalla de generación, cancela solo el sondeo de Tk. Antes de guardar, comprueba la firma de los datos actuales y elimina la propuesta de memoria únicamente tras guardar con éxito o cerrar sesión.

La tabla MySQL `espacios_carrera_periodo` limita los espacios por carrera y período. Solo el superadministrador edita la asignación. Usa `ASIGNADOS` de `unefa/asignacion_aulas.py` para filtrar espacios activos en generación, validación, sustituciones y edición. Sin asignaciones se bloquea la generación. El patio de terreno queda fuera del catálogo. La importación inicial desde JSON se hace con `migrar_asignacion_aulas.py`. Los archivos locales `horas-{carrera}-{periodo}.json` contienen una referencia de horas y aulas, sin nombres. Usa la firma de los datos y vuelve a validar la referencia con CP-SAT antes de mostrarla. Si falla, busca desde cero. Mantén estos archivos fuera de Git.

Defensa Integral de la Nación I a VIII conserva una materia de cuatro bloques por sección. En `unefa/distribucion.py` se exige terreno martes o jueves de 07:00 a 08:30 y teoría en dos bloques consecutivos en otro día de lunes a sábado según disponibilidad docente. Deriva los rótulos antes de filtrar las clases.

| Ruta | Responsabilidad |
|---|---|
| `app.py`, `login.py` | Lanzadores desde la raíz |
| `unefa/app.py` | Inicio, navegación, selección de carrera y período, comandos de administración |
| `unefa/conexion.py` | MySQL, transacciones, autenticación con bcrypt, usuario y contexto |
| `unefa/credenciales.py` | Almacenamiento opcional de la cuenta en Windows |
| `unefa/secciones.py`, `unefa/vistas/secciones.py` | Códigos, creación por lotes, asignaciones y sugerencias de aula desde 3.º → 4.º. Revalidar las filas aceptadas en una transacción sin modificar el período anterior. |
| `unefa/pensum_sistemas.py`, `datos/pensum/` | Importación del pensum diurno de Sistemas |
| `unefa/vistas/menu.py`, `interfaz.py`, `dashboard.py` | Menú desplegable, componentes visuales y progreso del período |
| `unefa/vistas/preparacion.py`, `generar_horario.py` | Validación por sección y materia con causa, cantidades, acción según rol y resumen de espacios obligatorios faltantes. Generación con OR-Tools CP-SAT |
| `unefa/horarios.py` | Versiones, validaciones, ajustes de sesiones completas en una transacción, revisión y publicación |
| `unefa/sustituciones.py`, `unefa/vigencias.py` | Propuestas, aprobación y consulta de sustituciones por fecha |
| `unefa/vistas/calendario.py` | Calendario de inicio y fin de períodos académicos. Muestra DD/MM/AAAA y conserva el formato ISO al guardar. |
| `unefa/vistas/sustituciones.py`, `vigencia.py` | Solicitudes de sustitución y componente de consulta por fecha |
| `unefa/distribucion.py` | Continuidad diaria por materia, huecos de estudiantes e indicadores por propuesta |
| `unefa/vistas/visor_horarios.py`, `reportes.py` | Cuadrícula semanal compartida, listado para toda la carrera y exportación en PDF y Excel (.xlsx) con nombres por destinatario y período, sin cédulas ni identificadores internos |
| `unefa/vistas/formato_unefa.py` | Plantilla compartida de PDF y Excel para una sección, basada en el PDF de referencia de 8.º D3. Los escudos están en `unefa/recursos/membrete_*`. Las franjas nocturnas del impreso no afectan al generador. |
| `unefa/vistas/botones.py` | Estilos y transiciones de los botones. Usa `Primary.TButton` para acciones principales y `Danger.TButton` para eliminar. |
| `unefa/vistas/semana.py` | Cuadrícula semanal compartida. El generador y el visor agrupan clases contiguas. Disponibilidad mantiene cada bloque seleccionable por separado. |
| `base_de_datos/sistema_horarios_unefa.sql` | Instalación y actualización de MySQL, procedimientos y validaciones |
| `tests/` | Pruebas con `unittest` |

## Reglas académicas acordadas

- En Horarios generados, «Eliminar horario» afecta a la versión completa independientemente del filtro. Confirma el alcance y, para publicaciones, el efecto sobre la vigencia. Bloquea el período y verifica carrera, período y estado confirmado dentro de la transacción. Conserva las versiones con sustituciones vinculadas.

- Para impartir una materia se exige estatus Activo y habilitación para esa materia. Se mantienen los controles de carga, disponibilidad y accesibilidad. El campo histórico `docentes.aprobado_desarrollo_docente` se conserva por compatibilidad y no interviene en la aplicación. En instalaciones anteriores y en la demo ejecuta `python migrar_estatus_docente.py` con permisos administrativos para actualizar el procedimiento de validación semanal. La aprobación de sustituciones es independiente.

- Antes de generar, `unefa/diagnostico_reparto.py` comprueba cuántas sesiones de igual duración caben en las franjas consecutivas de los docentes. Descuenta ocupaciones externas y carga inevitable de otras materias con un único docente, excepto Defensa. Una preferencia no reserva carga. Una sugerencia para completar una franja no garantiza el horario completo.
- Si el motor demuestra que el horario es inviable, prueba cada semestre con un límite de tiempo. Prioriza repartos incompatibles con la última propuesta y solo indica que una alternativa funcionó si se comprobó en ese semestre. Los sondeos no modifican datos ni equivalen a validar la carrera completa. No atribuyas conflictos a una búsqueda que agotó el tiempo.

- Cuenta los días libres por sección de lunes a sábado. Exige al menos uno y prioriza dos. El quinto día lectivo se penaliza y el sexto se prohíbe en generación, ajustes y sustituciones. El reparto manual admite hasta cinco sesiones en días distintos.

- Para Ingeniería de Sistemas, conserva la clave interna `SIS` del pensum y usa `2630` en los códigos de sección. El formato es `07S-2630-D1` para séptimo semestre regular, Sistemas, sección diurna 1. El semestre lleva dos dígitos y va primero.
- Mantén sincronizados el CSV, la tabla de referencia `pensum_sistemas_2010` del instalador y el importador. A las 57 asignaturas semanales del PDF se suman Cultura y Comunicación (`ACT-13010`, 6.º) y Tradición, Cultura y Folklore Local (`ACT-11010`, 8.º). Cada actividad tiene 0 UC y dos bloques semanales de 45 minutos. Se programan 59 asignaturas con 214 UC. Las claves SIS-07/08-ET y ENT de las electivas son internas. El Trabajo Especial de Grado `TGR-30010` añade 10 UC sin semestre y queda fuera de `materias` y del generador. Los requisitos son informativos.
- Guarda el reparto escrito por el usuario en `materias.reparto_bloques` desde Pensum para todas las secciones y períodos. Las casillas vacías dejan NULL para automático. Cada cantidad ocupa un día distinto en cualquier orden. Al copiar secciones se consulta siempre el reparto del pénsum. La columna antigua de materia_seccion queda solo como respaldo. En bases anteriores ejecuta `python migrar_repartos.py` una vez. Defensa Integral mantiene su regla propia.
- Matemática I, II y III solo se dictan de lunes a viernes. La regla no incluye Lógica Matemática.
- Al validar la cobertura de una materia, cuenta secciones completas por docente según su carga y disponibilidad. En Defensa Integral descuenta dos bloques por docente para el terreno compartido y exige dos más por sección para la teoría, incluidos los sábados. En la generación, la preferencia por la mañana pesa más que evitar un hueco corto.
- En esta extensión se trabaja con secciones regulares `S` y diurnas `D1`, `D2`, `D3`, etc. No ofrecer `N1` ni `F1`. Una misma sección diurna puede recibir clases por la mañana y por la tarde. Los bloques de MySQL llamados `Diurno` y `Vespertino` representan esas dos franjas.
- Una sección pertenece a un semestre de una carrera y a un período. Se puede repetir `D1` en otro semestre y reutilizar el código completo en otro período. Usa los identificadores de base de datos en las relaciones y conserva el historial.
- La creación por lotes muestra los primeros números libres, incluidos en la comprobación los grupos inactivos. Revalida la selección al guardar y crea todo el lote en una transacción. Usa `completar_materias` en la misma transacción al crear o copiar secciones, guardar materias e importar el pénsum. Conserva asignaciones existentes y horarios guardados.
- Distingue habilitación del docente para una materia, preferencia de docente por sección, disponibilidad confirmada y carga semanal. Una preferencia no obliga al generador a elegir a ese docente. El generador debe asignar un único responsable por materia y sección, sin sumar la disponibilidad de varios candidatos.
- La extensión ocupa un edificio de dos plantas. La columna virtual `espacios.planta` se deriva de `nombre_ubicacion` (1-XX abajo, 2-XX arriba). El código SICEU es independiente. `docentes.requiere_planta_baja` exige planta 1 en generación, ajustes y publicación. Una planta desconocida no cumple esa condición. No guardes motivos médicos.
- Cada sesión de una materia por sección y día debe usar un único salón en todos los semestres, incluso en ajustes y sustituciones. Respeta el salón obligatorio y prohíbe cruces. Favorece reutilizar salones entre secciones en horas diferentes. Excluye el patio del recuento de espacios compartidos.
- En la segunda pasada conserva docentes y horas. Desde 3.º prioriza el aula base semanal por semestre descendente, con 1.º y 2.º flexibles. Una sesión contigua a otra que requiere planta baja debe preferir el mismo salón o planta antes que volver al aula base de arriba. Mantén accesibilidad, aulas obligatorias y patio. Si faltan recursos o tiempo, se admite una solución flexible.
- En los reportes por sección de 1.º y 2.º, el aula aparece en cada clase y los campos de aula del encabezado y la tabla inferior quedan vacíos. Desde 3.º se muestra el salón más usado y se indican las excepciones y las sesiones de materias con más de un aula. El patio de terreno no cuenta como salón.
- Exige al menos dos materias distintas por sección en cada día lectivo y una sola secuencia continua de al menos dos bloques por materia y día. Las asignaturas de un único bloque semanal (Seminario I y II) se colocan pegadas a otra clase. El bloque de 12:15 a 13:00 es lectivo. Minimiza los huecos, con un máximo de dos bloques libres consecutivos. Prioriza la mañana y evita especialmente el sábado desde las 13:00 como preferencia flexible.
- Solo las sesiones de terreno pueden compartir docente entre secciones distintas. Guarda terreno con id_espacio nulo y muestra Patio sin registrarlo ni reservar un salón. Cuenta una vez cada bloque simultáneo del profesor. Mantén sincronizados el motor, las sustituciones y la validación de MySQL mediante `celdas_horario.terreno` y `sp_validar_bloque_semanal`.
- El salón obligatorio opcional se guarda en `materia_seccion.id_aula_obligatoria`. Respétalo al generar, ajustar, copiar y publicar. Si se fija, rige para los bloques de esa asignación que utilizan salón y debe ser compatible con la accesibilidad.
- Cuando haya clases antes de las 12:15 y desde las 13:45 para la misma sección y día, exige al menos un bloque libre de 12:15 a 13:00 o de 13:00 a 13:45. Descuenta un único bloque de almuerzo de los huecos y mantén el límite de pausa total de 90 minutos.
- Genera un único horario temporal para todas las secciones. Guarda solo al pulsar **Guardar horarios**. Distingue los huecos de estudiantes de las horas muertas docentes del histórico.
- Las horas de laboratorio suman bloques normales de aula. Excluye laboratorios físicos del catálogo de aulas y la planificación. Trata un laboratorio fijo heredado como Automático mediante `AULA_FIJA` y conserva el historial. El interruptor de Pensum `materias.requiere_laboratorio` empieza apagado y es independiente de `horas_laboratorio`. Rige para todas las secciones y períodos de la materia. Penaliza cada par de clases simultáneas solo si ambas materias están marcadas en la carrera y período. Usa la misma marca vigente para los avisos y para la firma de generación. Los docentes acuerdan el uso real. Agrupa coincidencias contiguas en la generación y el visor sin bloquear el guardado ni la publicación.
- Respeta los cruces de sección, docente y aula, la disponibilidad y la accesibilidad y los horarios de otras carreras. El diagnóstico comprueba los datos de partida. El motor determina si existe un horario compatible.
- El flujo visible es **Guardado → Revisado → Publicado**. MySQL conserva el estado interno `Borrador` para las versiones editables. Los ajustes se hacen en borrador. El visor muestra el horario completo. Reportes usa el horario completo vigente, sin selectores de fecha o modalidad. Los bloques «Solo SICEU» siguen reservando aula y carga docente. Los reportes publicados permiten filtrar por sección, docente y aula o exportar toda la carrera.
- En **Gestión docente → Sustituciones docentes** ambas cuentas gestionan solicitudes en su carrera y período sobre la última publicación. Conserva intactas las celdas originales. Guarda los cambios por bloque y aplica únicamente los aprobados, con fechas inclusivas. Las vacantes conservan aula y sección. Usa motivos administrativos sin información clínica.
- Valida de nuevo el origen y los recursos al registrar y al aprobar bajo el bloqueo del período. Comprueba cada tramo de vigencia y la reincorporación. Solo el nivel 3 permite mover otras materias de las mismas secciones con confirmación. Para las demás carreras reserva la unión de los cruces y considera la carga semanal máxima simultánea.

## Permisos e interfaz

- El superadministrador puede gestionar usuarios, carreras, períodos y la planificación completa de cualquier carrera seleccionada, incluidas las secciones y la publicación de horarios.
- Cada coordinador trabaja en su carrera asignada. Mantén las comprobaciones de `Contexto`, los filtros por carrera y período y la protección de recursos compartidos al guardar. Ocultar botones por sí solo no controla el acceso.
- En **Disponibilidad y carga** edita la carga semanal y los bloques del docente juntos. Actualiza la cobertura al marcar bloques, confirma los cambios en una transacción y protege los cambios pendientes al navegar. Si la decisión de guardar o descartar pierde el foco sin respuesta, conserva la edición. Los avisos de éxito, advertencias y errores no caducan por tiempo. Evita capturar el ratón o forzar el foco al cambiar de aplicación.
- Tiempo variable se paga por hora y requiere carga por docente y período, con máximo de 10 bloques semanales. Planta incluye Medio tiempo (18), Tiempo completo (30) y Dedicación exclusiva (36). Respeta cargas menores por período en todas las carreras.
- Reúne las habilitaciones en **Docentes → Gestionar materias**. Mantén las asignaciones por sección fuera de **Disponibilidad y carga**.
- Docentes es un catálogo global. Habilita por materia del pénsum, sin asociación a carrera. Revalida carrera y semestre. Los coordinadores solo habilitan materias de su carrera y modifican disponibilidad y carga de docentes habilitados en ella. Los dos valores son comunes por docente y período. Reserva al superadministrador la edición de fichas compartidas o sin habilitaciones.
- Conserva el **Panel principal** con su guía de diez pasos y las categorías desplegables de Gestión académica, Gestión docente, Infraestructura, Planificación, Reportes y Administración. Las secciones se crean en **Gestión académica → Secciones → Crear secciones**.
- Al modificar rutas, revisa `GRUPOS` en el menú, el registro de vistas en `unefa/app.py` y los accesos desde el panel y Validación de datos. Prueba ambos roles y el tamaño mínimo de ventana de 1010 × 660.
- Usa Tkinter y ttk con el estilo institucional existente. Respeta las preferencias locales en `.preferencias/`. Programa animaciones mediante `after`, cancela las pendientes al destruir los controles y evita bloquear el hilo gráfico. La generación corre en segundo plano.
- Los interruptores de estatus docente y animaciones se aplican al guardar sus formularios. En altas, el estatus comienza en Activo. Usa los identificadores de Activo e Inactivo del catálogo de MySQL.
- Mantén visible el aviso de alcance del período en los catálogos y en Usuarios. Usa `Catalogo.por_periodo` para distinguir las secciones de los registros compartidos. La disponibilidad, la carga y la asignación de aulas se definen por período.
- Las listas `ttk.Combobox` comparten las animaciones de apertura y cierre en `unefa/vistas/interfaz.py`. En Windows se libera el foco antes del fundido de cierre. Conserva los enlaces nativos y evita registrar la animación por duplicado al cambiar de cuenta.
- En Windows, evita que el borde animado de la lista inicie el desplazamiento automático. Al girar la rueda o cerrar la lista, cancela solo su tarea `tk::ListboxAutoScan`. Comprueba con y sin animaciones en `tests/test_desplegables.py`.
- Abre los formularios modales con `dialogo` de `unefa/vistas/interfaz.py`. Se muestran centrados sobre la ventana que los abrió tras calcular su tamaño. En Windows respeta el área de trabajo del monitor de esa ventana.
- Usa `avisar_seleccion` cuando una acción requiera una fila y falte la selección. En los catálogos separa las acciones por fila de las generales, como Copiar período, que funcionan sin selección.
- Al aceptar un aviso, devuelve el foco antes de destruir la ventana. Si se guarda un registro con el catálogo filtrado, conserva el texto y vuelve al buscador. Evita forzar el foco al cambiar de aplicación.
- Reutiliza los avisos animados de `interfaz.py`. Tras guardar correctamente usa `mostrar_guardado` sobre una ventana que siga abierta. Para advertencias usa `advertir`, para errores `informar_error` y para decisiones binarias `confirmar_accion`. Cerrar una pregunta sin confirmar cancela la acción.
- Al borrar, pasa a `informar_error` el objeto con su artículo mediante `al_eliminar`. Explica los vínculos que impiden borrar en español y evita mostrar detalles internos de MySQL.
- Reutiliza `interruptor` de `unefa/vistas/interfaz.py` con los ajustes de animación de la cuenta. Si se vuelve a pulsar durante la transición, continúa desde la posición visible. En Docentes los cambios se aplican al pulsar Guardar. El interruptor global de sustituciones se aplica al instante.

## Conexión y datos locales

- La copia de demostración autorizada es `base_de_datos/demo_anonimizada.sql`. Contiene la estructura, los períodos, las asignaciones, las disponibilidades y un horario de prueba. No contiene cuentas ni bitácora. Impórtala en un esquema vacío, siguiendo el README. Conserva la separación entre esta copia anonimizada y el esquema de instalación. No publiques volcados sin revisar ni reemplaces la base local para probar la importación.
- La copia conserva disponibilidades previas al límite semanal. Antes de guardar cambios en esos registros, reduce los bloques al máximo de la dedicación. Los datos de demostración incluyen «Prueba 15 secciones» con cinco aulas y tres laboratorios históricos. Para generar de nuevo, comprueba que se hayan asignado suficientes aulas. Las preferencias locales y la memoria de generación no forman parte del SQL.

- El interruptor de sustituciones de **Administración → Configuración** es global y se guarda en `configuracion_sistema` en MySQL. Solo lo modifica un superadministrador activo. Comprueba el estado al desplegar Gestión docente y dentro de las transacciones de registro y resolución. Las consultas de horarios, los reportes y las reservas siguen considerando las sustituciones aprobadas aunque el módulo esté desactivado.

- Para MySQL local usa `127.0.0.1` por defecto. En este equipo `localhost` introducía demoras. Respeta las variables `UNEFA_DB_*` descritas en el README. Usa consultas parametrizadas, `consultar` para lecturas reutilizables por hilo y `transaccion` para operaciones atómicas.
- El interruptor «Recordar mis credenciales» se sincroniza con la cuenta guardada y se apaga al cambiar de usuario o pulsar «Olvidar cuenta». Guarda las credenciales en el Administrador de credenciales de Windows solo después de autenticar la cuenta. Vuelve a validarla al entrar. Conserva el acceso manual cuando el almacén no esté disponible. La clave de MySQL se gestiona por separado.
- La instalación local ya cuenta con períodos de demostración. No presupongas sus identificadores ni cantidades. No vuelvas a cargar el esquema o los datos de prueba para cambios de interfaz. Usa datos ficticios y pruebas aisladas o transacciones revertidas para comprobar escrituras.

### Estado local de Sistemas al 31 de diciembre de 2026

- Al aplicar el mínimo de un día libre en «Prueba 15 secciones», se agregó disponibilidad ficticia para Investigación de Operaciones el lunes de 08:30 a 09:15 y se trasladó un bloque de Circuitos Lógicos del jueves de 14:30 a 15:15 al martes de 12:15 a 13:00. Las cargas se conservaron. La prueba generó 480 bloques con dos días libres para diez secciones y uno para las otras cinco, sin guardar una versión.

Estos cambios corresponden a MySQL local. La copia SQL de demostración y los archivos de referencia del pénsum de 2010 siguen sin actualizar. Antes de reimportarlos, compara los códigos y las horas para evitar duplicados o la pérdida de ajustes.

- En 8.º se retiraron las electivas genéricas `SIS-08-ET` y `SIS-08-ENT`. Se conservaron Sistemas Avanzados de Bases de Datos (`elect`, 4 h) y Planificación y Evaluación de Proyectos (`electnot`, 3 h), con sus repartos específicos. Se trasladaron cuatro habilitaciones y se conservaron las preferencias docentes y de aula de los períodos existentes.
- El pénsum incluye Educación Física y Deporte en 1.º, Educación Física y Salud en 4.º y Cátedra Bolivariana I y II en 5.º y 6.º (`CAT01` y `CAT02`). Cada materia tiene dos bloques semanales. Se añadió `CAT02` con dos horas de teoría y se vinculó a las secciones existentes de 6.º en los distintos períodos. Se habilitó a un docente ficticio para ambas materias de Educación Física y a otro para ambas Cátedras. Las habilitaciones son globales.
- Solo en «Prueba 15 secciones» se asignaron esos docentes como preferidos, se ajustaron disponibilidades de 14 docentes ficticios y se modificaron cuatro cargas semanales. Los dos docentes anteriores quedaron con 6 h cada uno, la electiva no técnica de 7.º con 8 h de carga docente y la técnica de 8.º con 12 h.
- En ese período se eliminaron las versiones 24 y 25 y se limpió la caché anterior. Los respaldos locales están en `historico/`. La generación posterior actualizó la caché local sin guardar ni publicar una versión.
- De los 37 repartos explícitos trasladados al pénsum se conservaron 35. Matemática I (3+3) y Auditoría de Sistemas (4) quedaron en automático porque esos repartos impedían generar al extenderlos a todas las secciones. Se volvió a comprobar la generación de 480 bloques para 15 secciones sin pendientes.
- La prueba previa al traslado tuvo 117 asignaciones, cero pendientes, 15 secciones y 11 aulas asignadas. Se generaron 480 bloques (375 de mañana y 105 de tarde), con 19 huecos y cuatro cambios de aula entre clases. Ninguna sesión cambió de salón. Son resultados de esa prueba y pueden variar al regenerar.

## Ejecución y comprobaciones

Ejecuta desde la raíz del repositorio. El README explica la instalación de Python, las dependencias y MySQL 8.0.29 o posterior. Para la suite completa usa Python 3.11 o posterior con Tk disponible.

```powershell
python -m unittest discover -s tests -v
python -m compileall -q unefa
git diff --check
git status --short
```

Para iniciar la interfaz usa `python app.py --pedir-clave-db` o `python app.py` si la conexión ya está configurada. Prueba el flujo afectado además de ejecutar los tests. Informa qué cambió, qué comprobaste y cualquier limitación pendiente.
