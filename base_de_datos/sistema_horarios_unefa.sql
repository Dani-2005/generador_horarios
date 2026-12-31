-- =====================================================================
-- Sistema inteligente de gestión de horarios académicos
-- UNEFA Núcleo Falcón – Extensión Punto Fijo
-- Coordinación de Ingeniería de Sistemas (MySQL 8 / MySQL Workbench)
-- =====================================================================

-- Instalación y actualización del proyecto en MySQL 8.0.29 o posterior.
CREATE DATABASE IF NOT EXISTS sistema_horarios_unefa
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
USE sistema_horarios_unefa;

-- ---------------------------------------------------------------------
-- 1. Catálogos base
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS turnos_academicos (
  id_turno      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_turno  VARCHAR(20) NOT NULL UNIQUE,
  hora_inicio   TIME NOT NULL,
  hora_fin      TIME NOT NULL,
  CHECK (hora_fin > hora_inicio)
);

CREATE TABLE IF NOT EXISTS bloques_horas (
  id_bloque      INT AUTO_INCREMENT PRIMARY KEY,
  id_turno       INT NOT NULL,
  numero_bloque  TINYINT NOT NULL,
  hora_inicio    TIME NOT NULL,
  hora_fin       TIME NOT NULL,
  UNIQUE KEY uq_bloque_turno (id_turno, numero_bloque),
  CONSTRAINT fk_bloques_turno FOREIGN KEY (id_turno) REFERENCES turnos_academicos (id_turno),
  CHECK (hora_fin > hora_inicio)
);

CREATE TABLE IF NOT EXISTS dias_semana (
  id_dia      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_dia  VARCHAR(15) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS tipos_dedicacion (
  id_dedicacion   INT AUTO_INCREMENT PRIMARY KEY,
  nombre          VARCHAR(30) NOT NULL UNIQUE,
  horas_minimas   TINYINT NOT NULL,
  horas_maximas   TINYINT NOT NULL,
  CHECK (horas_maximas >= horas_minimas)
);

CREATE TABLE IF NOT EXISTS estatus_docentes (
  id_estatus_docente  INT AUTO_INCREMENT PRIMARY KEY,
  estatus             VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS estatus_espacios (
  id_estatus_espacio  INT AUTO_INCREMENT PRIMARY KEY,
  estatus             VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS estatus_secciones (
  id_estatus_seccion  INT AUTO_INCREMENT PRIMARY KEY,
  estatus             VARCHAR(20) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS carreras (
  id_carrera      INT AUTO_INCREMENT PRIMARY KEY,
  codigo_carrera  VARCHAR(10) NOT NULL UNIQUE,
  nombre_carrera  VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS semestres (
  id_semestre      INT AUTO_INCREMENT PRIMARY KEY,
  id_carrera       INT NOT NULL,
  numero_semestre  TINYINT NOT NULL,
  UNIQUE KEY uq_semestre_carrera (id_carrera, numero_semestre),
  CONSTRAINT fk_semestres_carrera FOREIGN KEY (id_carrera) REFERENCES carreras (id_carrera),
  CHECK (numero_semestre BETWEEN 1 AND 10)
);

CREATE TABLE IF NOT EXISTS periodos_academicos (
  id_periodo      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_periodo  VARCHAR(30) NOT NULL UNIQUE,
  fecha_inicio    DATE NOT NULL,
  fecha_fin       DATE NOT NULL,
  CHECK (fecha_fin > fecha_inicio)
);

CREATE TABLE IF NOT EXISTS espacios (
  id_espacio          INT AUTO_INCREMENT PRIMARY KEY,
  codigo_aula         VARCHAR(20) NOT NULL UNIQUE,
  nombre_ubicacion    VARCHAR(100) NOT NULL,
  tipo_espacio        VARCHAR(50) NOT NULL,
  capacidad_normal    SMALLINT NOT NULL DEFAULT 45,
  capacidad_actual    SMALLINT NULL,
  id_estatus_espacio  INT NOT NULL,
  CONSTRAINT fk_espacios_estatus FOREIGN KEY (id_estatus_espacio) REFERENCES estatus_espacios (id_estatus_espacio)
);

CREATE TABLE IF NOT EXISTS espacios_carrera_periodo (
  id_carrera INT NOT NULL,
  id_periodo INT NOT NULL,
  id_espacio INT NOT NULL,
  PRIMARY KEY (id_carrera, id_periodo, id_espacio),
  FOREIGN KEY (id_carrera) REFERENCES carreras(id_carrera) ON DELETE CASCADE,
  FOREIGN KEY (id_periodo) REFERENCES periodos_academicos(id_periodo) ON DELETE CASCADE,
  FOREIGN KEY (id_espacio) REFERENCES espacios(id_espacio) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 2. Docentes y pensum
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS docentes (
  KEY idx_docentes_apellido_nombre (primer_apellido, primer_nombre),
  id_docente                  INT AUTO_INCREMENT PRIMARY KEY,
  cedula                      VARCHAR(12) NOT NULL UNIQUE,
  primer_nombre               VARCHAR(50) NOT NULL,
  segundo_nombre              VARCHAR(50) NULL,
  primer_apellido             VARCHAR(50) NOT NULL,
  segundo_apellido            VARCHAR(50) NULL,
  telefono                    VARCHAR(12) NOT NULL UNIQUE,
  email                       VARCHAR(100) NOT NULL UNIQUE,
  id_dedicacion               INT NOT NULL,
  aprobado_desarrollo_docente TINYINT(1) NOT NULL DEFAULT 0,
  id_estatus_docente          INT NOT NULL,
  CONSTRAINT fk_docentes_dedicacion FOREIGN KEY (id_dedicacion) REFERENCES tipos_dedicacion (id_dedicacion),
  CONSTRAINT fk_docentes_estatus FOREIGN KEY (id_estatus_docente) REFERENCES estatus_docentes (id_estatus_docente),
  CONSTRAINT chk_docentes_cedula CHECK (cedula REGEXP '^[VE]?[0-9]{6,9}$'),
  CONSTRAINT chk_docentes_telefono CHECK (telefono REGEXP '^[0-9]{4}-[0-9]{7}$')
);

CREATE TABLE IF NOT EXISTS materias (
  id_materia          INT AUTO_INCREMENT PRIMARY KEY,
  codigo_materia      VARCHAR(20) NOT NULL UNIQUE,
  nombre_asignatura   VARCHAR(150) NOT NULL,
  id_semestre         INT NOT NULL,
  horas_teoricas      TINYINT NOT NULL DEFAULT 0,
  horas_practicas     TINYINT NOT NULL DEFAULT 0,
  horas_laboratorio   TINYINT NOT NULL DEFAULT 0,
  requiere_laboratorio BOOLEAN NOT NULL DEFAULT FALSE,
  horas_semanales     TINYINT AS (horas_teoricas + horas_practicas + horas_laboratorio) STORED,
  CONSTRAINT fk_materias_semestre FOREIGN KEY (id_semestre) REFERENCES semestres (id_semestre),
  CONSTRAINT chk_materias_horas CHECK (horas_teoricas >= 0 AND horas_practicas >= 0 AND horas_laboratorio >= 0),
  CONSTRAINT chk_materias_total CHECK (horas_teoricas + horas_practicas + horas_laboratorio > 0)
);

CREATE TABLE IF NOT EXISTS docentes_materias (
  id_docente  INT NOT NULL,
  id_materia  INT NOT NULL,
  PRIMARY KEY (id_docente, id_materia),
  CONSTRAINT fk_dm_docente FOREIGN KEY (id_docente) REFERENCES docentes (id_docente) ON DELETE CASCADE,
  CONSTRAINT fk_dm_materia FOREIGN KEY (id_materia) REFERENCES materias (id_materia) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------
-- 3. Secciones y asignación de materias
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS secciones (
  id_seccion           INT AUTO_INCREMENT PRIMARY KEY,
  codigo_grupo         VARCHAR(30) NOT NULL UNIQUE,
  id_semestre          INT NOT NULL,
  identificador        VARCHAR(5) NOT NULL,
  id_turno             INT NOT NULL,
  id_estatus_seccion   INT NOT NULL DEFAULT 1,
  id_espacio           INT NULL,
  UNIQUE KEY uq_seccion_semestre (id_semestre, identificador),
  CONSTRAINT fk_secciones_semestre FOREIGN KEY (id_semestre) REFERENCES semestres (id_semestre),
  CONSTRAINT fk_secciones_turno FOREIGN KEY (id_turno) REFERENCES turnos_academicos (id_turno),
  CONSTRAINT fk_secciones_estatus FOREIGN KEY (id_estatus_seccion) REFERENCES estatus_secciones (id_estatus_seccion),
  CONSTRAINT fk_secciones_espacio FOREIGN KEY (id_espacio) REFERENCES espacios (id_espacio) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS materia_seccion (
  id_ms          INT AUTO_INCREMENT PRIMARY KEY,
  id_seccion     INT NOT NULL,
  id_materia     INT NOT NULL,
  id_docente     INT NULL,
  UNIQUE KEY uq_materia_seccion (id_seccion, id_materia),
  CONSTRAINT fk_ms_seccion FOREIGN KEY (id_seccion) REFERENCES secciones (id_seccion) ON DELETE CASCADE,
  CONSTRAINT fk_ms_materia FOREIGN KEY (id_materia) REFERENCES materias (id_materia) ON DELETE CASCADE,
  CONSTRAINT fk_ms_docente FOREIGN KEY (id_docente) REFERENCES docentes (id_docente) ON DELETE SET NULL
);

-- ---------------------------------------------------------------------
-- 4. Usuarios, carreras y versiones de horario
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS usuarios (
  id_usuario      INT AUTO_INCREMENT PRIMARY KEY,
  username        VARCHAR(50) NOT NULL UNIQUE,
  password_hash   VARCHAR(255) NOT NULL,
  email           VARCHAR(100) NOT NULL UNIQUE,
  rol             ENUM('Superadministrador', 'Coordinador') NOT NULL,
  id_carrera      INT NULL,
  activo          TINYINT(1) NOT NULL DEFAULT 1,
  fecha_creacion  TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_usuarios_carrera FOREIGN KEY (id_carrera) REFERENCES carreras (id_carrera),
  CONSTRAINT chk_usuario_coordinador CHECK (rol = 'Superadministrador' OR id_carrera IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS horarios_maestros (
  id_horario_maestro   INT AUTO_INCREMENT PRIMARY KEY,
  id_carrera           INT NOT NULL,
  id_periodo           INT NOT NULL,
  descripcion_version  VARCHAR(100) NOT NULL,
  estado               ENUM('Borrador', 'Revisado', 'Publicado') NOT NULL DEFAULT 'Borrador',
  id_usuario_creador   INT NULL,
  fecha_creacion       TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_hm_carrera FOREIGN KEY (id_carrera) REFERENCES carreras (id_carrera),
  CONSTRAINT fk_hm_periodo FOREIGN KEY (id_periodo) REFERENCES periodos_academicos (id_periodo),
  CONSTRAINT fk_hm_usuario FOREIGN KEY (id_usuario_creador) REFERENCES usuarios (id_usuario) ON DELETE SET NULL
);

-- ---------------------------------------------------------------------
-- 5. Celdas del horario y disponibilidad
-- Cada fila = una hora académica (45 min) de una sección en un día y bloque.
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS celdas_horario (
  KEY idx_celdas_horario_docente (id_horario_maestro, id_docente),
  id_celda             INT AUTO_INCREMENT PRIMARY KEY,
  id_horario_maestro   INT NOT NULL,
  id_dia               INT NOT NULL,
  id_bloque            INT NOT NULL,
  id_seccion           INT NOT NULL,
  id_materia           INT NOT NULL,
  id_docente           INT NOT NULL,
  id_espacio           INT NULL,
  UNIQUE KEY conflicto_docente (id_horario_maestro, id_dia, id_bloque, id_docente),
  UNIQUE KEY conflicto_espacio (id_horario_maestro, id_dia, id_bloque, id_espacio),
  UNIQUE KEY conflicto_seccion (id_horario_maestro, id_dia, id_bloque, id_seccion),
  CONSTRAINT fk_celdas_horario FOREIGN KEY (id_horario_maestro) REFERENCES horarios_maestros (id_horario_maestro) ON DELETE CASCADE,
  CONSTRAINT fk_celdas_dia FOREIGN KEY (id_dia) REFERENCES dias_semana (id_dia),
  CONSTRAINT fk_celdas_bloque FOREIGN KEY (id_bloque) REFERENCES bloques_horas (id_bloque),
  CONSTRAINT fk_celdas_seccion FOREIGN KEY (id_seccion) REFERENCES secciones (id_seccion) ON DELETE CASCADE,
  CONSTRAINT fk_celdas_materia FOREIGN KEY (id_materia) REFERENCES materias (id_materia) ON DELETE CASCADE,
  CONSTRAINT fk_celdas_seccion_materia FOREIGN KEY (id_seccion, id_materia) REFERENCES materia_seccion (id_seccion, id_materia) ON DELETE CASCADE,
  CONSTRAINT fk_celdas_docente FOREIGN KEY (id_docente) REFERENCES docentes (id_docente) ON DELETE CASCADE,
  CONSTRAINT fk_celdas_espacio FOREIGN KEY (id_espacio) REFERENCES espacios (id_espacio) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS disponibilidad_docentes (
  id_disponibilidad  INT AUTO_INCREMENT PRIMARY KEY,
  id_periodo         INT NOT NULL,
  id_docente         INT NOT NULL,
  id_dia             INT NOT NULL,
  id_bloque          INT NOT NULL,
  esta_disponible    TINYINT(1) NOT NULL DEFAULT 1,
  UNIQUE KEY uq_disponibilidad (id_periodo, id_docente, id_dia, id_bloque),
  CONSTRAINT fk_disp_periodo FOREIGN KEY (id_periodo) REFERENCES periodos_academicos (id_periodo) ON DELETE CASCADE,
  CONSTRAINT fk_disp_docente FOREIGN KEY (id_docente) REFERENCES docentes (id_docente) ON DELETE CASCADE,
  CONSTRAINT fk_disp_dia FOREIGN KEY (id_dia) REFERENCES dias_semana (id_dia),
  CONSTRAINT fk_disp_bloque FOREIGN KEY (id_bloque) REFERENCES bloques_horas (id_bloque)
);

-- ---------------------------------------------------------------------
-- 6. Variaciones, KPIs, reportes y bitácora
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS variaciones_docentes (
  id_variacion            INT AUTO_INCREMENT PRIMARY KEY,
  id_periodo              INT NOT NULL,
  id_docente_sale         INT NOT NULL,
  id_docente_entra        INT NOT NULL,
  motivo                  TEXT NOT NULL,
  estado                  ENUM('Pendiente', 'Aprobada', 'Rechazada') NOT NULL DEFAULT 'Pendiente',
  fecha_solicitud         DATE NOT NULL,
  fecha_efectiva          DATE NULL,
  id_usuario_solicitante  INT NULL,
  CONSTRAINT fk_var_periodo FOREIGN KEY (id_periodo) REFERENCES periodos_academicos (id_periodo),
  CONSTRAINT fk_var_sale FOREIGN KEY (id_docente_sale) REFERENCES docentes (id_docente),
  CONSTRAINT fk_var_entra FOREIGN KEY (id_docente_entra) REFERENCES docentes (id_docente),
  CONSTRAINT fk_var_usuario FOREIGN KEY (id_usuario_solicitante) REFERENCES usuarios (id_usuario) ON DELETE SET NULL,
  CONSTRAINT chk_var_distintos CHECK (id_docente_sale <> id_docente_entra)
);

CREATE TABLE IF NOT EXISTS historico_kpis (
  id_kpi                                 INT AUTO_INCREMENT PRIMARY KEY,
  id_horario_maestro                     INT NOT NULL,
  escenario_elegido                      CHAR(1) NOT NULL,
  tiempo_procesamiento_seg               DOUBLE NOT NULL,
  estado_solucion_csp                    VARCHAR(30) NOT NULL,
  restricciones_duras_violadas           INT NOT NULL DEFAULT 0,
  restricciones_blandas_cumplidas        INT NOT NULL,
  total_horas_muertas_docentes           INT NOT NULL,
  porcentaje_eficiencia_infraestructura  DOUBLE NOT NULL,
  generaciones_genetico                  INT NULL,
  tasa_mutacion_usada                    DOUBLE NULL,
  aptitud_final_ag                       DOUBLE NULL,
  CONSTRAINT fk_kpi_horario FOREIGN KEY (id_horario_maestro) REFERENCES horarios_maestros (id_horario_maestro) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reportes_sistema (
  id_reporte              INT AUTO_INCREMENT PRIMARY KEY,
  id_horario_maestro      INT NOT NULL,
  id_usuario_generador    INT NULL,
  tipo_reporte            VARCHAR(50) NOT NULL,
  formato_salida          VARCHAR(15) NOT NULL,
  fecha_generacion        TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  parametros_filtro       JSON NULL,
  ruta_archivo_almacenado VARCHAR(255) NULL,
  CONSTRAINT fk_rep_horario FOREIGN KEY (id_horario_maestro) REFERENCES horarios_maestros (id_horario_maestro) ON DELETE CASCADE,
  CONSTRAINT fk_rep_usuario FOREIGN KEY (id_usuario_generador) REFERENCES usuarios (id_usuario) ON DELETE SET NULL
);

-- Bitácora: registra quién cambió qué. No tiene claves foráneas a propósito,
-- para que se conserve aunque se borre un horario.
CREATE TABLE IF NOT EXISTS bitacora_horarios (
  KEY idx_bitacora_horario_fecha (id_horario_maestro, fecha),
  id_bitacora          BIGINT AUTO_INCREMENT PRIMARY KEY,
  tabla                VARCHAR(50) NOT NULL,
  operacion            ENUM('INSERT', 'UPDATE', 'DELETE') NOT NULL,
  id_registro          INT NOT NULL,
  id_horario_maestro   INT NULL,
  datos_anteriores     JSON NULL,
  datos_nuevos         JSON NULL,
  usuario_bd           VARCHAR(100) NOT NULL,
  fecha                TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 8. PROCEDIMIENTOS DE VALIDACIÓN
-- Los triggers los llaman para no repetir las reglas en INSERT y UPDATE.
-- ---------------------------------------------------------------------

-- Terreno compartido. Conservar los índices de exclusividad para las demás clases.
SET @migrar_terreno = IF(EXISTS (
  SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='celdas_horario' AND column_name='terreno'
), 'SELECT 1',
'ALTER TABLE celdas_horario
 ADD COLUMN terreno BOOLEAN NOT NULL DEFAULT FALSE,
 ADD COLUMN grupo_terreno INT GENERATED ALWAYS AS (IF(terreno,id_seccion,0)) VIRTUAL,
 DROP INDEX conflicto_docente, DROP INDEX conflicto_espacio,
 ADD UNIQUE KEY conflicto_docente (id_horario_maestro,id_dia,id_bloque,id_docente,grupo_terreno),
 ADD UNIQUE KEY conflicto_espacio (id_horario_maestro,id_dia,id_bloque,id_espacio,grupo_terreno)');
PREPARE migrar FROM @migrar_terreno;
EXECUTE migrar;
DEALLOCATE PREPARE migrar;

SET @aula_opcional = IF(EXISTS (
  SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='celdas_horario' AND column_name='id_espacio' AND is_nullable='NO'
), 'ALTER TABLE celdas_horario MODIFY id_espacio INT NULL', 'SELECT 1');
PREPARE migrar FROM @aula_opcional;
EXECUTE migrar;
DEALLOCATE PREPARE migrar;

-- Compatibilidad con fichas agrupadas anteriormente como Planta.
SET @unefa_carga_base = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
         AND table_name='docentes' AND column_name='carga_base'),
  'SELECT 1',
  'ALTER TABLE docentes ADD COLUMN carga_base TINYINT UNSIGNED NULL'
);
PREPARE unefa_migracion FROM @unefa_carga_base;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

CREATE TABLE IF NOT EXISTS carga_lectiva_periodo (
  id_periodo INT NOT NULL,
  id_docente INT NOT NULL,
  horas_lectivas TINYINT UNSIGNED NOT NULL,
  CONSTRAINT chk_carga_positiva CHECK (horas_lectivas >= 1),
  PRIMARY KEY (id_periodo, id_docente),
  FOREIGN KEY (id_periodo) REFERENCES periodos_academicos(id_periodo) ON DELETE CASCADE,
  FOREIGN KEY (id_docente) REFERENCES docentes(id_docente) ON DELETE CASCADE
);

-- Modalidades de planta y contratación por hora.
START TRANSACTION;
INSERT INTO tipos_dedicacion (nombre, horas_minimas, horas_maximas) VALUES
  ('Tiempo variable', 0, 10),
  ('Medio tiempo', 0, 18),
  ('Tiempo completo', 0, 30),
  ('Dedicación exclusiva', 0, 36)
AS nuevo ON DUPLICATE KEY UPDATE horas_minimas=0, horas_maximas=nuevo.horas_maximas;

-- La versión anterior conservó el máximo de la modalidad original en carga_base.
UPDATE docentes d JOIN tipos_dedicacion anterior ON anterior.id_dedicacion=d.id_dedicacion
JOIN tipos_dedicacion modalidad ON modalidad.nombre=CASE d.carga_base
  WHEN 21 THEN 'Medio tiempo' WHEN 18 THEN 'Medio tiempo'
  WHEN 30 THEN 'Tiempo completo' WHEN 36 THEN 'Dedicación exclusiva' END
SET d.carga_base=NULL, d.id_dedicacion=modalidad.id_dedicacion
WHERE anterior.nombre='Planta';

DELETE FROM tipos_dedicacion WHERE nombre='Planta' AND NOT EXISTS (
  SELECT 1 FROM docentes d WHERE d.id_dedicacion=tipos_dedicacion.id_dedicacion
);
COMMIT;
ALTER TABLE tipos_dedicacion MODIFY horas_maximas TINYINT NOT NULL;

DELIMITER $$

CREATE PROCEDURE IF NOT EXISTS sp_validar_bloque_semanal (
  IN p_horario   INT,
  IN p_dia       INT,
  IN p_bloque    INT,
  IN p_seccion   INT,
  IN p_materia   INT,
  IN p_docente   INT,
  IN p_espacio   INT,
  IN p_excluir   INT,
  IN p_terreno   BOOLEAN
)
BEGIN
  DECLARE v_carrera_horario INT;
  DECLARE v_carrera_seccion INT;
  DECLARE v_carrera_materia INT;
  DECLARE v_n INT;
  DECLARE v_max_horas INT;
  DECLARE v_horas_actuales INT;
  DECLARE v_disponible TINYINT;

  SELECT id_carrera INTO v_carrera_horario
  FROM horarios_maestros WHERE id_horario_maestro = p_horario FOR UPDATE;

  IF p_terreno AND NOT EXISTS (
    SELECT 1 FROM materias m CROSS JOIN bloques_horas b
    WHERE m.id_materia=p_materia AND TRIM(m.nombre_asignatura) LIKE 'Defensa Integral%'
      AND p_dia IN (2,4) AND b.id_bloque=p_bloque
      AND (b.hora_inicio,b.hora_fin) IN (('07:00:00','07:45:00'),('07:45:00','08:30:00'))
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Franja no válida para terreno de Defensa Integral.';
  END IF;
  IF EXISTS (
    SELECT 1 FROM celdas_horario c WHERE c.id_horario_maestro=p_horario
      AND c.id_dia=p_dia AND c.id_bloque=p_bloque AND c.id_celda<>p_excluir
      AND (c.id_docente=p_docente OR c.id_espacio=p_espacio)
      AND NOT (p_terreno AND c.terreno)
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El docente o espacio ya tiene otra clase en ese bloque.';
  END IF;

  SELECT s.id_carrera INTO v_carrera_seccion
  FROM secciones sc JOIN semestres s ON s.id_semestre = sc.id_semestre
  WHERE sc.id_seccion = p_seccion;

  SELECT s.id_carrera INTO v_carrera_materia
  FROM materias m JOIN semestres s ON s.id_semestre = m.id_semestre
  WHERE m.id_materia = p_materia;

  IF v_carrera_seccion <> v_carrera_horario OR v_carrera_materia <> v_carrera_horario THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: la sección o la materia no pertenecen a la carrera del horario.';
  END IF;

  SELECT COUNT(*) INTO v_n FROM materia_seccion
  WHERE id_seccion = p_seccion AND id_materia = p_materia;
  IF v_n = 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: la materia no está asignada a esa sección.';
  END IF;

  SELECT COUNT(*) INTO v_n FROM docentes_materias
  WHERE id_docente = p_docente AND id_materia = p_materia;
  IF v_n = 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: el docente no está habilitado para dictar esta materia.';
  END IF;

  SELECT COUNT(*) INTO v_n
  FROM docentes d JOIN estatus_docentes e ON e.id_estatus_docente = d.id_estatus_docente
  WHERE d.id_docente = p_docente AND e.estatus = 'Activo' AND d.aprobado_desarrollo_docente = 1;
  IF v_n = 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: el docente no está activo o no fue aprobado por Desarrollo Docente.';
  END IF;

  SELECT COUNT(*) INTO v_n
  FROM espacios es JOIN estatus_espacios ee ON ee.id_estatus_espacio = es.id_estatus_espacio
  WHERE es.id_espacio = p_espacio AND ee.estatus = 'Activo';
  IF p_terreno AND p_espacio IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Terreno no reserva salón.';
  ELSEIF NOT p_terreno AND v_n = 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: el espacio no está activo.';
  END IF;

  SELECT COALESCE((
    SELECT dd.esta_disponible
    FROM disponibilidad_docentes dd
    JOIN horarios_maestros hm ON hm.id_periodo = dd.id_periodo
    WHERE hm.id_horario_maestro = p_horario
      AND dd.id_docente = p_docente
      AND dd.id_dia = p_dia
      AND dd.id_bloque = p_bloque
  ), 1) INTO v_disponible;
  IF v_disponible = 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: el docente no está disponible en ese día y bloque.';
  END IF;

  SELECT LEAST(td.horas_maximas,COALESCE(cp.horas_lectivas,IF(td.nombre='Tiempo variable',0,td.horas_maximas)))
    INTO v_max_horas
  FROM docentes d JOIN tipos_dedicacion td ON td.id_dedicacion = d.id_dedicacion
  JOIN horarios_maestros hm ON hm.id_horario_maestro=p_horario
  LEFT JOIN carga_lectiva_periodo cp ON cp.id_docente=d.id_docente AND cp.id_periodo=hm.id_periodo
  WHERE d.id_docente = p_docente;

  SELECT COUNT(DISTINCT id_dia,id_bloque) INTO v_horas_actuales FROM celdas_horario
  WHERE id_horario_maestro = p_horario
    AND id_docente = p_docente
    AND id_celda <> p_excluir AND NOT (id_dia=p_dia AND id_bloque=p_bloque);
  IF v_horas_actuales + 1 > v_max_horas THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: el docente supera el máximo de horas semanales de su dedicación.';
  END IF;
END$$

CREATE PROCEDURE IF NOT EXISTS sp_validar_materia_seccion (
  IN p_seccion  INT,
  IN p_materia  INT,
  IN p_docente  INT
)
BEGIN
  DECLARE v_carrera_seccion INT;
  DECLARE v_carrera_materia INT;
  DECLARE v_n INT;

  SELECT s.id_carrera INTO v_carrera_seccion
  FROM secciones sc JOIN semestres s ON s.id_semestre = sc.id_semestre
  WHERE sc.id_seccion = p_seccion;

  SELECT s.id_carrera INTO v_carrera_materia
  FROM materias m JOIN semestres s ON s.id_semestre = m.id_semestre
  WHERE m.id_materia = p_materia;

  IF v_carrera_seccion <> v_carrera_materia THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'Error: la materia no pertenece a la carrera de la sección.';
  END IF;

  IF p_docente IS NOT NULL THEN
    SELECT COUNT(*) INTO v_n FROM docentes_materias
    WHERE id_docente = p_docente AND id_materia = p_materia;
    IF v_n = 0 THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Error: el docente asignado no está habilitado para dictar esta materia.';
    END IF;
  END IF;
END$$

-- ---------------------------------------------------------------------
-- 9. TRIGGERS
-- ---------------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_celdas_validar_bi$$
CREATE TRIGGER trg_celdas_validar_bi
BEFORE INSERT ON celdas_horario
FOR EACH ROW
BEGIN
  CALL sp_validar_bloque_semanal(NEW.id_horario_maestro, NEW.id_dia, NEW.id_bloque,
                        NEW.id_seccion, NEW.id_materia, NEW.id_docente,
                        NEW.id_espacio, 0, NEW.terreno);
END$$

DROP TRIGGER IF EXISTS trg_celdas_validar_bu$$
CREATE TRIGGER trg_celdas_validar_bu
BEFORE UPDATE ON celdas_horario
FOR EACH ROW
BEGIN
  CALL sp_validar_bloque_semanal(NEW.id_horario_maestro, NEW.id_dia, NEW.id_bloque,
                        NEW.id_seccion, NEW.id_materia, NEW.id_docente,
                        NEW.id_espacio, OLD.id_celda, NEW.terreno);
END$$

CREATE TRIGGER IF NOT EXISTS trg_materia_seccion_validar_bi
BEFORE INSERT ON materia_seccion
FOR EACH ROW
BEGIN
  CALL sp_validar_materia_seccion(NEW.id_seccion, NEW.id_materia, NEW.id_docente);
END$$

CREATE TRIGGER IF NOT EXISTS trg_materia_seccion_validar_bu
BEFORE UPDATE ON materia_seccion
FOR EACH ROW
BEGIN
  CALL sp_validar_materia_seccion(NEW.id_seccion, NEW.id_materia, NEW.id_docente);
END$$

-- Bitácora de celdas
CREATE TRIGGER IF NOT EXISTS trg_bitacora_celdas_ai
AFTER INSERT ON celdas_horario
FOR EACH ROW
BEGIN
  INSERT INTO bitacora_horarios (tabla, operacion, id_registro, id_horario_maestro,
                                 datos_anteriores, datos_nuevos, usuario_bd)
  VALUES ('celdas_horario', 'INSERT', NEW.id_celda, NEW.id_horario_maestro, NULL,
          JSON_OBJECT('id_dia', NEW.id_dia, 'id_bloque', NEW.id_bloque,
                      'id_seccion', NEW.id_seccion, 'id_materia', NEW.id_materia,
                      'id_docente', NEW.id_docente, 'id_espacio', NEW.id_espacio),
          USER());
END$$

CREATE TRIGGER IF NOT EXISTS trg_bitacora_celdas_au
AFTER UPDATE ON celdas_horario
FOR EACH ROW
BEGIN
  INSERT INTO bitacora_horarios (tabla, operacion, id_registro, id_horario_maestro,
                                 datos_anteriores, datos_nuevos, usuario_bd)
  VALUES ('celdas_horario', 'UPDATE', NEW.id_celda, NEW.id_horario_maestro,
          JSON_OBJECT('id_dia', OLD.id_dia, 'id_bloque', OLD.id_bloque,
                      'id_seccion', OLD.id_seccion, 'id_materia', OLD.id_materia,
                      'id_docente', OLD.id_docente, 'id_espacio', OLD.id_espacio),
          JSON_OBJECT('id_dia', NEW.id_dia, 'id_bloque', NEW.id_bloque,
                      'id_seccion', NEW.id_seccion, 'id_materia', NEW.id_materia,
                      'id_docente', NEW.id_docente, 'id_espacio', NEW.id_espacio),
          USER());
END$$

CREATE TRIGGER IF NOT EXISTS trg_bitacora_celdas_ad
AFTER DELETE ON celdas_horario
FOR EACH ROW
BEGIN
  INSERT INTO bitacora_horarios (tabla, operacion, id_registro, id_horario_maestro,
                                 datos_anteriores, datos_nuevos, usuario_bd)
  VALUES ('celdas_horario', 'DELETE', OLD.id_celda, OLD.id_horario_maestro,
          JSON_OBJECT('id_dia', OLD.id_dia, 'id_bloque', OLD.id_bloque,
                      'id_seccion', OLD.id_seccion, 'id_materia', OLD.id_materia,
                      'id_docente', OLD.id_docente, 'id_espacio', OLD.id_espacio),
          NULL, USER());
END$$

-- Bitácora de estado de horarios (Borrador → Revisado → Publicado)
CREATE TRIGGER IF NOT EXISTS trg_bitacora_horario_estado_au
AFTER UPDATE ON horarios_maestros
FOR EACH ROW
BEGIN
  IF OLD.estado <> NEW.estado THEN
    INSERT INTO bitacora_horarios (tabla, operacion, id_registro, id_horario_maestro,
                                   datos_anteriores, datos_nuevos, usuario_bd)
    VALUES ('horarios_maestros', 'UPDATE', NEW.id_horario_maestro, NEW.id_horario_maestro,
            JSON_OBJECT('estado', OLD.estado),
            JSON_OBJECT('estado', NEW.estado),
            USER());
  END IF;
END$$

-- La bitácora es de solo escritura: no se puede modificar ni borrar.
CREATE TRIGGER IF NOT EXISTS trg_bitacora_no_update
BEFORE UPDATE ON bitacora_horarios
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'Error: la bitácora no se puede modificar.';
END$$

CREATE TRIGGER IF NOT EXISTS trg_bitacora_no_delete
BEFORE DELETE ON bitacora_horarios
FOR EACH ROW
BEGIN
  SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'Error: la bitácora no se puede borrar.';
END$$

DELIMITER ;

-- ---------------------------------------------------------------------
-- 10. Permisos por rol
-- Nota: los roles limitan qué tablas puede tocar cada tipo de usuario.
-- Que un coordinador vea solo SU carrera debe controlarlo la aplicación
-- (filtrando por usuarios.id_carrera), porque MySQL no filtra filas por usuario.
-- ---------------------------------------------------------------------

CREATE ROLE IF NOT EXISTS rol_superadmin, rol_coordinador, rol_consulta;

GRANT ALL PRIVILEGES ON sistema_horarios_unefa.* TO rol_superadmin;

GRANT SELECT ON sistema_horarios_unefa.* TO rol_consulta;

-- El coordinador solo escribe en las tablas de armado de horarios.
GRANT SELECT ON sistema_horarios_unefa.turnos_academicos TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.bloques_horas TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.dias_semana TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.tipos_dedicacion TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.estatus_docentes TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.estatus_espacios TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.estatus_secciones TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.carreras TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.semestres TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.periodos_academicos TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.espacios TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.docentes TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.docentes_materias TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.materias TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.variaciones_docentes TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.historico_kpis TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.reportes_sistema TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.secciones TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.materia_seccion TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.celdas_horario TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.horarios_maestros TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.disponibilidad_docentes TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.secciones TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.materia_seccion TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.celdas_horario TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.horarios_maestros TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.disponibilidad_docentes TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.reportes_sistema TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.historico_kpis TO rol_coordinador;
-- El coordinador no tiene acceso a usuarios ni a la bitácora.

-- Ejemplo de creación de usuario (cambiar la clave antes de usarlo):
-- CREATE USER 'coord_sistemas'@'localhost' IDENTIFIED BY 'CAMBIAR_CLAVE_SEGURA';
-- GRANT rol_coordinador TO 'coord_sistemas'@'localhost';
-- SET DEFAULT ROLE rol_coordinador TO 'coord_sistemas'@'localhost';

-- ---------------------------------------------------------------------
-- 11. Catálogos fijos (solo estructura: estatus, turnos, bloques, días y dedicaciones).
-- Carreras, semestres, docentes, materias, espacios y secciones
-- se registran desde el sistema.
-- ---------------------------------------------------------------------

INSERT INTO estatus_docentes (estatus) VALUES ('Activo'), ('Inactivo')
ON DUPLICATE KEY UPDATE estatus = estatus_docentes.estatus;
INSERT INTO estatus_espacios (estatus) VALUES ('Activo'), ('Inactivo')
ON DUPLICATE KEY UPDATE estatus = estatus_espacios.estatus;
INSERT INTO estatus_secciones (estatus) VALUES ('Activo'), ('Inactivo')
ON DUPLICATE KEY UPDATE estatus = estatus_secciones.estatus;

INSERT INTO turnos_academicos (id_turno, nombre_turno, hora_inicio, hora_fin) VALUES
  (1, 'Diurno', '07:00', '12:15'),
  (2, 'Vespertino', '13:00', '17:30')
ON DUPLICATE KEY UPDATE id_turno = turnos_academicos.id_turno;

-- Diurno de 07:00 a 13:00. El octavo bloque se agrega al final para conservar los identificadores.
INSERT INTO bloques_horas (id_turno, numero_bloque, hora_inicio, hora_fin) VALUES
  (1, 1, '07:00', '07:45'),
  (1, 2, '07:45', '08:30'),
  (1, 3, '08:30', '09:15'),
  (1, 4, '09:15', '10:00'),
  (1, 5, '10:00', '10:45'),
  (1, 6, '10:45', '11:30'),
  (1, 7, '11:30', '12:15'),
  -- Vespertino: 6 bloques de 45 min (1:00–5:30 pm)
  (2, 1, '13:00', '13:45'),
  (2, 2, '13:45', '14:30'),
  (2, 3, '14:30', '15:15'),
  (2, 4, '15:15', '16:00'),
  (2, 5, '16:00', '16:45'),
  (2, 6, '16:45', '17:30')
ON DUPLICATE KEY UPDATE id_turno = bloques_horas.id_turno;

UPDATE turnos_academicos SET hora_fin='13:00' WHERE nombre_turno='Diurno' AND hora_fin='12:15';
INSERT INTO bloques_horas (id_turno,numero_bloque,hora_inicio,hora_fin)
SELECT t.id_turno,8,'12:15','13:00' FROM turnos_academicos t
WHERE t.nombre_turno='Diurno' AND NOT EXISTS (
  SELECT 1 FROM bloques_horas b WHERE b.hora_inicio='12:15' AND b.hora_fin='13:00'
);

INSERT INTO dias_semana (id_dia, nombre_dia) VALUES
  (1, 'Lunes'), (2, 'Martes'), (3, 'Miércoles'), (4, 'Jueves'), (5, 'Viernes'), (6, 'Sábado')
ON DUPLICATE KEY UPDATE id_dia = dias_semana.id_dia;

-- Actualización de la planificación por período. Ejecutar como script completo.
-- Conserva las secciones anteriores con id_periodo NULL para consultar sus horarios y poder copiarlas.
USE sistema_horarios_unefa;

-- Accesibilidad: el número físico se registra en nombre_ubicacion, no en el código SICEU.
SET @unefa_alter_planta = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'espacios' AND column_name = 'planta'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.espacios ADD COLUMN planta TINYINT
   GENERATED ALWAYS AS (CASE WHEN TRIM(nombre_ubicacion) REGEXP ''^[12]-[0-9]{2}([[:space:]]|$)''
     THEN LEFT(TRIM(nombre_ubicacion),1) ELSE NULL END) VIRTUAL'
);
PREPARE unefa_migracion FROM @unefa_alter_planta;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

SET @unefa_alter_accesibilidad = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'docentes' AND column_name = 'requiere_planta_baja'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.docentes ADD COLUMN requiere_planta_baja TINYINT(1) NOT NULL DEFAULT 0'
);
PREPARE unefa_migracion FROM @unefa_alter_accesibilidad;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

SET @unefa_alter_laboratorio = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'materias' AND column_name = 'requiere_laboratorio'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.materias ADD COLUMN requiere_laboratorio BOOLEAN NOT NULL DEFAULT FALSE'
);
PREPARE unefa_migracion FROM @unefa_alter_laboratorio;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

-- Sustituciones sobre una versión publicada. La ausencia de docente reserva el bloque.
CREATE TABLE IF NOT EXISTS configuracion_sistema (
  id TINYINT PRIMARY KEY CHECK (id = 1),
  sustituciones_habilitadas BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;
INSERT IGNORE INTO configuracion_sistema (id) VALUES (1);

SET @unefa_alter_variaciones = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'variaciones_docentes' AND column_name = 'id_horario_maestro'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.variaciones_docentes
   MODIFY id_docente_sale INT NULL, MODIFY id_docente_entra INT NULL,
   MODIFY estado ENUM(''Pendiente'',''Aprobada'',''Rechazada'',''En evaluación'') NOT NULL DEFAULT ''Pendiente'',
   ADD COLUMN id_horario_maestro INT NULL,
   ADD COLUMN fecha_fin DATE NULL,
   ADD COLUMN nivel TINYINT NOT NULL DEFAULT 1,
   ADD COLUMN id_usuario_resolucion INT NULL,
   ADD COLUMN fecha_resolucion DATETIME NULL,
   ADD CONSTRAINT fk_var_horario FOREIGN KEY (id_horario_maestro) REFERENCES horarios_maestros(id_horario_maestro),
   ADD CONSTRAINT fk_var_resolucion FOREIGN KEY (id_usuario_resolucion) REFERENCES usuarios(id_usuario),
   ADD CONSTRAINT chk_var_fechas CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_efectiva)'
);
PREPARE unefa_migracion FROM @unefa_alter_variaciones;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

CREATE TABLE IF NOT EXISTS variacion_bloques (
  id_variacion INT NOT NULL,
  id_celda INT NOT NULL,
  sustituir BOOLEAN NOT NULL,
  docente_anterior INT NULL,
  dia_anterior INT NOT NULL,
  bloque_anterior INT NOT NULL,
  espacio_anterior INT NULL,
  id_docente INT NULL,
  id_dia INT NOT NULL,
  id_bloque INT NOT NULL,
  id_espacio INT NULL,
  PRIMARY KEY(id_variacion,id_celda),
  FOREIGN KEY (id_variacion) REFERENCES variaciones_docentes(id_variacion),
  FOREIGN KEY (id_celda) REFERENCES celdas_horario(id_celda),
  FOREIGN KEY (docente_anterior) REFERENCES docentes(id_docente),
  FOREIGN KEY (espacio_anterior) REFERENCES espacios(id_espacio),
  FOREIGN KEY (dia_anterior) REFERENCES dias_semana(id_dia),
  FOREIGN KEY (bloque_anterior) REFERENCES bloques_horas(id_bloque),
  FOREIGN KEY (id_docente) REFERENCES docentes(id_docente),
  FOREIGN KEY (id_espacio) REFERENCES espacios(id_espacio),
  FOREIGN KEY (id_dia) REFERENCES dias_semana(id_dia),
  FOREIGN KEY (id_bloque) REFERENCES bloques_horas(id_bloque)
);

SET @aula_variacion = IF(EXISTS (
  SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='variacion_bloques' AND column_name IN ('id_espacio','espacio_anterior') AND is_nullable='NO'
), 'ALTER TABLE variacion_bloques MODIFY espacio_anterior INT NULL, MODIFY id_espacio INT NULL', 'SELECT 1');
PREPARE migrar FROM @aula_variacion;
EXECUTE migrar;
DEALLOCATE PREPARE migrar;

SET @unefa_reparto = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'materia_seccion' AND column_name = 'reparto_bloques'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.materia_seccion ADD COLUMN reparto_bloques VARCHAR(24) NULL'
);
PREPARE unefa_migracion FROM @unefa_reparto;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

SET @unefa_alter_aula_obligatoria = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'materia_seccion' AND column_name = 'id_aula_obligatoria'),
  'SELECT 1',
  'ALTER TABLE sistema_horarios_unefa.materia_seccion ADD COLUMN id_aula_obligatoria INT NULL,
   ADD CONSTRAINT fk_ms_aula_obligatoria FOREIGN KEY (id_aula_obligatoria)
   REFERENCES sistema_horarios_unefa.espacios(id_espacio)'
);
PREPARE unefa_migracion FROM @unefa_alter_aula_obligatoria;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

SET @unefa_alter_secciones = IF(
  EXISTS(SELECT 1 FROM information_schema.columns WHERE table_schema = 'sistema_horarios_unefa'
         AND table_name = 'secciones' AND column_name = 'id_periodo'),
  'SELECT ''Secciones por período: ya actualizado'' AS resultado',
  'ALTER TABLE sistema_horarios_unefa.secciones
   ADD COLUMN id_periodo INT NULL,
   DROP INDEX codigo_grupo,
   DROP INDEX uq_seccion_semestre,
   ADD KEY idx_seccion_semestre (id_semestre),
   ADD UNIQUE KEY uq_seccion_codigo_periodo (id_periodo, codigo_grupo),
   ADD UNIQUE KEY uq_seccion_semestre_periodo (id_periodo, id_semestre, identificador),
   ADD CONSTRAINT fk_secciones_periodo FOREIGN KEY (id_periodo) REFERENCES periodos_academicos (id_periodo)'
);
PREPARE unefa_migracion FROM @unefa_alter_secciones;
EXECUTE unefa_migracion;
DEALLOCATE PREPARE unefa_migracion;

DELIMITER $$
CREATE TRIGGER IF NOT EXISTS sistema_horarios_unefa.trg_celdas_periodo_bi
BEFORE INSERT ON sistema_horarios_unefa.celdas_horario
FOR EACH ROW
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM secciones s JOIN horarios_maestros h ON h.id_periodo = s.id_periodo
    WHERE s.id_seccion = NEW.id_seccion AND h.id_horario_maestro = NEW.id_horario_maestro
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La sección no pertenece al período del horario.';
  END IF;
END$$

CREATE TRIGGER IF NOT EXISTS sistema_horarios_unefa.trg_celdas_periodo_bu
BEFORE UPDATE ON sistema_horarios_unefa.celdas_horario
FOR EACH ROW
BEGIN
  IF (OLD.id_seccion <> NEW.id_seccion OR OLD.id_horario_maestro <> NEW.id_horario_maestro)
     AND NOT EXISTS (
       SELECT 1 FROM secciones s JOIN horarios_maestros h ON h.id_periodo = s.id_periodo
       WHERE s.id_seccion = NEW.id_seccion AND h.id_horario_maestro = NEW.id_horario_maestro
     ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La sección no pertenece al período del horario.';
  END IF;
END$$
DELIMITER ;

SELECT 'Planificación por período disponible' AS resultado;

-- Inventario inicial del piloto de Ingeniería de Sistemas.
-- Fuente: resumen de asignación II-2023 y la reseña de aulas, con los ajustes confirmados para 017 y 035.
-- El código SICEU se guarda como texto para conservar los ceros iniciales.
-- La carga añade los códigos faltantes. Los espacios existentes se revisan y editan desde la aplicación.

DROP TEMPORARY TABLE IF EXISTS sistema_horarios_unefa.tmp_espacios_sistemas_2023;
CREATE TEMPORARY TABLE sistema_horarios_unefa.tmp_espacios_sistemas_2023 (
  codigo VARCHAR(20) PRIMARY KEY,
  ubicacion VARCHAR(100) NOT NULL,
  tipo VARCHAR(50) NOT NULL,
  estatus VARCHAR(20) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT INTO sistema_horarios_unefa.tmp_espacios_sistemas_2023 (codigo, ubicacion, tipo, estatus) VALUES
  ('001', '1-01 (referencia del resumen)', 'Referencia SICEU', 'Inactivo'),
  ('003', '1-03 (referencia del resumen)', 'Referencia SICEU', 'Inactivo'),
  ('005', '1-05', 'Aula', 'Activo'),
  ('008', '1-08', 'Aula', 'Activo'),
  ('012', '1-12', 'Aula', 'Activo'),
  ('013', '1-13', 'Aula', 'Activo'),
  ('014', '1-14', 'Aula', 'Activo'),
  ('017', '2-04', 'Aula', 'Activo'),
  ('018', '2-03', 'Aula', 'Activo'),
  ('021', '2-06', 'Aula', 'Activo'),
  ('022', '2-07', 'Aula', 'Activo'),
  ('023', '2-08', 'Aula', 'Activo'),
  ('024', '2-09', 'Aula', 'Activo'),
  ('030', '2-15', 'Aula', 'Activo'),
  ('035', 'Salón de usos múltiples (antes Informática II)', 'Salón de usos múltiples', 'Activo'),
  ('048', 'Estacionamiento', 'Ambiente', 'Activo'),
  ('051', 'Estadio Eduardo «Tata» Amaya', 'Ambiente', 'Activo');

-- La capacidad normal usa el valor predeterminado del esquema. La capacidad actual queda pendiente.
INSERT INTO sistema_horarios_unefa.espacios
  (codigo_aula, nombre_ubicacion, tipo_espacio, id_estatus_espacio)
SELECT origen.codigo, origen.ubicacion, origen.tipo, estado.id_estatus_espacio
FROM sistema_horarios_unefa.tmp_espacios_sistemas_2023 AS origen
JOIN sistema_horarios_unefa.estatus_espacios AS estado ON estado.estatus = origen.estatus
LEFT JOIN sistema_horarios_unefa.espacios AS destino ON destino.codigo_aula = origen.codigo
WHERE destino.id_espacio IS NULL
  AND (SELECT COUNT(*) FROM sistema_horarios_unefa.estatus_espacios
       WHERE estatus IN ('Activo', 'Inactivo')) = 2;

SELECT ROW_COUNT() AS espacios_agregados;

-- Las diferencias en registros previos quedan visibles para revisarlas desde Espacios.
SELECT origen.codigo AS codigo_siceu, origen.ubicacion AS ubicacion_propuesta,
       destino.nombre_ubicacion AS ubicacion_registrada, destino.tipo_espacio AS tipo_registrado,
       estado.estatus AS estatus_registrado,
       CASE
         WHEN destino.id_espacio IS NULL THEN 'Sin cargar'
         WHEN destino.nombre_ubicacion = origen.ubicacion AND destino.tipo_espacio = origen.tipo
            AND estado.estatus = origen.estatus THEN 'Coincide'
         ELSE 'Revisar en Espacios'
       END AS revision
FROM sistema_horarios_unefa.tmp_espacios_sistemas_2023 AS origen
LEFT JOIN sistema_horarios_unefa.espacios AS destino ON destino.codigo_aula = origen.codigo
LEFT JOIN sistema_horarios_unefa.estatus_espacios AS estado
  ON estado.id_estatus_espacio = destino.id_estatus_espacio
ORDER BY origen.codigo;

CREATE TABLE IF NOT EXISTS responsables_espacios (
  id_espacio INT PRIMARY KEY,
  id_carrera INT NOT NULL,
  FOREIGN KEY (id_espacio) REFERENCES espacios(id_espacio) ON DELETE CASCADE,
  FOREIGN KEY (id_carrera) REFERENCES carreras(id_carrera)
);

-- Pensum diurno 2010 de Ingeniería de Sistemas.
-- Ejecutar como script completo en una conexión autorizada de MySQL Workbench.
-- Requiere el esquema sistema_horarios_unefa y sus tablas carreras, semestres y materias.
-- Las claves SIS-07/08-ET y ENT son internas. TGR-30010 no tiene bloques semanales.
CREATE TABLE IF NOT EXISTS pensum_sistemas_2010 (
  codigo VARCHAR(20) PRIMARY KEY,
  asignatura VARCHAR(150) NOT NULL,
  semestre TINYINT NULL,
  teoria TINYINT NOT NULL,
  practica TINYINT NOT NULL,
  laboratorio TINYINT NOT NULL,
  uc TINYINT NOT NULL,
  requisitos VARCHAR(80) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

DROP PROCEDURE IF EXISTS sistema_horarios_unefa.cargar_pensum_sistemas_2010_p59;
DELIMITER $$
CREATE PROCEDURE sistema_horarios_unefa.cargar_pensum_sistemas_2010_p59()
SQL SECURITY INVOKER
BEGIN
  DECLARE bloqueo INT DEFAULT 0;
  DECLARE carrera INT;
  DECLARE coincidencias INT;
  DECLARE nombre VARCHAR(100);
  DECLARE semestres_creados INT;
  DECLARE materias_creadas INT;
  DECLARE conflictos TEXT;
  DECLARE mensaje VARCHAR(128);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    IF bloqueo = 1 THEN
      DO RELEASE_LOCK('unefa:pensum:diurno-2010:sis');
    END IF;
    RESIGNAL;
  END;

  SELECT GET_LOCK('unefa:pensum:diurno-2010:sis', 8) INTO bloqueo;
  IF COALESCE(bloqueo, 0) <> 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Hay otra carga del pensum en curso.';
  END IF;

  START TRANSACTION;

  INSERT INTO pensum_sistemas_2010
    (codigo, asignatura, semestre, teoria, practica, laboratorio, uc, requisitos)
  VALUES
    ('ADG-25132', 'Educación Ambiental', 1, 2, 1, 0, 2, ''),
    ('ADG-25123', 'Hombre, Sociedad, Ciencia y Tec.', 1, 2, 2, 0, 3, ''),
    ('IDM-24113', 'Inglés I', 1, 2, 2, 0, 3, ''),
    ('MAT-21212', 'Dibujo', 1, 1, 3, 0, 2, ''),
    ('MAT-21215', 'Matemática I', 1, 4, 2, 0, 5, 'CO.MAT-21524'),
    ('MAT-21524', 'Geometría Analítica', 1, 3, 2, 0, 4, 'CO.MAT-21215'),
    ('ADG-25131', 'Seminario I', 1, 1, 0, 0, 1, ''),
    ('DIN-21113', 'Defensa Integral de la Nación I', 1, 2, 2, 0, 3, ''),
    ('IDM-24123', 'Inglés II', 2, 2, 2, 0, 3, 'IDM-24113'),
    ('QUF-22014', 'Química General', 2, 2, 2, 3, 4, ''),
    ('QUF-23015', 'Física I', 2, 4, 2, 2, 5, 'MAT-21215/MAT-21524'),
    ('MAT-21225', 'Matemática II', 2, 4, 2, 0, 5, 'MAT-21215/MAT-21524'),
    ('MAT-21114', 'Álgebra Lineal', 2, 2, 4, 0, 4, 'MAT-21215/MAT-21524'),
    ('ADG-25141', 'Seminario II', 2, 1, 0, 0, 1, 'ADG-25131'),
    ('DIN-21123', 'Defensa Integral de la Nación II', 2, 2, 2, 0, 3, 'DIN-21113'),
    ('QUF-23025', 'Física II', 3, 4, 2, 2, 5, 'QUF-23015/MAT-21225'),
    ('MAT-21235', 'Matemática III', 3, 4, 2, 0, 5, 'MAT-21225'),
    ('MAT-21414', 'Probabilidades y Estadística', 3, 2, 4, 0, 4, 'MAT-21225'),
    ('SYC-22113', 'Programación', 3, 2, 0, 3, 3, 'MAT-21114'),
    ('AGG-22313', 'Sistemas Administrativos', 3, 3, 3, 0, 4, ''),
    ('DIN-21133', 'Defensa Integral de la Nación III', 3, 2, 2, 0, 3, 'DIN-21123'),
    ('SYC-32114', 'Teoría de los Sistemas', 4, 3, 3, 0, 4, ''),
    ('MAT-31714', 'Cálculo Numérico', 4, 3, 3, 0, 4, 'MAT-21235'),
    ('MAT-31214', 'Lógica Matemática', 4, 3, 3, 0, 4, 'MAT-21114'),
    ('SYC-32225', 'Lenguajes de Programación I', 4, 4, 0, 3, 5, 'SYC-22113'),
    ('SYC-32414', 'Procesamiento de Datos', 4, 3, 0, 3, 4, 'SYC-22113'),
    ('AGL-30214', 'Sistemas de Producción', 4, 3, 3, 0, 4, 'AGG-22313'),
    ('DIN-31143', 'Defensa Integral de la Nación IV', 4, 2, 2, 0, 3, 'DIN-21133'),
    ('MAT-31114', 'Teoría de Grafos', 5, 3, 3, 0, 4, 'MAT-31213/MAT-21413'),
    ('SYC-32235', 'Lenguajes de Programación II', 5, 4, 0, 3, 5, 'SYC-32225'),
    ('MAT-30925', 'Investigación de Operaciones', 5, 4, 3, 0, 5, 'MAT-31714'),
    ('ELN-30514', 'Circuitos Lógicos', 5, 3, 2, 0, 4, 'MAT-31214'),
    ('SYC-32514', 'Análisis de Sistemas', 5, 3, 3, 0, 4, 'SYC-32114'),
    ('SYC-32614', 'Bases de Datos', 5, 3, 0, 3, 4, 'SYC-32114'),
    ('DIN-31153', 'Defensa Integral de la Nación V', 5, 2, 2, 0, 3, 'DIN-31143'),
    ('MAT-30935', 'Optimización No Lineal', 6, 4, 3, 0, 5, 'MAT-30925'),
    ('SYC-32245', 'Lenguajes de Programación III', 6, 4, 0, 3, 5, 'SYC-32235'),
    ('MAT-31414', 'Procesos Estocásticos', 6, 3, 3, 0, 4, 'MAT-30925/MAT-31114'),
    ('SYC-30525', 'Arquitectura del Computador', 6, 4, 3, 0, 5, 'ELN-30514'),
    ('SYC-32524', 'Diseño de Sistemas', 6, 3, 3, 0, 4, 'SYC-32514'),
    ('SYC-30834', 'Sistemas Operativos', 6, 3, 0, 3, 4, 'CO-SYC-30525'),
    ('DIN-31163', 'Defensa Integral de la Nación VI', 6, 2, 2, 0, 3, 'DIN-31153'),
    ('ACT-13010', 'Cultura y Comunicación', 6, 2, 0, 0, 0, ''),
    ('SYC-32714', 'Implantación de Sistemas', 7, 3, 3, 0, 4, 'SYC-32524'),
    ('ADG-30214', 'Metodología de la Investigación', 7, 3, 2, 0, 4, ''),
    ('MAT-30945', 'Simulación y Modelos', 7, 4, 0, 3, 5, 'MAT-30935/MAT-31414'),
    ('SYC-31644', 'Redes', 7, 3, 0, 3, 4, 'SYC-30834'),
    ('ADG-30224', 'Gerencia de la Informática', 7, 3, 2, 0, 4, ''),
    ('SIS-07-ET', 'Electiva Técnica', 7, 3, 0, 0, 3, ''),
    ('SIS-07-ENT', 'Electiva No Técnica', 7, 3, 0, 0, 3, ''),
    ('DIN-31173', 'Defensa Integral de la Nación VII', 7, 2, 2, 0, 3, 'DIN-31163'),
    ('MAT-31314', 'Teoría de Decisiones', 8, 3, 2, 0, 4, 'MAT-30945'),
    ('SYC-32814', 'Auditoría de Sistemas', 8, 3, 3, 0, 4, 'SYC-32714'),
    ('CJU-37314', 'Marco Legal para el Ejercicio de la Ingeniería', 8, 4, 0, 0, 4, ''),
    ('TTC-31154', 'Teleprocesos', 8, 3, 3, 0, 4, 'SYC-31644'),
    ('SIS-08-ET', 'Electiva Técnica', 8, 3, 0, 0, 3, ''),
    ('SIS-08-ENT', 'Electiva No Técnica', 8, 3, 0, 0, 3, ''),
    ('DIN-31183', 'Defensa Integral de la Nación VIII', 8, 2, 2, 0, 3, 'DIN-31173'),
    ('ACT-11010', 'Tradición, Cultura y Folklore Local', 8, 2, 0, 0, 0, ''),
    ('TGR-30010', 'Trabajo Especial de Grado', NULL, 0, 0, 0, 10, '214 UC')
  AS nuevo ON DUPLICATE KEY UPDATE
    asignatura=nuevo.asignatura, semestre=nuevo.semestre, teoria=nuevo.teoria,
    practica=nuevo.practica, laboratorio=nuevo.laboratorio, uc=nuevo.uc, requisitos=nuevo.requisitos;

  SELECT COUNT(*), MIN(id_carrera) INTO coincidencias, carrera
  FROM sistema_horarios_unefa.carreras
  WHERE TRIM(nombre_carrera) COLLATE utf8mb4_0900_ai_ci IN
    ('Ingeniería de Sistemas', 'Ingeniería en Sistemas', 'Sistemas');

  IF coincidencias > 1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Hay más de una carrera identificada como Ingeniería de Sistemas.';
  END IF;

  IF carrera IS NULL THEN
    IF EXISTS (SELECT 1 FROM sistema_horarios_unefa.carreras WHERE codigo_carrera = 'SIS') THEN
      SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El código SIS ya pertenece a otra carrera.';
    END IF;
    INSERT INTO sistema_horarios_unefa.carreras (codigo_carrera, nombre_carrera)
      VALUES ('SIS', 'Ingeniería de Sistemas');
    SET carrera = LAST_INSERT_ID();
  END IF;

  SELECT nombre_carrera INTO nombre
  FROM sistema_horarios_unefa.carreras WHERE id_carrera = carrera FOR UPDATE;

  INSERT INTO sistema_horarios_unefa.semestres (id_carrera, numero_semestre)
  SELECT DISTINCT carrera, p.semestre
  FROM pensum_sistemas_2010 p
  LEFT JOIN sistema_horarios_unefa.semestres s
    ON s.id_carrera = carrera AND s.numero_semestre = p.semestre
  WHERE p.semestre IS NOT NULL AND s.id_semestre IS NULL;
  SET semestres_creados = ROW_COUNT();

  SELECT GROUP_CONCAT(m.codigo_materia ORDER BY m.codigo_materia SEPARATOR ', ') INTO conflictos
  FROM pensum_sistemas_2010 p
  JOIN sistema_horarios_unefa.materias m ON m.codigo_materia = p.codigo
  JOIN sistema_horarios_unefa.semestres s ON s.id_carrera = carrera AND s.numero_semestre = p.semestre
  WHERE m.id_semestre <> s.id_semestre
     OR TRIM(m.nombre_asignatura) <> p.asignatura
     OR m.horas_teoricas <> p.teoria OR m.horas_practicas <> p.practica OR m.horas_laboratorio <> p.laboratorio;

  IF conflictos IS NOT NULL THEN
    SET mensaje = LEFT(CONCAT('Se canceló la carga. Revisa los códigos con datos distintos: ', conflictos), 128);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = mensaje;
  END IF;

  INSERT INTO sistema_horarios_unefa.materias
    (codigo_materia, nombre_asignatura, id_semestre, horas_teoricas, horas_practicas, horas_laboratorio)
  SELECT p.codigo, p.asignatura, s.id_semestre, p.teoria, p.practica, p.laboratorio
  FROM pensum_sistemas_2010 p
  JOIN sistema_horarios_unefa.semestres s ON s.id_carrera = carrera AND s.numero_semestre = p.semestre
  LEFT JOIN sistema_horarios_unefa.materias m ON m.codigo_materia = p.codigo
  WHERE m.id_materia IS NULL;
  SET materias_creadas = ROW_COUNT();

  COMMIT;
  DO RELEASE_LOCK('unefa:pensum:diurno-2010:sis');
  SELECT nombre AS carrera, semestres_creados, materias_creadas, 59 - materias_creadas AS materias_existentes;
END$$
DELIMITER ;

CALL sistema_horarios_unefa.cargar_pensum_sistemas_2010_p59();
DROP PROCEDURE sistema_horarios_unefa.cargar_pensum_sistemas_2010_p59;
GRANT SELECT ON sistema_horarios_unefa.pensum_sistemas_2010 TO rol_coordinador;

INSERT INTO responsables_espacios (id_espacio, id_carrera)
SELECT e.id_espacio, c.id_carrera FROM tmp_espacios_sistemas_2023 t
JOIN espacios e ON e.codigo_aula = t.codigo
JOIN carreras c ON c.nombre_carrera = 'Ingeniería de Sistemas'
LEFT JOIN responsables_espacios r USING (id_espacio)
WHERE r.id_espacio IS NULL;
DROP TEMPORARY TABLE tmp_espacios_sistemas_2023;

GRANT INSERT ON sistema_horarios_unefa.periodos_academicos TO rol_coordinador;
GRANT INSERT, UPDATE ON sistema_horarios_unefa.semestres TO rol_coordinador;
GRANT INSERT, UPDATE ON sistema_horarios_unefa.materias TO rol_coordinador;
GRANT INSERT, UPDATE ON sistema_horarios_unefa.docentes TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON sistema_horarios_unefa.docentes_materias TO rol_coordinador;
GRANT INSERT, UPDATE ON sistema_horarios_unefa.espacios TO rol_coordinador;
GRANT SELECT, INSERT ON sistema_horarios_unefa.responsables_espacios TO rol_coordinador;
GRANT SELECT, INSERT, UPDATE ON sistema_horarios_unefa.carga_lectiva_periodo TO rol_coordinador;
GRANT EXECUTE ON PROCEDURE sistema_horarios_unefa.sp_validar_bloque_semanal TO rol_coordinador;

-- Solo se registran las excepciones. Los bloques anteriores se muestran como presenciales.
CREATE TABLE IF NOT EXISTS bloques_solo_siceu (
  id_celda INT PRIMARY KEY,
  CONSTRAINT fk_solo_siceu_celda FOREIGN KEY (id_celda)
    REFERENCES celdas_horario (id_celda) ON DELETE CASCADE
);
GRANT SELECT, INSERT, DELETE ON sistema_horarios_unefa.bloques_solo_siceu TO rol_coordinador;
GRANT INSERT, UPDATE ON sistema_horarios_unefa.variaciones_docentes TO rol_coordinador;
GRANT SELECT, INSERT ON sistema_horarios_unefa.variacion_bloques TO rol_coordinador;
GRANT SELECT ON sistema_horarios_unefa.configuracion_sistema TO rol_coordinador;
