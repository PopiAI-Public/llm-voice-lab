#!/usr/bin/env bash
# Vuelca una tabla del lakehouse al bucket como JSONL, para leer el corpus
# fuera de la máquina (preparar la cura en el portátil, por ejemplo). El dato
# viaja servidor -> bucket por la red local: nada del corpus pasa por los logs
# ni por los artifacts de la forja.
#
# Entrada:  TABLA=pares|posts   SNAPSHOT=<id>  (vacío = el actual)
set -euo pipefail
source "$(dirname "$0")/comun.sh"

TABLA="${TABLA:-pares}"
SNAPSHOT="${SNAPSHOT:-}"
valida TABLA '^(pares|posts)$' "pares o posts"
[ -z "$SNAPSHOT" ] || valida SNAPSHOT '^[0-9]+$' "un entero"
exige_s3
exige_lakehouse_lectura   # aquí solo se lee: el warehouse puede estar :ro

venv_lakehouse
PY_S3="$PY_LAKEHOUSE"

if [ -n "$SNAPSHOT" ]; then
  "$PY_LAKEHOUSE" lakehouse/consulta.py --tabla "$TABLA" --snapshot "$SNAPSHOT" \
    --sql "select * from $TABLA" --jsonl > salida.jsonl
  CLAVE="trabajo/${TABLA}_${SNAPSHOT}.jsonl"
else
  "$PY_LAKEHOUSE" lakehouse/consulta.py --tabla "$TABLA" \
    --sql "select * from $TABLA" --jsonl > salida.jsonl
  CLAVE="trabajo/${TABLA}_actual.jsonl"
fi

paso "subiendo $(wc -l < salida.jsonl) filas a $CLAVE"
s3_put "$CLAVE" salida.jsonl
