-- Las dos bases que usa el laboratorio. Solo se ejecuta la primera vez que
-- arranca el contenedor, cuando el volumen está vacío.
--
--   mlflow    backend store del tracking server (runs, params, métricas)
--   iceberg   catálogo del lakehouse: los punteros a los metadatos de las
--             tablas. Los datos NO están aquí, están en LAKEHOUSE_DIR.
--
-- Ambas quedan a nombre de POSTGRES_USER, que es quien ejecuta esto, así que
-- ese mismo usuario y contraseña sirven para las dos.
--
-- SQL y no un .sh a propósito: la imagen alpine no trae bash, y un script con
-- el shebang equivocado falla en silencio — el contenedor arranca igual y las
-- bases no existen. Un .sql lo ejecuta el propio entrypoint con
-- ON_ERROR_STOP=1, así que si falla, falla el arranque y te enteras.

CREATE DATABASE mlflow;
CREATE DATABASE iceberg;
