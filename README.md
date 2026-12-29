# Planificación académica UNEFA

Aplicación de escritorio para la Coordinación de Ingeniería de Sistemas de la UNEFA, Núcleo Falcón, Extensión Punto Fijo.

## Estructura del proyecto

| Ruta | Contenido |
|---|---|
| `app.py`, `login.py` | Lanzadores de la aplicación desde la raíz |
| `unefa/` | Inicio de la aplicación, conexión a MySQL, gestión de horarios y carga del pensum |
| `unefa/vistas/` | Pantallas de coordinación y administración, formularios y tema visual |
| `unefa/recursos/` | Escudo institucional |
| `datos/pensum/` | CSV del pensum diurno de Ingeniería de Sistemas |
| `base_de_datos/` | Un único script de instalación y actualización con el esquema, el pensum y los espacios de Sistemas |
| `docs/` | Consultas pendientes para la coordinación y capturas de una versión anterior |

Ejecuta los comandos de esta guía desde la raíz del proyecto.

## Inicio en Windows

1. Instala Python 3.10 o posterior y las dependencias con `python -m pip install -r requirements.txt`.
2. Instala o actualiza la base del proyecto con MySQL 8.0.29 o posterior. El script conserva las cuentas y los horarios existentes.

   ```powershell
   mysql -h 127.0.0.1 -P 3306 -u root -p --default-character-set=utf8mb4 -e "source base_de_datos/sistema_horarios_unefa.sql"
   ```
3. En la terminal de la aplicación, configura la conexión si los valores locales no coinciden. La contraseña se toma del entorno. La cuenta de conexión necesita acceso a la base, permisos sobre las tablas utilizadas y permiso de ejecución de `sp_validar_celda`.

   | Variable | Valor inicial |
   |---|---|
   | `UNEFA_DB_HOST` | `127.0.0.1` |
   | `UNEFA_DB_PORT` | `3306` |
   | `UNEFA_DB_NAME` | `sistema_horarios_unefa` |
   | `UNEFA_DB_USER` | `root` |
   | `UNEFA_DB_PASSWORD` | Vacía |

4. Si la tabla `usuarios` está vacía, ejecuta `python app.py --crear-superadmin --pedir-clave-db`. Tras introducir la clave de MySQL, crea el usuario de la aplicación con su correo y una contraseña de al menos 12 caracteres.
5. Ejecuta `python app.py --pedir-clave-db` e inicia sesión. Si ya configuraste `UNEFA_DB_PASSWORD`, puedes omitir `--pedir-clave-db`.

## Recordar la cuenta en Windows

En la pantalla de acceso, activa el interruptor **Recordar mis credenciales en esta PC** y pulsa **Entrar**. Tras validar la cuenta, la aplicación guarda el usuario y la contraseña en el Administrador de credenciales de Windows. Se recuerda una cuenta por perfil de Windows y base de datos. Esta opción es independiente de la clave de MySQL.

La siguiente vez, pulsa **Entrar** para validar la cuenta guardada. Usa **Escribir otra** para cambiar la contraseña o **Olvidar cuenta** para borrar las credenciales de este equipo. Cerrar sesión conserva la cuenta recordada. Cualquiera con acceso a tu sesión de Windows podrá entrar con ella, así que evita activarla si compartes la sesión.

## Navegación

Los formularios se abren centrados sobre la ventana desde la que los llamas. Puedes moverlos después de abrirlos.

Para editar, eliminar o realizar una acción sobre un registro, selecciona su fila en la tabla. Si falta la selección, la aplicación indica qué debes elegir y devuelve el foco a la tabla. Puedes crear registros y copiar un período sin seleccionar filas.

El **Panel principal** muestra los diez pasos de planificación para la carrera y el período elegidos. Pulsa un paso para abrir su pantalla o usa **Continuar** para ir al primer pendiente. La revisión indica si hay datos suficientes para intentar la generación. La compatibilidad final de los horarios se comprueba al generar.

Pulsa el nombre de una categoría para desplegarla. El botón **Menú** oculta la barra lateral. En **Administración → Configuración**, el superadministrador puede activar o desactivar las animaciones de los botones, el menú, las listas desplegables, los interruptores y las transiciones entre pantallas. Pulsa **Guardar preferencias** para aplicar la selección a tu cuenta en este equipo.

## Planta de los salones y accesibilidad

En **Infraestructura → Aulas y laboratorios**, escribe el número de salón en **Ubicación**. El sistema reconoce `1-15` como planta baja y `2-09` como planta alta. El campo **Código** corresponde al identificador interno. Para un laboratorio con ubicación confirmada, puedes anteponer el número al nombre, por ejemplo `1-05 Laboratorio`. Si falta el número, la planta aparece como **Sin identificar**.

En **Gestión docente → Docentes → Nuevo** o **Editar**, usa los interruptores **Aprobado por Desarrollo Docente** y **Requiere clases en planta baja**. Cada uno muestra **Sí** o **No**. Pulsa **Guardar** para aplicar los cambios. El requisito de planta baja se aplica a todas las materias y períodos de ese docente. El sistema solo acepta espacios confirmados de planta baja, incluidos los laboratorios. Los horarios ya publicados se conservan.

El generador intenta mantener el mismo salón para clases consecutivas de una sección. Si necesita cambiarlo, favorece permanecer en la misma planta. El salón base se configura en **Gestión académica → Secciones → Editar**. Las preferencias pueden ceder ante los requisitos de accesibilidad, laboratorio y disponibilidad.

## Distribución de las clases

**Defensa Integral de la Nación I a VIII** conserva cuatro bloques semanales. El generador reserva dos para **(terreno)** el martes o jueves de 07:00 a 08:30 y dos consecutivos para **(teoría)** en otro día. Si ambas sesiones coinciden con esas franjas, el martes se identifica como terreno. Los horarios anteriores que no cumplen la distribución conservan el nombre original. Genera un nuevo borrador para aplicar la regla.

Varias secciones pueden compartir docente en terreno. El horario muestra **Patio** como referencia. No hace falta registrarlo y el salón queda disponible para otras clases. El profesor acumula dos bloques por la sesión simultánea. Las clases de teoría y las demás materias conservan sus restricciones de cruces.

- Los bloques de una misma materia, sección y día deben ir seguidos. Tres bloques desde las 7:00 terminan a las 9:15. La materia puede repartirse entre varios días.
- La mañana incluye el bloque de **12:15 a 13:00**. Registra la disponibilidad de cada profesor en **Gestión docente → Disponibilidad** para que el generador pueda utilizarlo.
- Cada día de clase debe tener al menos dos materias distintas por sección. Cada materia ocupa como mínimo dos bloques seguidos ese día. Seminario I y II tienen un único bloque semanal que debe quedar inmediatamente antes o después de otra clase.
- El motor busca jornadas sin huecos y admite hasta dos bloques libres consecutivos (90 minutos) entre clases. Las horas anteriores a la primera clase y posteriores a la última quedan fuera del conteo.
- Se favorece la mañana y se penaliza especialmente el sábado desde las 13:00. Esa franja sigue disponible si la planificación lo requiere.
- Para fijar un salón, abre **Gestión docente → Asignación de materias → Materias y docentes**, elige la materia y el espacio y pulsa **Guardar asignación**. El salón es obligatorio en esa sección y período, excepto en terreno de Defensa Integral. Si hay prácticas, elige un laboratorio compatible o deja **Automático**. Al copiar el período se conserva la elección.

## Comparar propuestas

En **Planificación → Generar horarios** elige de una a tres alternativas. El resumen cuenta los bloques de mañana, tarde y huecos de todas las secciones, además de los cambios de salón entre clases consecutivas. Selecciona una sección y pulsa **Comparar** para revisar las diferencias por día y hora.

La vista previa y **Horarios generados** muestran la semana de lunes a sábado con las horas a la izquierda. Cada celda indica materia, docente y salón. Los bloques seguidos de una misma clase se agrupan y los espacios libres quedan en blanco. Pulsa **Ampliar** en la vista previa para ver la sección en una ventana más grande. En **Horarios generados**, haz clic en una clase para ver sus detalles.

Cada alternativa cambia la distribución horaria de al menos una materia. Pueden aparecer menos opciones si no existe otra distribución o se termina el tiempo de búsqueda. Solo se guarda la opción elegida al pulsar **Guardar como borrador**. Al salir o repetir la búsqueda se descartan las propuestas sin guardar.

## Pensum de Sistemas

En **Gestión académica → Pensum** puedes consultar el plan diurno de 2010 con las actividades del núcleo. Las columnas T, P y L indican horas semanales de teoría, práctica y laboratorio. UC indica unidades de crédito. Las 59 asignaturas suman 214 UC. El Trabajo Especial de Grado (`TGR-30010`) requiere esas 214 UC y aporta 10 más, para un total de 224 UC. El plan lo muestra aparte, sin semestre ni bloques semanales.

El núcleo incluye **Cultura y Comunicación** (`ACT-13010`) en 6.º y **Tradición, Cultura y Folklore Local** (`ACT-11010`) en 8.º. Cada actividad complementaria tiene 0 UC y dos bloques teóricos semanales de 45 minutos. Ambas requieren docente y disponibilidad. Octavo semestre suma 33 bloques semanales por sección.

En 7.º y 8.º hay una electiva técnica y otra no técnica de tres horas semanales y tres UC cada una. El PDF no les asigna códigos. El sistema las distingue con las claves internas `SIS-07-ET`, `SIS-07-ENT`, `SIS-08-ET` y `SIS-08-ENT`. Para programarlas, habilita a los docentes correspondientes y confirma su disponibilidad.

Los requisitos se muestran como referencia. Para Teoría de Grafos, el documento imprime `MAT-31213/MAT-21413`, aunque en el listado figuran `MAT-31214` y `MAT-21414`. Se conserva el texto del documento hasta que la coordinación confirme los códigos.

## Probar la generación

Con una cuenta de superadministrador o de coordinación de Ingeniería de Sistemas, selecciona Ingeniería de Sistemas y abre **Planificación → Validación de datos → Datos de prueba**. Al confirmar, se crea el período **Prueba Sistemas 2026-I** con dos secciones y ocho docentes ficticios. Pulsa **Ir a generar → Generar alternativas**, elige una opción y pulsa **Guardar como borrador**. Consulta los 66 bloques en **Horarios generados**. Para volver a trabajar con datos reales, elige el período correspondiente en la barra superior.

## Sustituir a un docente durante el semestre

En **Administración → Configuración → Sustituciones docentes**, el superadministrador puede activar o desactivar el módulo para todas las carreras. El interruptor está encendido por defecto y se guarda al instante en MySQL. Las sesiones abiertas reflejan el estado del botón al volver a desplegar **Gestión docente**. Al apagarlo se bloquean el registro y la resolución de solicitudes, incluidas las que ya estaban abiertas. Se conservan el historial, las solicitudes pendientes y la vigencia de los cambios aprobados en horarios y reportes.

Selecciona la carrera y el período. Tanto el superadministrador como el coordinador de esa carrera pueden registrar y resolver solicitudes en **Gestión docente → Sustituciones docentes**. Primero debe existir un horario publicado en **Planificación → Horarios generados**.

1. Pulsa **Nueva sustitución**. Escribe la fecha de inicio en formato AAAA-MM-DD y pulsa **Cargar fecha**. Elige **Temporal** para indicar el último día incluido o **Definitiva** para cubrir el resto del período.
2. Elige al docente saliente y un motivo administrativo. Selecciona las materias y secciones con Ctrl o **Seleccionar todas**. Cada selección incluye todos los bloques de ese docente para esa materia y sección. Para repartir la carga entre varios suplentes, registra una solicitud por reemplazo.
3. Pulsa **Buscar reemplazos**. El listado indica cuántos bloques podrían mantenerse y la carga libre de los docentes habilitados. Si nadie puede asumir la clase, elige **Pendiente de docente**. Tras la aprobación se reservan las horas y salones. Más adelante podrás elegir **Pendiente de docente** como saliente para cubrir la vacante.
4. Elige el alcance y pulsa **Vista previa**. El nivel 1 conserva los días, horas y salones. El nivel 2 permite mover las clases seleccionadas. El nivel 3 pide confirmación para ajustar también otras materias de esas secciones. Revisa las columnas **Antes** y **Después**.
5. Pulsa **Registrar solicitud**. Para aplicarla, selecciónala en el historial y abre **Ver detalle → Aprobar**. También puedes dejarla **En evaluación** o rechazarla. Al aprobar se vuelven a comprobar las asignaciones, la carga, la disponibilidad, los cruces y los espacios.

En **Horarios generados** y **Reportes**, introduce una fecha y pulsa **Consultar**. Verás la distribución semanal vigente en esa fecha. Al terminar una sustitución temporal vuelve a regir la asignación anterior, salvo que haya otro cambio aprobado. Usa **Ver original** para consultar la versión sin sustituciones. Cada solicitud pertenece a una versión. Si publicas otra, los cambios quedan en el historial de la anterior.

## Preparar un horario

El superadministrador puede planificar, generar y publicar horarios para cualquier carrera. Si desea delegar la planificación, puede crear una cuenta en **Usuarios → Nueva cuenta** y asignarle el rol de coordinador. Cada coordinador trabaja en su carrera asignada.

1. Selecciona la carrera y el período en la barra superior. Si el período todavía no existe, regístralo en **Gestión académica → Períodos académicos**.
2. En **Docentes** busca primero por cédula. El catálogo es común a todas las carreras y períodos. Registra una sola vez a cada docente y consigna la aprobación de Desarrollo Docente. Para registrar aulas, abre **Infraestructura → Aulas y laboratorios**.
   - **Tiempo variable** se contrata por hora. Registra su carga semanal por docente y período en **Carga académica**, hasta 10 bloques de 45 minutos. Mientras esté pendiente, el generador no le asignará clases. Para **Planta** elige Medio tiempo (18), Tiempo completo (30) o Dedicación exclusiva (36). Los topes se comparten entre carreras.
   - Selecciona una fila antes de pulsar **Editar**, **Eliminar** o **Habilitar materia**. Si no has elegido una, aparecerá el aviso «Selecciona un docente». Puedes usar **Nuevo** sin seleccionar una fila.
   - Selecciona al docente y pulsa **Materias habilitadas** para consultar las materias por carrera y semestre. El coordinador ve solo su carrera y el superadministrador ve todas.
   - En **Habilitar materia**, elige **Semestre → Carrera → Materia de la carrera**. Si una profesora imparte Marco Legal en dos ingenierías, habilita la materia de cada pénsum sobre la misma ficha. Cada coordinador gestiona las materias de su carrera. El superadministrador puede elegir cualquier carrera.
   - La disponibilidad y el máximo semanal por período se comparten entre carreras. Para modificarlos como coordinador, primero habilita al docente en una materia de tu carrera. Solo el superadministrador edita fichas compartidas o sin habilitaciones.
   - Al actualizar una instalación existente, aplica el script SQL actualizado antes de generar horarios para instalar `sp_validar_bloque_semanal` y los dos disparadores de validación de celdas. La tabla antigua `docentes_carreras` puede conservarse sin uso.
3. En **Gestión académica → Secciones → Crear secciones** elige semestre y cantidad de grupos nuevos. El sistema usa los primeros números libres del semestre y período, respetando también las secciones inactivas. Para Sistemas (SIS), tres grupos regulares de octavo recibirían los códigos `08S-2630-D1`, `08S-2630-D2` y `08S-2630-D3`. Usa **Editar** para cambiar el estatus o el espacio base.
   - **Cargar las materias del semestre** viene marcado. Si lo desmarcas, puedes cargarlas después desde **Materias y docentes**. El generador asigna un único docente por materia y sección para cubrir todos sus bloques semanales.
   - En **Gestión docente → Asignación de materias** consulta las materias cargadas y los docentes preferidos de cada sección. Selecciona una fila y pulsa **Materias y docentes** para modificar las asignaciones.
   - **Copiar período** permite reutilizar secciones y asignaciones, y confirmar expresamente la vigencia de la disponibilidad anterior.
4. En **Gestión docente → Disponibilidad** elige al docente y haz clic en cada bloque que quieras seleccionar. Otro clic en el mismo bloque lo quita. También puedes arrastrar para marcar o desmarcar un rango y pulsar **Esc** para limpiar la selección. Pulsa **Disponible** o **No disponible** para guardar. El generador solo utiliza bloques disponibles. En **Carga académica** registra el máximo semanal de horas de clase. Si no se especifica otra carga para un docente de Planta, rige el máximo de su modalidad. Si un docente necesita un salón en planta baja, activa **Requiere clases en planta baja** en su ficha de **Docentes**.
5. Abre **Planificación → Validación de datos**, revisa las materias por semestre y sección y utiliza **Resolver pendiente**. La revisión comprueba datos de partida. Al generar, el motor verifica si las disponibilidades, cargas, aulas y demás restricciones pueden satisfacerse simultáneamente.
6. En **Planificación → Generar horarios** pulsa **Generar alternativas**, compara los resultados y guarda la opción elegida como borrador. Todas las secciones son diurnas (D) y pueden tener clases de mañana y tarde según la disponibilidad docente. En **Horarios generados → Ajustar bloque** puedes corregir día, bloque o aula antes de marcar la versión como revisada y publicarla.
7. En **Reportes** selecciona **Por sección**, **Por docente** o **Por aula**. Elige una versión publicada y el destinatario para exportar la cuadrícula semanal en PDF o CSV. Selecciona **Toda la carrera** para exportar el listado completo.

En **Horarios generados → Horas presenciales**, selecciona una sección y una materia del borrador. Todos los bloques se muestran en ambos horarios inicialmente. Selecciona uno o varios con Ctrl y pulsa **Solo SICEU** para excluirlos de la entrega o **Presencial** para incluirlos de nuevo. Pulsa **Guardar cambios**. La decisión se guarda por versión y bloque. Un borrador nuevo empieza con todos los bloques presenciales.

En **Horarios generados** y **Reportes**, selecciona **SICEU · Completo** para ver todas las horas oficiales o **Presencial · Para entregar** para ver las clases en aula. Los reportes abren en la vista presencial. Los bloques solo SICEU conservan su reserva de aula y su carga docente. La aplicación no se conecta a SICEU ni a nómina.

El catálogo de espacios incluido en el script único contiene el aula 2-04 con código `017` y el espacio `035` como salón de usos múltiples. En **Aulas y laboratorios** se pueden ajustar el nombre, el tipo, la capacidad y el estatus. Los códigos existentes conservan sus datos y el resultado del script señala las diferencias que requieren revisión.
