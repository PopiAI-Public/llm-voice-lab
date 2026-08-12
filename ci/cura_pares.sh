#!/usr/bin/env bash
# Cura de la tabla `pares`: una operación por ejecución, y cada operación deja
# su snapshot. Es la revisión manual del dataset, versionada y sin entrar por
# ssh a la máquina.
#
# Entrada (exactamente una):
#   QUITAR=<id>,<id>              ids fuera de la tabla
#   REESCRIBE=<id> + BRIEF=texto  reescribe el brief de un par
#   LOTE=<clave s3>               JSONL {id, brief} subido antes al bucket
set -euo pipefail
source "$(dirname "$0")/comun.sh"

QUITAR="${QUITAR:-}"; REESCRIBE="${REESCRIBE:-}"; BRIEF="${BRIEF:-}"; LOTE="${LOTE:-}"

puestas=0
for v in "$QUITAR" "$REESCRIBE" "$LOTE"; do [ -n "$v" ] && puestas=$((puestas + 1)); done
[ "$puestas" = 1 ] || muere "una operación por ejecución: QUITAR, REESCRIBE o LOTE"

if [ -n "$QUITAR" ]; then
  valida QUITAR '^[0-9a-f]{16}(,[0-9a-f]{16})*$' "ids hex de 16 separados por comas"
elif [ -n "$REESCRIBE" ]; then
  valida REESCRIBE '^[0-9a-f]{16}$' "un id hex de 16"
  [ -n "$BRIEF" ] || muere "REESCRIBE necesita BRIEF"
else
  valida_clave_s3 LOTE
  exige_s3
fi
exige_lakehouse_escritura

venv_lakehouse
PY_S3="$PY_LAKEHOUSE"

if [ -n "$QUITAR" ]; then
  paso "quitando $QUITAR"
  "$PY_LAKEHOUSE" lakehouse/cura_pares.py --quitar "$QUITAR"
elif [ -n "$REESCRIBE" ]; then
  paso "reescribiendo el brief de $REESCRIBE"
  "$PY_LAKEHOUSE" lakehouse/cura_pares.py --reescribe "$REESCRIBE" --brief "$BRIEF"
else
  paso "bajando el lote $LOTE"
  s3_get "$LOTE" lote.jsonl
  "$PY_LAKEHOUSE" lakehouse/cura_pares.py --reescribe-lote lote.jsonl
fi
