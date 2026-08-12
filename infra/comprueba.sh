#!/usr/bin/env bash
# Comprueba que la infraestructura está de verdad usable, no solo levantada.
#
# Existe porque un contenedor "healthy" no significa gran cosa: Postgres arranca
# igual aunque su script de inicialización falle, y entonces las bases que el
# laboratorio necesita no están — y eso se descubre a mitad de un entrenamiento.
#
#   make infra-check
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

[ -f .env ] || { echo "falta .env — cópialo de .env.example"; exit 1; }
set -a && . ./.env && set +a

fallos=0
ok()   { echo "  ok      $*"; }
falla() { echo "  FALLO   $*"; fallos=$((fallos + 1)); }

echo "== Postgres =="
compose="docker compose -f infra/docker-compose.yml --env-file .env"
for base in mlflow iceberg; do
  if $compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" postgres \
       psql -h 127.0.0.1 -U "$POSTGRES_USER" -d "$base" -tAc "select 1" >/dev/null 2>&1; then
    ok "base '$base' accesible con $POSTGRES_USER y contraseña"
  else
    falla "no puedo conectar a la base '$base' como $POSTGRES_USER."
    echo "          Si el volumen se creó antes de arreglar el init, las bases no existen:"
    echo "          revisa 'docker compose logs postgres' y, si es el caso, recrea el volumen."
  fi
done

echo "== MLflow =="
if curl -sf "${MLFLOW_TRACKING_URI%/}/health" >/dev/null 2>&1; then
  ok "responde en $MLFLOW_TRACKING_URI"
else
  falla "no responde en $MLFLOW_TRACKING_URI (si acaba de arrancar, dale unos segundos)"
fi

echo "== Almacén S3 =="
if python3 - 2>/dev/null <<'PY'
import sys
sys.path.insert(0, "pipelines/escribe-como-yo")
from almacen_s3 import config, peticion

cfg = config()
if not cfg:
    sys.exit(1)
try:
    st, _, _ = peticion(cfg, "HEAD", "")
except OSError:      # el almacén no está escuchando: es un fallo, no una traza
    sys.exit(1)
sys.exit(0 if st in (200, 204) else 1)
PY
then
  ok "bucket accesible en $S3_ENDPOINT"
else
  falla "el bucket no responde. ¿Lo creaste con 'make bucket'?"
fi

echo "== Modelos locales (perfil gpu) =="
if ! $compose ps --services --filter status=running 2>/dev/null | grep -qx ollama; then
  echo "  aviso   Ollama no está levantado; me salto la GPU (make infra-up-gpu)"
else
  # Que el contenedor arranque ya implica que Docker le dio el dispositivo: sin
  # GPU, la reserva del compose hace fallar el arranque. Esto comprueba lo
  # siguiente — que dentro se ve la tarjeta y que Ollama la usa de verdad.
  if $compose exec -T ollama nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null; then
    ok "el contenedor de Ollama ve la GPU"
  else
    falla "el contenedor de Ollama no ve la GPU: revisa el NVIDIA Container Toolkit"
  fi

  if curl -sf "${OLLAMA_NATIVO%/}/api/tags" >/dev/null 2>&1; then
    ok "Ollama responde en $OLLAMA_NATIVO"
    # size_vram > 0 en un modelo cargado = está en la tarjeta, no en la CPU.
    # Con nada cargado no hay nada que mirar, y no vamos a cargar un modelo de
    # gigas solo por comprobar.
    vram=$(curl -s "${OLLAMA_NATIVO%/}/api/ps" \
      | python3 -c "import sys,json; m=json.load(sys.stdin).get('models',[]); print(sum(x.get('size_vram',0) for x in m))" 2>/dev/null || echo 0)
    if [ "${vram:-0}" -gt 0 ]; then
      ok "hay modelo servido desde VRAM ($((vram / 1024 / 1024)) MB)"
    else
      echo "  aviso   ningún modelo cargado ahora mismo. Para confirmar que sirve por GPU:"
      echo "          curl $OLLAMA_NATIVO/api/generate -d '{\"model\":\"<modelo>\",\"prompt\":\"hola\"}'"
      echo "          y después mira que size_vram > 0 en $OLLAMA_NATIVO/api/ps"
    fi
  else
    falla "Ollama no responde en ${OLLAMA_NATIVO:-<sin definir>}"
  fi

  if curl -sf "${LLM_HOST%/}/v1/models" >/dev/null 2>&1; then
    ok "LiteLLM responde en $LLM_HOST (es un proxy: no usa GPU)"
  else
    falla "LiteLLM no responde en ${LLM_HOST:-<sin definir>}"
  fi
fi

echo "== Catálogo del lakehouse =="
if [ -z "${LAKEHOUSE_DIR:-}" ]; then
  falla "LAKEHOUSE_DIR sin definir: tiene que ser una ruta absoluta y estable"
elif [ ! -d "$LAKEHOUSE_DIR" ]; then
  echo "  aviso   $LAKEHOUSE_DIR todavía no existe; se creará en la primera ingesta"
else
  ok "warehouse en $LAKEHOUSE_DIR"
fi

if [ "$fallos" -gt 0 ]; then
  echo -e "\n$fallos comprobaciones han fallado."
  exit 1
fi
echo -e "\nTodo en orden."
