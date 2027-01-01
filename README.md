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

## Importar la demostración con datos de prueba

Para probar la planificación ya cargada, usa [demo_anonimizada.sql](base_de_datos/demo_anonimizada.sql) en un **esquema nuevo y vacío**. Este archivo incluye la estructura completa. Usa únicamente este archivo para instalar la demostración.

1. En MySQL Workbench crea el esquema `unefa_demo` con `utf8mb4` y haz doble clic en él para seleccionarlo como predeterminado.
2. Abre el archivo SQL en Workbench y ejecuta el script completo en ese esquema.
3. Desde la raíz del proyecto, ejecuta en PowerShell los siguientes comandos. El primero selecciona la base para la sesión de PowerShell. Repite esa línea cuando abras otra terminal.

```powershell
$env:UNEFA_DB_NAME = "unefa_demo"
python migrar_repartos.py
python migrar_estatus_docente.py
python app.py --crear-superadmin --pedir-clave-db
python app.py --pedir-clave-db
```

4. Selecciona **Ingeniería de Sistemas → Prueba 15 secciones**. En **Planificación → Horarios generados** puedes consultar el horario guardado. La copia incluye cinco aulas y tres laboratorios históricos. Antes de volver a generar, asigna suficientes aulas de clase en Infraestructura.

La copia incluye 67 docentes con identidades ficticias, 5 períodos y 89 secciones. Se omitieron las cuentas y la bitácora. Algunos registros de disponibilidad son anteriores al límite semanal y requieren ajustar los bloques al editarlos. La primera generación puede tardar más porque las referencias de búsqueda se guardan en cada equipo.

## Generar otro horario

En **Administración → Configuración**, activa **Mostrar «Generar otro horario»** y pulsa **Guardar preferencias**. Esta opción del superadministrador se guarda por cuenta en este equipo y viene desactivada.

En **Planificación → Generar horarios**, el botón aparece cuando hay una vista previa o una versión guardada en la carrera y el período elegidos. Busca una distribución de días y horas distinta de la vista previa y de las versiones guardadas. Si quieres conservar la propuesta actual, pulsa **Guardar horarios** antes de buscar otra. Una búsqueda fallida conserva la vista previa.

## Recordar la cuenta en Windows

En la pantalla de acceso, activa el interruptor **Recordar mis credenciales en esta PC** y pulsa **Entrar**. Tras validar la cuenta, la aplicación guarda el usuario y la contraseña en el Administrador de credenciales de Windows. Se recuerda una cuenta por perfil de Windows y base de datos. Esta opción es independiente de la clave de MySQL.

La siguiente vez, pulsa **Entrar** para validar la cuenta guardada. Usa **Escribir otra** para cambiar la contraseña o **Olvidar cuenta** para borrar las credenciales de este equipo. Cerrar sesión conserva la cuenta recordada. Cualquiera con acceso a tu sesión de Windows podrá entrar con ella, así que evita activarla si compartes la sesión.

## Navegación

Los formularios se abren centrados sobre la ventana desde la que los llamas. Puedes moverlos después de abrirlos.

Para editar, eliminar o realizar una acción sobre un registro, selecciona su fila en la tabla. Si falta la selección, la aplicación indica qué debes elegir y devuelve el foco a la tabla. Puedes crear registros y copiar un período sin seleccionar filas.

El **Panel principal** muestra los diez pasos de planificación para la carrera y el período elegidos. Pulsa un paso para abrir su pantalla o usa **Continuar** para ir al primer pendiente. La revisión indica si hay datos suficientes para intentar la generación. La compatibilidad final de los horarios se comprueba al generar.

Pulsa el nombre de una categoría para desplegarla. El botón **Menú** oculta la barra lateral. En **Administración → Configuración**, el superadministrador puede activar o desactivar las animaciones de los botones, el menú, las listas desplegables, los interruptores y las transiciones entre pantallas. Pulsa **Guardar preferencias** para aplicar la selección a tu cuenta en este equipo.

## Planta de los salones y accesibilidad

### Asignación de aulas

En instalaciones anteriores, ejecuta `python migrar_asignacion_aulas.py` desde la raíz del proyecto antes de iniciar la aplicación o aplicar el esquema actualizado. La migración crea la tabla e importa las listas locales de los períodos con secciones. Para los períodos existentes sin lista local conserva los espacios activos. Las instalaciones nuevas ya incluyen la tabla.

Como superadministrador, selecciona carrera y período en la barra superior y abre **Infraestructura → Asignación de aulas**. Activa los espacios que correspondan y pulsa **Guardar cambios**. Para reutilizar una selección, elige otro período de la misma carrera en **Copiar desde**, pulsa **Copiar selección**, revisa los interruptores y guarda. Solo se copian espacios activos.

Cada período nuevo necesita una asignación. Varias carreras pueden usar el mismo salón en horas distintas. El patio de Defensa en terreno queda aparte. Al retirar un salón obligatorio, revisa **Asignación de materias** antes de generar. Los horarios históricos se conservan.

**Generar horarios** muestra los bloques semanales que necesitan un espacio y la capacidad teórica de los espacios asignados. La capacidad real depende de las ocupaciones de otras carreras, la accesibilidad y la disponibilidad docente.

Las horas de laboratorio del pénsum se suman a las horas de clase en el aula normal. Los docentes acuerdan el uso del laboratorio. Las asignaciones antiguas que fijaban un laboratorio se tratan como **Automático** al planificar. Los horarios guardados conservan sus ubicaciones originales.

En **Gestión académica → Pensum**, selecciona una materia y pulsa **Editar**. Activa **¿Requiere salón de laboratorio?** y pulsa **Guardar** si sus docentes deben coordinar el uso del laboratorio. La columna **Requiere lab.** muestra la selección. El interruptor empieza en **No**, incluso en materias con horas de laboratorio. Es independiente de las horas del pénsum y se aplica a todas las secciones y períodos de la materia.

Al generar de nuevo, el motor intenta separar las clases de las materias marcadas dentro de la carrera y período. Como los docentes deciden cuándo harán las prácticas, se consideran todos los bloques de esas materias. Los avisos de las versiones guardadas también usan la selección vigente, sin mover clases. Si hay coincidencias, pulsa **Ver cruces de laboratorio** en **Generar horarios** o **Horarios generados**. El aviso reúne las clases por día y tramo horario e indica sección, materia y docente. Puedes guardar, revisar y publicar con coincidencias.

En **Infraestructura → Aulas**, escribe el número de salón en **Ubicación**. El sistema reconoce `1-15` como planta baja y `2-09` como planta alta. El campo **Código** corresponde al identificador interno. Si falta el número, la planta aparece como **Sin identificar**.

El interruptor **Estatus** permite elegir entre **Activo** e **Inactivo**. Los docentes nuevos comienzan activos. Para asignar clases, mantén el estatus **Activo** y habilita las materias que puede impartir el docente. En bases anteriores, ejecuta una vez `python migrar_estatus_docente.py` con una cuenta administradora de MySQL para retirar la comprobación de aprobación del procedimiento de validación semanal.

En **Gestión docente → Docentes → Nuevo** o **Editar**, activa **Requiere clases en planta baja** cuando corresponda. Pulsa **Guardar** para aplicar los cambios. El requisito de planta baja se aplica a todas las materias y períodos de ese docente. El sistema solo acepta espacios confirmados de planta baja. Los horarios ya publicados se conservan.

El generador favorece que distintas secciones aprovechen el mismo salón en horarios sin cruces. Por ejemplo, una sección puede usar el 2-09 el miércoles por la mañana y otra por la tarde o el viernes. El resumen indica cuántos espacios se utilizan y cuántos reciben a varias secciones durante la semana. El patio de terreno queda fuera del recuento.

Cada clase mantiene un único salón desde el primer bloque hasta el último en todos los semestres. Una misma materia puede usar otro salón en un día distinto si no tiene salón obligatorio. Entre materias distintas consecutivas, el generador intenta conservar el salón o al menos la planta. El salón base se configura en **Gestión académica → Secciones → Editar** y se puede elegir para varias secciones. Las preferencias pueden ceder ante los requisitos de accesibilidad y disponibilidad.

## Distribución de las clases

**Defensa Integral de la Nación I a VIII** conserva cuatro bloques semanales. El generador reserva dos para **(terreno)** el martes o jueves de 07:00 a 08:30 y dos consecutivos para **(teoría)** en un día distinto, de lunes a sábado según la disponibilidad del docente. Si ambas sesiones coinciden con esas franjas, el martes se identifica como terreno. Los horarios anteriores que no cumplen la distribución conservan el nombre original. Genera un nuevo horario para aplicar la regla.

Varias secciones pueden compartir docente en terreno. El horario muestra **Patio** como referencia. No hace falta registrarlo y el salón queda disponible para otras clases. El profesor acumula dos bloques por la sesión simultánea. Las clases de teoría y las demás materias conservan sus restricciones de cruces.

- Los bloques de una misma materia, sección y día deben ir seguidos. Tres bloques desde las 7:00 terminan a las 9:15. La materia puede repartirse entre varios días.
- Cuando una sección tiene clases antes de las 12:15 y desde las 13:45 el mismo día, debe quedar libre **12:15 a 13:00** o **13:00 a 13:45** para almorzar. Se descuenta un solo bloque de almuerzo del recuento de huecos. La pausa total entre clases sigue limitada a 90 minutos. El bloque de 11:30 a 12:15 cuenta como horario lectivo ordinario.
- Cada día de clase debe tener al menos dos materias distintas por sección. Cada materia ocupa como mínimo dos bloques seguidos ese día. Seminario I y II tienen un único bloque semanal que debe quedar inmediatamente antes o después de otra clase.
- El motor busca jornadas sin huecos y admite hasta dos bloques libres consecutivos (90 minutos) entre clases. Las horas anteriores a la primera clase y posteriores a la última quedan fuera del conteo.
- Matemática I, II y III se programan únicamente de lunes a viernes. Lógica Matemática puede impartirse los sábados.
- Se prioriza la mañana incluso si queda un hueco corto. Las tardes siguen disponibles y se evitan especialmente los sábados desde las 13:00.
- La validación estima cuántas secciones completas puede cubrir cada docente según su carga y disponibilidad. Defensa Integral se revisa aparte porque comparte los bloques de terreno.
- Para fijar un salón, abre **Gestión docente → Asignación de materias → Materias y docentes**, elige la materia y el espacio y pulsa **Guardar asignación**. El salón es obligatorio en esa sección y período, excepto en terreno de Defensa Integral. Al copiar el período se conserva la elección.

## Dividir horas de materia

En instalaciones anteriores, con la conexión configurada, ejecuta una vez `python migrar_repartos.py`. El script conserva el reparto manual compatible de cada materia y mantiene los valores antiguos como respaldo. Si encuentra repartos manuales contradictorios, se detiene antes de modificar la base. Al aplicar un reparto a más secciones, comprueba que la disponibilidad de los docentes permita cumplirlo.

En **Gestión académica → Pensum**, crea o edita la materia de su semestre. En **Dividir horas de materia**, escribe la cantidad de bloques por día, una cifra por casilla. Por ejemplo, para seis bloques puedes escribir **4** y **2**, dejando vacía la tercera casilla. Revisa el total y pulsa **Guardar**. Cada grupo ocupa un día distinto, en el orden que permita la disponibilidad. Cada bloque dura 45 minutos.

Cada materia admite **hasta cuatro bloques por día y sección**, también en automático. El reparto se aplica a todas las secciones actuales y futuras de la materia en todos los períodos al generar. Deja todas las casillas vacías para volver a **Automático**. Defensa Integral mantiene su distribución propia. Los horarios ya guardados se conservan.

## Generar y revisar el horario

Para borrar una versión, abre **Planificación → Horarios generados**, selecciona la versión y pulsa **Eliminar horario**. Comprueba la carrera y el período antes de confirmar. Se eliminan los horarios de todas las secciones de esa versión, incluso si hay un filtro activo. La eliminación es irreversible. Si borras la publicación vigente, la publicación anterior vuelve a estar vigente si existe. Las versiones con sustituciones asociadas se conservan para proteger su historial.

Si aparece **Conflicto en el reparto de horas**, revisa la materia y las secciones del aviso. Para sesiones de igual duración, el sistema cuenta cuántas caben en la disponibilidad y carga de los docentes. Si falta una franja, puede sugerir un bloque que la complete. Confírmalo con el docente antes de marcarlo en **Disponibilidad y carga**. Cuando el conflicto depende de otras clases, el sistema también puede probar el reparto automático por semestre. El diagnóstico no guarda cambios. Vuelve a generar para comprobar todas las secciones juntas.

Cada sección debe tener al menos un día libre de lunes a sábado. El generador prioriza dejar dos días libres y permite cinco días de clase cuando hace falta. La vista previa indica cuántos días libres tiene la sección seleccionada. El reparto manual de una materia admite hasta cinco días distintos.

En **Planificación → Generar horarios** pulsa **Generar horario**. El resumen cuenta los bloques de mañana, tarde y huecos de todas las secciones, además de los cambios de salón entre clases consecutivas. Selecciona una sección para revisar su horario semanal.

El generador guarda localmente las horas y aulas de la última propuesta por carrera y período. Si los datos coinciden, vuelve a comprobar la propuesta con las reglas actuales y ajusta los salones. La propuesta solo se guarda en MySQL al pulsar **Guardar horarios**. En una búsqueda nueva con varias secciones, el motor puede dedicar hasta 16 segundos a distribuir las horas según los cupos. Si esa distribución o la referencia guardada resultan incompatibles, busca con todas las restricciones durante 25 segundos y puede reintentar hasta 60 segundos más.

Puedes cambiar de pestaña durante la generación. Al volver a **Generar horarios** con la misma carrera y período, recuperas la vista previa, la sección seleccionada y el nombre del horario. Si cambian los datos de planificación, vuelve a generar antes de guardar. Para conservar el horario al cerrar sesión, pulsa **Guardar horarios**.

En **Prueba 15 secciones**, revisa las aulas disponibles en **Infraestructura → Asignación de aulas**. El patio queda aparte para Defensa en terreno. **Prueba 1-8** conserva sus 20 secciones. Selecciona el período en la barra superior antes de generar.

La vista previa y **Horarios generados** muestran la semana de lunes a sábado con las horas a la izquierda. Cada celda indica materia, docente y salón. Los bloques seguidos de una misma clase se agrupan y los espacios libres quedan en blanco. Pulsa **Ampliar** en la vista previa para ver la sección en una ventana más grande. En **Horarios generados**, haz clic en una clase para ver sus detalles.

**Guardar horarios** guarda todas las secciones como una versión editable con estado **Guardado**. Puedes revisarla y publicarla después en **Horarios generados**.

## Pensum de Sistemas

En **Gestión académica → Pensum** puedes consultar el plan diurno de 2010 con las actividades del núcleo. Las columnas T, P y L indican horas semanales de teoría, práctica y laboratorio. UC indica unidades de crédito. Las 59 asignaturas suman 214 UC. El Trabajo Especial de Grado (`TGR-30010`) requiere esas 214 UC y aporta 10 más, para un total de 224 UC. El plan lo muestra aparte, sin semestre ni bloques semanales.

El núcleo incluye **Cultura y Comunicación** (`ACT-13010`) en 6.º y **Tradición, Cultura y Folklore Local** (`ACT-11010`) en 8.º. Cada actividad complementaria tiene 0 UC y dos bloques teóricos semanales de 45 minutos. Ambas requieren docente y disponibilidad. Octavo semestre suma 33 bloques semanales por sección.

En 7.º y 8.º hay una electiva técnica y otra no técnica de tres horas semanales y tres UC cada una. El PDF no les asigna códigos. El sistema las distingue con las claves internas `SIS-07-ET`, `SIS-07-ENT`, `SIS-08-ET` y `SIS-08-ENT`. Para programarlas, habilita a los docentes correspondientes y confirma su disponibilidad.

Los requisitos se muestran como referencia. Para Teoría de Grafos, el documento imprime `MAT-31213/MAT-21413`, aunque en el listado figuran `MAT-31214` y `MAT-21414`. Se conserva el texto del documento hasta que la coordinación confirme los códigos.

## Probar la generación

Con una cuenta de superadministrador o de coordinación de Ingeniería de Sistemas, selecciona Ingeniería de Sistemas y abre **Planificación → Validación de datos → Datos de prueba**. Al confirmar, se crea el período **Prueba Sistemas 2026-I** con dos secciones y ocho docentes ficticios. Pulsa **Ir a generar → Generar horario**, revisa la vista previa y pulsa **Guardar horarios**. Consulta los 66 bloques en **Horarios generados**. Para volver a trabajar con datos reales, elige el período correspondiente en la barra superior.

## Sustituir a un docente durante el semestre

En **Administración → Configuración → Sustituciones docentes**, el superadministrador puede activar o desactivar el módulo para todas las carreras. El interruptor está encendido por defecto y se guarda al instante en MySQL. Las sesiones abiertas reflejan el estado del botón al volver a desplegar **Gestión docente**. Al apagarlo se bloquean el registro y la resolución de solicitudes, incluidas las que ya estaban abiertas. Se conservan el historial, las solicitudes pendientes y la vigencia de los cambios aprobados en horarios y reportes.

Selecciona la carrera y el período. Tanto el superadministrador como el coordinador de esa carrera pueden registrar y resolver solicitudes en **Gestión docente → Sustituciones docentes**. Primero debe existir un horario publicado en **Planificación → Horarios generados**.

1. Pulsa **Nueva sustitución**. Escribe la fecha de inicio en formato AAAA-MM-DD y pulsa **Cargar fecha**. Elige **Temporal** para indicar el último día incluido o **Definitiva** para cubrir el resto del período.
2. Elige al docente saliente y un motivo administrativo. Selecciona las materias y secciones con Ctrl o **Seleccionar todas**. Cada selección incluye todos los bloques de ese docente para esa materia y sección. Para repartir la carga entre varios suplentes, registra una solicitud por reemplazo.
3. Pulsa **Buscar reemplazos**. El listado indica cuántos bloques podrían mantenerse y la carga libre de los docentes habilitados. Si nadie puede asumir la clase, elige **Pendiente de docente**. Tras la aprobación se reservan las horas y salones. Más adelante podrás elegir **Pendiente de docente** como saliente para cubrir la vacante.
4. Elige el alcance y pulsa **Vista previa**. El nivel 1 conserva los días, horas y salones. El nivel 2 permite mover las clases seleccionadas. El nivel 3 pide confirmación para ajustar también otras materias de esas secciones. Revisa las columnas **Antes** y **Después**.
5. Pulsa **Registrar solicitud**. Para aplicarla, selecciónala en el historial y abre **Ver detalle → Aprobar**. También puedes dejarla **En evaluación** o rechazarla. Al aprobar se vuelven a comprobar las asignaciones, la carga, la disponibilidad, los cruces y los espacios.

**Horarios generados** muestra automáticamente el horario vigente hoy. Si el período es futuro, usa su primer día. Si ya terminó, usa el último. **Reportes** aplica la misma fecha automáticamente. Al terminar una sustitución temporal vuelve a regir la asignación anterior, salvo que haya otro cambio aprobado. Cada solicitud pertenece a una versión. Si publicas otra, los cambios quedan en el historial de la anterior.

## Preparar un horario

El superadministrador puede planificar, generar y publicar horarios para cualquier carrera. Si desea delegar la planificación, puede crear una cuenta en **Usuarios → Nueva cuenta** y asignarle el rol de coordinador. Cada coordinador trabaja en su carrera asignada.

1. Selecciona la carrera y el período en la barra superior. Si el período todavía no existe, regístralo en **Gestión académica → Períodos académicos**.
2. En **Docentes** busca primero por cédula. El catálogo es común a todas las carreras y períodos. Registra una sola vez a cada docente y selecciona su estatus. Para registrar aulas, abre **Infraestructura → Aulas**.
   - **Tiempo variable** se contrata por hora. Registra su carga semanal por docente y período en **Disponibilidad y carga**, hasta 10 bloques de 45 minutos. Mientras esté pendiente, el generador no le asignará clases. Para **Planta** elige Medio tiempo (18), Tiempo completo (30) o Dedicación exclusiva (36). Los topes se comparten entre carreras.
   - Selecciona una fila antes de pulsar **Editar**, **Eliminar** o **Gestionar materias**. Si no has elegido una, aparecerá el aviso «Selecciona un docente». Puedes usar **Nuevo** sin seleccionar una fila.
   - Selecciona al docente y pulsa **Gestionar materias** para consultar las materias por carrera y semestre. El coordinador ve solo su carrera y el superadministrador ve todas.
   - En **Gestionar materias**, elige **Semestre → Carrera → Materia por habilitar** y pulsa **Habilitar**. Para retirar una habilitación, selecciona la fila de la tabla y pulsa **Quitar habilitación**. Los cambios se guardan al instante. Si una profesora imparte Marco Legal en dos ingenierías, habilita la materia de cada pénsum sobre la misma ficha. Cada coordinador gestiona las materias de su carrera. El superadministrador puede elegir cualquier carrera.
   - La disponibilidad y el máximo semanal por período se comparten entre carreras. Para modificarlos como coordinador, primero habilita al docente en una materia de tu carrera. Solo el superadministrador edita fichas compartidas o sin habilitaciones.
   - Al actualizar una instalación existente, aplica el script SQL actualizado antes de generar horarios para instalar `sp_validar_bloque_semanal` y los dos disparadores de validación de celdas. La tabla antigua `docentes_carreras` puede conservarse sin uso.
3. En **Gestión académica → Secciones → Crear secciones** elige semestre y cantidad de grupos nuevos. El sistema usa los primeros números libres del semestre y período, respetando también las secciones inactivas. Para Sistemas (SIS), tres grupos regulares de octavo recibirían los códigos `08S-2630-D1`, `08S-2630-D2` y `08S-2630-D3`. Usa **Editar** para cambiar el estatus o el espacio base.
   - Al crear o copiar secciones, el sistema agrega las materias del semestre. Al guardar una materia o importar el pénsum de Sistemas, completa las asignaciones que faltan en las secciones del semestre correspondiente en todos los períodos. Conserva docentes, salones y repartos existentes.
   - En **Gestión docente → Asignación de materias** consulta las materias cargadas y los docentes preferidos de cada sección. Selecciona una fila y pulsa **Materias y docentes** para modificar las asignaciones.
   - **Copiar período** permite reutilizar secciones y asignaciones, y confirmar expresamente la vigencia de la disponibilidad anterior.
   - En **Secciones → Sugerir aulas**, selecciona el período de origen después de crear o copiar las secciones del nuevo período. El sistema compara grupos activos de la misma carrera que avanzan un semestre, desde 3.º → 4.º. Por ejemplo, 7.º D3 → 8.º D3. Propone el aula base anterior o, si falta, el aula más utilizada en la última versión publicada. Solo muestra aulas activas asignadas a la carrera en el destino que difieran del aula actual. Marca las filas que aceptas y pulsa **Aplicar seleccionadas**. Cancelar conserva todas las aulas actuales.
4. En **Gestión docente → Disponibilidad y carga** elige al docente y escribe su carga semanal. Si es de Planta, aparece el máximo de su modalidad salvo que ya tenga una carga registrada.
   - Selecciona bloques con clics o arrastrando. Otro clic desmarca el bloque y **Esc** limpia la selección. Pulsa **Disponible** o **No disponible** para aplicar el estado a la selección.
   - La carga semanal admite desde 1 bloque hasta el máximo de la dedicación. Puedes ofrecer más bloques que la carga o guardar una disponibilidad parcial, siempre dentro de ese máximo. Si la selección lo supera, se rechaza completa. Para corregir una disponibilidad anterior excesiva, marca los bloques sobrantes como **No disponible** antes de guardar.
   - Pulsa **Guardar cambios** para confirmar la carga y los bloques juntos. Los avisos «Cambios guardados» y «Selección necesaria» desaparecen al cambiar de ventana o al cabo de ocho segundos. También puedes pulsar **Aceptar**, **Enter**, **Esc** o el fondo oscuro. Si cambias de docente o sales con cambios pendientes, elige **Guardar**, **Descartar** o **Cancelar**. Este aviso no caduca. Pulsar **Esc** o cambiar de aplicación cancela la salida y conserva la edición. Para clases en planta baja, activa **Requiere clases en planta baja** en la ficha de **Docentes**.
5. Abre **Planificación → Validación de datos**. Busca una materia o sección y selecciona la fila para leer la causa y abrir la pantalla de corrección. El resumen identifica los espacios obligatorios que faltan en el período. El superadministrador puede asignar espacios en **Infraestructura → Asignación de aulas**. Con **Cambiar salón obligatorio** puedes revisar la materia concreta. Pulsa **Actualizar** para volver a validar. Al generar, el motor comprueba si todas las reglas pueden cumplirse simultáneamente.
6. En **Planificación → Generar horarios** pulsa **Generar horario**, revisa las secciones y pulsa **Guardar horarios**. Todas las secciones son diurnas (D) y pueden tener clases de mañana y tarde según la disponibilidad docente. En **Horarios generados → Ajustar bloque** puedes mover la clase completa antes de revisar y publicar el horario. Elige el día, un intervalo consecutivo con disponibilidad docente y el aula. Puedes conservar el aula de cada bloque. El ajuste incluye los bloques ocultos por los filtros y se guarda solo si la sesión completa cumple las reglas del horario. Defensa Integral (terreno) permanece fija.
7. En **Reportes** selecciona **Por sección**, **Por docente** o **Por aula**. Elige una versión publicada y el destinatario para ver la cuadrícula de lunes a sábado con los bloques consecutivos agrupados. Puedes exportar el horario en PDF o Excel (.xlsx). Selecciona **Toda la carrera** para consultar o exportar el listado completo.

Cuando dos secciones comparten aula base y sus clases coinciden, el generador prioriza al semestre superior desde 3.º. Si 8.º y 6.º coinciden, intenta mantener a 8.º en su aula y busca otro salón para toda la clase de 6.º. En 1.º y 2.º hay más flexibilidad para compartir espacios. Si un docente requiere planta baja, se intenta mantener la clase contigua en el mismo salón o en la misma planta. Tras una pausa se vuelve a priorizar el aula base. Se respetan las aulas obligatorias.

Al elegir una sección individual, el PDF y el Excel usan el formato UNEFA en carta vertical, con membrete, horario de 07:00 a 22:00, aulas, profesores y espacios para firmas. Las franjas nocturnas vacías forman parte del modelo impreso. En los reportes por sección de 1.º y 2.º, el aula aparece en cada clase y los campos de aula del encabezado y la tabla inferior quedan vacíos. Desde 3.º se muestra el salón más usado y se indican las excepciones y las sesiones de materias con más de un aula. El patio de terreno no cuenta como salón.

Al exportar, puedes editar el nombre sugerido, por ejemplo `Horario - 01S-2630-D1 - 2027-I.pdf`. Para toda la carrera se usa su nombre en lugar del código de sección.

Los horarios nuevos empiezan con todos los bloques presenciales. Las versiones anteriores conservan la modalidad guardada para cada bloque.

**Horarios generados** muestra todos los bloques de la selección, igual que **Reportes**. La aplicación no se conecta a SICEU ni a nómina.

El catálogo de espacios incluido en el script único contiene el aula 2-04 con código `017` y el espacio `035` como salón de usos múltiples. En **Aulas** se pueden ajustar el nombre, el tipo, la capacidad y el estatus. Los códigos existentes conservan sus datos y el resultado del script señala las diferencias que requieren revisión.
