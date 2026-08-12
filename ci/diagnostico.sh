#!/usr/bin/env bash
# Diagnóstico puntual del adaptador de un run por la vía vainilla
# (transformers + PEFT, sin unsloth): normas del LoRA y una generación de
# control. Herramienta de depuración para cuando la eval sale rara y no sabes
# si el problema es el adaptador o el camino de inferencia.
#
# Entrada:  RUN=<run id de MLflow>   BRIEF=<texto>  (opcional)
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida_run RUN
exige_gpu
exige_mlflow

venv_entreno
desaloja_vram

paso "diagnosticando el adaptador del run $RUN"
"$PY_ENTRENO" "$PIPELINE/diag_adaptador.py" "$RUN" ${BRIEF:+"$BRIEF"}
