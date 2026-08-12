#!/usr/bin/env bash
# Trata un export ya subido a la capa bruto: lo baja del bucket, filtra, genera
# los briefs contra el modelo local y deja el corpus en la tabla `pares` con su
# snapshot. Es el ÚNICO job que reemplaza la tabla entera — para sumar material
# sin perder la cura está amplia_corpus.sh.
#
# Entrada:  FECHA=AAAA-MM-DD (la del export en s3://<bucket>/raw/linkedin/<fecha>/)
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida FECHA '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' "AAAA-MM-DD"
exige_s3
exige_lakehouse_escritura
exige LLM_HOST "El 02 necesita un modelo servido para escribir los briefs inversos."

venv_lakehouse

paso "tratando el export del $FECHA hasta la tabla"
LAKEHOUSE_PYTHON="$PY_LAKEHOUSE" \
  "$PY_LAKEHOUSE" "$PIPELINE/00_prepara_export.py" --fecha "$FECHA" --ingesta
