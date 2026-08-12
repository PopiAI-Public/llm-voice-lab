#!/usr/bin/env bash
# Eval a ciegas de un run: baja su adaptador del artifact store, genera cada
# brief con el modelo base y con base+adaptador, y deja el eval.jsonl como
# artefacto del run y en el bucket, para leerlo desde el portátil.
#
# El veredicto no lo da este job: lo das tú leyendo las dos columnas.
#
# Entrada:
#   RUN=<run id de MLflow>
#   BRIEFS=<fichero del repo>   vacío = briefs_eval.txt (los escritos a mano)
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida_run RUN
BRIEFS="${BRIEFS:-$PIPELINE/briefs_eval.txt}"
[ -f "$BRIEFS" ] || muere "no existe el fichero de briefs: $BRIEFS"
exige_gpu
exige_mlflow
exige_s3

venv_entreno
PY_S3="$PY_ENTRENO"

paso "bajando el adaptador del run $RUN"
"$PY_ENTRENO" ci/py/descarga_adaptador.py "$RUN"

desaloja_vram

paso "evaluando con $BRIEFS"
"$PY_ENTRENO" "$PIPELINE/05_evalua.py" "$BRIEFS" adapter/lora_model eval.jsonl --run-id "$RUN"

paso "publicando el resultado en el bucket"
s3_put "trabajo/eval_${RUN}.jsonl" eval.jsonl
