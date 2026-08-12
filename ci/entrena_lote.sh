#!/usr/bin/env bash
# Lanza una tanda de entrenamientos. El input es la VERSIÓN del dataset (un
# snapshot de la tabla `pares`); el job materializa train/val él mismo desde el
# lakehouse y entrena — sin rutas intermedias ni ficheros que viajen.
#
# Entrada:
#   EXPERIMENTOS=<fichero del repo>  un run por línea (por defecto, baseline)
#   SNAPSHOT=<id>                    vacío = el snapshot actual
set -euo pipefail
source "$(dirname "$0")/comun.sh"

EXPERIMENTOS="${EXPERIMENTOS:-$PIPELINE/experimentos/baseline.txt}"
SNAPSHOT="${SNAPSHOT:-}"
[ -f "$EXPERIMENTOS" ] || muere "no existe el fichero de experimentos: $EXPERIMENTOS"
[ -z "$SNAPSHOT" ] || valida SNAPSHOT '^[0-9]+$' "un entero"
exige_gpu
exige_lakehouse_lectura
exige_mlflow

venv_lakehouse
venv_entreno

paso "materializando el dataset desde el snapshot ${SNAPSHOT:-actual}"
if [ -n "$SNAPSHOT" ]; then
  "$PY_LAKEHOUSE" "$PIPELINE/03_monta_dataset.py" data/dataset --snapshot "$SNAPSHOT"
else
  "$PY_LAKEHOUSE" "$PIPELINE/03_monta_dataset.py" data/dataset
fi

desaloja_vram

paso "entrenando la tanda de $EXPERIMENTOS"
"$PY_ENTRENO" "$PIPELINE/07_lote.py" "$EXPERIMENTOS" data/dataset --prefijo outputs/ci
