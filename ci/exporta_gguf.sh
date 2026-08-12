#!/usr/bin/env bash
# Último tramo de la promoción: GGUF + Modelfile del run promocionado, con el
# system y el sampling del propio run, registrados como artefacto `gguf/`.
# Regla de artefactos: solo el run promocionado lleva GGUF — pesan GBs y se
# regeneran desde el adaptador.
#
# Entrada:
#   RUN=<run id>
#   NOMBRE=<modelo en Ollama>
#   VIA=adaptador|fusion-gguf|merge
#     adaptador    solo el adaptador a GGUF (<1 GB de proceso). Ollama aplica el
#                  LoRA en runtime sobre el base, que tiene que estar en Ollama.
#     fusion-gguf  fusiona sobre el GGUF del base con mmap: misma calidad que el
#                  merge y el pico de memoria se queda en un par de GB.
#     merge        merge fp16 con PyTorch: ~18 GB de RAM. Si el stack está
#                  arriba, el kernel mata el proceso (exit 137).
#   CUANT=q4_K_M|q8_0
#   CREA_EN_OLLAMA=si|no
set -euo pipefail
source "$(dirname "$0")/comun.sh"

valida_run RUN
NOMBRE="${NOMBRE:-${MODELO_OLLAMA:-mi-voz}}"
valida NOMBRE '^[a-z0-9][a-z0-9._-]*$' "un nombre válido de modelo de Ollama"
VIA="${VIA:-adaptador}"
valida VIA '^(adaptador|fusion-gguf|merge)$' "adaptador, fusion-gguf o merge"
CUANT="${CUANT:-q4_K_M}"
valida CUANT '^(q4_K_M|q8_0)$' "q4_K_M o q8_0"
exige_gpu
exige_mlflow
exige MLFLOW_ARTIFACTS_DIR "Es la ruta del artifact store montada en el runner: el GGUF se escribe a disco, no por HTTP."
[ -w "$MLFLOW_ARTIFACTS_DIR" ] || muere "el artifact store no está montado en escritura"

venv_entreno

paso "herramientas del conversor"
# el conversor python de llama.cpp y, para el merge, el compilador de
# llama-quantize (cmake<4: llama.cpp no traga cmake 4)
uv pip install --python "$PY_ENTRENO" gguf protobuf sentencepiece mistral_common 'cmake<4'
export PATH="$PWD/.venv/bin:$PATH"   # el cmake del venv, por delante del del sistema
# el acelerador de descargas de HF tira de memoria y el runner muere bajando
# los pesos del base; sin él va más lento y vive
export HF_HUB_ENABLE_HF_TRANSFER=0
export UV_LINK_MODE=copy

echo "== memoria =="; free -h || true
echo "== disco ==";   df -h . || true

paso "bajando el adaptador del run $RUN"
"$PY_ENTRENO" ci/py/descarga_adaptador.py "$RUN"

desaloja_vram

paso "exportando por la vía '$VIA'"
case "$VIA" in
  fusion-gguf)
    "$PY_ENTRENO" "$PIPELINE/06b_exporta_adaptador.py" adapter/lora_model gguf_out \
      --run-id "$RUN" --nombre "$NOMBRE" --fusionar --cuantizacion "$CUANT"
    ;;
  adaptador)
    "$PY_ENTRENO" "$PIPELINE/06b_exporta_adaptador.py" adapter/lora_model gguf_out \
      --run-id "$RUN" --nombre "$NOMBRE"
    ;;
  merge)
    "$PY_ENTRENO" "$PIPELINE/06_exporta.py" adapter/lora_model gguf_out \
      --run-id "$RUN" --nombre "$NOMBRE"
    # cuantizar para distribuir: compilamos SOLO llama-quantize, con nuestras
    # órdenes (el builder que trae unsloth compila el mundo y falla)
    git clone --depth 1 --branch "${LLAMA_CPP_RELEASE:-b10228}" \
      https://github.com/ggml-org/llama.cpp llama-quant-src
    cmake -S llama-quant-src -B llama-quant-src/build \
      -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=OFF -DLLAMA_CURL=OFF
    cmake --build llama-quant-src/build --target llama-quantize -j2
    F16=$(ls gguf_out/*-f16.gguf)
    llama-quant-src/build/bin/llama-quantize "$F16" "${F16%-f16.gguf}-${CUANT}.gguf" "$CUANT"
    rm -rf llama-quant-src
    ;;
esac

rm -rf gguf_out/llama.cpp gguf_out/base
ls -lh gguf_out/*.gguf

paso "registrando el GGUF como artefacto del run"
"$PY_ENTRENO" ci/py/registra_gguf.py "$RUN"

if [ "${CREA_EN_OLLAMA:-no}" = "si" ]; then
  exige OLLAMA_NATIVO "Hace falta para crear el modelo por API."
  paso "creando '$NOMBRE' en el Ollama de $OLLAMA_NATIVO"
  "$PY_ENTRENO" ci/py/crea_en_ollama.py "$NOMBRE"
fi
