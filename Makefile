# Atajos del laboratorio. Nada aquí hace magia: cada objetivo es la orden que
# escribirías a mano, escrita una sola vez.
COMPOSE = docker compose -f infra/docker-compose.yml --env-file .env
PIPELINE = pipelines/escribe-como-yo

.DEFAULT_GOAL := ayuda
.PHONY: ayuda infra-init infra-up infra-up-gpu infra-down infra-logs infra-check bucket \
        venv-lakehouse venv-entreno fixture dataset-fixture calidad test lint limpia

ayuda:  ## esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# --- infraestructura --------------------------------------------------------

infra-init:  ## crea los directorios de los volúmenes con los permisos correctos
	@test -f .env || { echo "falta .env — cópialo de .env.example"; exit 1; }
	mkdir -p volumes/mlflow volumes/rustfs
	# el contenedor de RustFS corre como UID 10001 y necesita ser dueño de su directorio
	sudo chown -R 10001:10001 volumes/rustfs

infra-up:  ## levanta Postgres, MLflow y RustFS
	$(COMPOSE) up -d

infra-up-gpu:  ## además, Ollama y LiteLLM (requiere GPU NVIDIA)
	$(COMPOSE) --profile gpu up -d

infra-down:  ## para los servicios (los datos siguen en volumes/)
	$(COMPOSE) --profile gpu down

infra-logs:  ## sigue los logs
	$(COMPOSE) logs -f

infra-check:  ## comprueba que los servicios están usables, no solo levantados
	./infra/comprueba.sh

bucket:  ## crea el bucket y le activa el versionado
	set -a && . ./.env && set +a && python3 infra/prepara_bucket.py

# --- entornos de python -----------------------------------------------------

venv-lakehouse:  ## entorno del lakehouse (pyiceberg, duckdb)
	uv venv .venv-lakehouse --python-preference only-managed --python 3.12
	uv pip install --python .venv-lakehouse/bin/python -r lakehouse/requirements-lakehouse.lock

venv-entreno:  ## entorno de entrenamiento (unsloth, trl, torch) — pesa GBs y quiere GPU
	uv venv .venv --python-preference only-managed --python 3.12
	uv pip install --python .venv/bin/python -r $(PIPELINE)/requirements-entreno.lock

# --- ensayo con el fixture --------------------------------------------------

fixture:  ## regenera el export sintético de prueba
	python3 data/fixtures/genera_shares.py

dataset-fixture:  ## filtra el fixture hasta posts.jsonl (sin modelo, sin GPU)
	mkdir -p data/interim
	python3 $(PIPELINE)/01_filtra_posts.py data/fixtures/Shares.csv data/interim/posts.jsonl

# --- calidad ----------------------------------------------------------------

calidad:  ## lo mismo que corre el CI en cada push
	./ci/calidad.sh

test:  ## solo los tests
	python3 -m pytest -q tests

lint:  ## solo el lint
	ruff check .

limpia:  ## borra entornos y ficheros de trabajo (no toca data/ ni volumes/)
	rm -rf .venv .venv-lakehouse .venv-calidad .venv-publica .pytest_cache adapter gguf_out
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
