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
   mysql -h localhost -P 3306 -u root -p --default-character-set=utf8mb4 -e "source base_de_datos/sistema_horarios_unefa.sql"
   ```
3. En la terminal de la aplicación, configura la conexión si los valores locales no coinciden. La contraseña se toma del entorno. La cuenta de conexión necesita acceso a la base, permisos sobre las tablas utilizadas y permiso de ejecución de `sp_validar_celda`.

   | Variable | Valor inicial |
   |---|---|
   | `UNEFA_DB_HOST` | `localhost` |
   | `UNEFA_DB_PORT` | `3306` |
   | `UNEFA_DB_NAME` | `sistema_horarios_unefa` |
   | `UNEFA_DB_USER` | `root` |
   | `UNEFA_DB_PASSWORD` | Vacía |

4. Si la tabla `usuarios` está vacía, ejecuta `python app.py --crear-superadmin --pedir-clave-db`. Tras introducir la clave de MySQL, crea el usuario de la aplicación con su correo y una contraseña de al menos 12 caracteres.
5. Ejecuta `python app.py --pedir-clave-db` e inicia sesión. Si ya configuraste `UNEFA_DB_PASSWORD`, puedes omitir `--pedir-clave-db`.

## Probar la generación

Desde **Usuarios → Nueva cuenta**, crea una cuenta de coordinador para Ingeniería de Sistemas. Entra con esa cuenta y abre **Preparación → Datos de prueba**. Al confirmar, se crea el período **Prueba Sistemas 2026-I** con dos secciones y cinco docentes ficticios. Pulsa **Ir a generar → Generar borrador** y consulta los 50 bloques en **Horarios**. Para volver a trabajar con datos reales, elige el período correspondiente en la barra superior.

## Preparar un horario

1. El superadministrador crea la cuenta del coordinador y la vincula con Ingeniería de Sistemas. El coordinador entra en **Períodos**, registra el período y lo selecciona en la barra superior.
2. En **Docentes** registra al personal de su carrera, consigna la aprobación otorgada por Desarrollo Docente y utiliza **Habilitar materia**. Cada alta queda vinculada automáticamente a la carrera seleccionada. Puede gestionar su pensum, semestres y espacios desde **Datos académicos**.
3. En **Planificación → Secciones y asignaciones** crea las secciones y abre **Materias y docentes → Cargar materias del semestre**. Por defecto cada materia tiene un responsable por sección. Puede permitir docencia compartida en una asignación concreta. **Copiar período** permite reutilizar secciones y asignaciones, y confirmar expresamente la vigencia de la disponibilidad anterior.
4. En **Disponibilidad docente** marca los bloques que el profesor confirmó para ese período y registra cuántas horas semanales puede dedicar a clases después de sus otras responsabilidades. Si no se especifica otra carga, rige el máximo de su dedicación. El generador solo utiliza bloques marcados como disponibles. En **Restricciones** puede bloquear docentes o espacios.
5. Abre **Preparación**, revisa las materias por semestre y sección y utiliza **Resolver pendiente**. La revisión comprueba datos de partida. Al generar, el motor verifica si las disponibilidades, cargas, aulas y demás restricciones pueden satisfacerse simultáneamente.
6. En **Generar** elige las secciones que pueden usar ambos turnos y crea un borrador. En **Horarios → Ajustar bloque** puede corregir día, bloque o aula antes de marcar la versión como revisada y publicarla.
7. En **Reportes** elige una versión publicada. Puede exportar el listado de toda la carrera o una cuadrícula semanal de una sección o docente en PDF o CSV.

En **Horarios → Horas presenciales**, el coordinador selecciona una sección y una materia del borrador. Todos los bloques se muestran en ambos horarios inicialmente. Selecciona uno o varios con Ctrl y pulsa **Solo SICEU** para excluirlos de la entrega o **Presencial** para incluirlos de nuevo. Pulsa **Guardar cambios**. La decisión se guarda por versión y bloque. Un borrador nuevo empieza con todos los bloques presenciales.

En **Horarios** y **Reportes**, selecciona **SICEU · Completo** para ver todas las horas oficiales o **Presencial · Para entregar** para ver las clases en aula. Los reportes abren en la vista presencial. Los bloques solo SICEU conservan su reserva de aula y su carga docente. La aplicación no se conecta a SICEU ni a nómina.

El catálogo de espacios incluido en el script único contiene el aula 2-04 con código `017` y el espacio `035` como salón de usos múltiples. En **Espacios** se pueden ajustar el nombre, el tipo, la capacidad y el estatus. Los códigos existentes conservan sus datos y el resultado del script señala las diferencias que requieren revisión.
