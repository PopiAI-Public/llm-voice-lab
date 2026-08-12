#!/usr/bin/env bash
# Publica el adaptador de un run VALIDADO en un repo de Hugging Face (privado
# si no existe), con la trazabilidad en su README y el tag hf_repo de vuelta en
# el run. Si el run tiene GGUF registrado, lo sube también.
#
# Hugging Face es el hub de distribución: quien consuma el modelo baja de ahí.
#
# Entrada:  RUN=<run id>   REPO=usuario/nombre
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida_run RUN
valida REPO '^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$' "usuario/nombre"
exige_mlflow
exige HF_TOKEN "Es el único secreto que sale de la red local, y es justo para hablar con Hugging Face."

paso "entorno de publicación"
asegura_uv
# sin lockfile a propósito: este paso no afecta a la reproducibilidad de ningún run
uv venv .venv-publica --python-preference only-managed --python 3.12
uv pip install --python .venv-publica/bin/python mlflow huggingface_hub

paso "publicando el run $RUN en $REPO"
.venv-publica/bin/python ci/py/publica_hf.py "$RUN" "$REPO"
