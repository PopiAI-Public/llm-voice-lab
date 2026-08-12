#!/usr/bin/env bash
# Piezas comunes a todos los jobs de CI. No se ejecuta suelto: se hace `source`.
#
# Todo el trabajo pesado del CI vive en ci/*.sh y no en los YAML, por una razón
# concreta: hay dos forjas (GitHub Actions y GitLab CI) y una sola verdad. Los
# YAML solo traducen sus inputs a variables de entorno y llaman aquí.
#
# Variables que espera del entorno del runner (ver docs/ci.md):
#   MLFLOW_TRACKING_URI    URI del MLflow del stack
#   MLFLOW_ARTIFACTS_DIR   ruta del artifact store montada en el runner (escritura)
#   LAKEHOUSE_DIR          warehouse Iceberg, misma ruta que en el host
#   LAKEHOUSE_CATALOGO     URI del catálogo (Postgres)
#   OLLAMA_NATIVO          Ollama que sirve modelos y hay que desalojar
#   LLM_HOST               endpoint OpenAI-compatible para los briefs
#   S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET
#   HF_TOKEN               solo para publica-hf
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

PIPELINE="pipelines/escribe-como-yo"
PY_LAKEHOUSE=".venv-lakehouse/bin/python"
PY_ENTRENO=".venv/bin/python"

paso() { echo -e "\n== $* " ; }

muere() { echo "ERROR: $*" >&2; exit 1; }

# exige VAR [mensaje] — falla pronto y con nombre, que es lo que ahorra tiempo
# cuando el job muere veinte minutos después instalando torch.
exige() {
  local nombre="$1" ayuda="${2:-}"
  [ -n "${!nombre:-}" ] || muere "falta $nombre en el entorno del runner. $ayuda"
}

exige_s3() {
  exige S3_ENDPOINT "Configúralo en el entorno del runner, nunca como secret de la forja."
  exige S3_ACCESS_KEY
  exige S3_SECRET_KEY
}

exige_lakehouse_lectura() {
  exige LAKEHOUSE_DIR
  [ -d "$LAKEHOUSE_DIR" ] || muere "falta el mount del warehouse en $LAKEHOUSE_DIR (misma ruta que en el host)"
  exige LAKEHOUSE_CATALOGO
}

exige_lakehouse_escritura() {
  exige_lakehouse_lectura
  [ -w "$LAKEHOUSE_DIR" ] || muere "el warehouse está montado en solo lectura y esta operación crea un snapshot"
}

exige_gpu() {
  nvidia-smi --query-gpu=name,memory.total --format=csv,noheader \
    || muere "el runner no ve la GPU (falta el NVIDIA container toolkit)"
}

exige_mlflow() {
  exige MLFLOW_TRACKING_URI
  curl -sf "${MLFLOW_TRACKING_URI%/}/health" >/dev/null || muere "MLflow no responde en $MLFLOW_TRACKING_URI"
}

# valida NOMBRE_VAR regex descripción
valida() {
  local nombre="$1" patron="$2" que="$3"
  echo "${!nombre:-}" | grep -Eq "$patron" || muere "$nombre inválido: '${!nombre:-}' (esperaba $que)"
}

valida_run() { valida "$1" '^[0-9a-f]{32}$' "un run ID de MLflow, 32 hex"; }
valida_clave_s3() { valida "$1" '^[A-Za-z0-9._/-]+$' "una clave de objeto sin espacios ni rarezas"; }

asegura_uv() {
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
}

# Entorno del lakehouse: pyiceberg + duckdb. Ligero, se recrea en cada job.
venv_lakehouse() {
  paso "entorno lakehouse desde el lockfile"
  asegura_uv
  uv venv .venv-lakehouse --python-preference only-managed --python 3.12
  uv pip install --python "$PY_LAKEHOUSE" -r lakehouse/requirements-lakehouse.lock
}

# Entorno de entrenamiento: unsloth, trl, torch. Pesa GBs; solo donde hace falta.
venv_entreno() {
  paso "entorno de entrenamiento desde el lockfile"
  asegura_uv
  export UV_LINK_MODE=copy
  uv venv .venv --python-preference only-managed --python 3.12
  uv pip install --python "$PY_ENTRENO" -r "$PIPELINE/requirements-entreno.lock"
}

# Vaciar la VRAM ENTERA, no solo el modelo del generador de briefs: si el
# chatbot tiene cargado el suyo, el entrenamiento muere con CUDA out of memory
# a mitad de la evaluación. Una GPU no da para servir y entrenar a la vez.
desaloja_vram() {
  local ollama="${OLLAMA_NATIVO:-}"
  [ -n "$ollama" ] || { echo "OLLAMA_NATIVO sin definir: no hay nada que desalojar"; return 0; }
  paso "liberando la VRAM de $ollama"
  for m in $(curl -s "$ollama/api/ps" \
      | python3 -c "import sys,json;print(' '.join(x['name'] for x in json.load(sys.stdin).get('models',[])))" 2>/dev/null); do
    echo "  desalojando $m"
    curl -s "$ollama/api/generate" -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null || true
  done
}

# s3_get clave fichero / s3_put clave fichero — con el cliente SigV4 de stdlib
# del propio pipeline (el curl del runner no siempre trae --aws-sigv4).
s3_get() { "${PY_S3:-python3}" "$PIPELINE/almacen_s3.py" get "$1" "$2"; }
s3_put() { "${PY_S3:-python3}" "$PIPELINE/almacen_s3.py" put "$1" "$2"; }
