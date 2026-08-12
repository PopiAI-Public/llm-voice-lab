#!/usr/bin/env bash
# Suma pares a la tabla SIN perder la cura: baja un JSONL del bucket e ingesta
# con --anadir. Los ids que ya estén se ignoran, así que relanzarlo es inocuo.
#
# Entrada:
#   JSONL=<clave s3>   fichero {fecha, post, brief} por línea
#   ORIGEN=<etiqueta>  procedencia que se registra en la tabla
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida_clave_s3 JSONL
exige ORIGEN "Es la etiqueta de procedencia: mezclar géneros sin distinguirlos impide el A/B con --origenes."
exige_s3
exige_lakehouse_escritura

venv_lakehouse
PY_S3="$PY_LAKEHOUSE"

paso "bajando $JSONL"
s3_get "$JSONL" ampliacion.jsonl

paso "validando antes de tocar la tabla"
"$PY_LAKEHOUSE" ci/py/valida_pares.py ampliacion.jsonl

paso "ingiriendo como origen '$ORIGEN'"
"$PY_LAKEHOUSE" lakehouse/ingesta_pares.py ampliacion.jsonl --origen "$ORIGEN" --anadir
