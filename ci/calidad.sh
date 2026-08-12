#!/usr/bin/env bash
# CI de calidad: lo único que corre en cada push, sin GPU y sin tocar datos.
# Lint, tests de las funciones puras del pipeline, sintaxis de los YAML de las
# dos forjas y una pasada anti-secretos.
set -euo pipefail
source "$(dirname "$0")/comun.sh"

asegura_uv
uv venv .venv-calidad --python-preference only-managed --python 3.12
uv pip install --python .venv-calidad/bin/python ruff pytest pyyaml
PY=.venv-calidad/bin/python

paso "ruff"
.venv-calidad/bin/ruff check .

paso "pytest"
"$PY" -m pytest -q tests

paso "sintaxis de los ficheros de CI"
"$PY" ci/py/valida_yaml.py .github/workflows/*.yml .gitlab-ci.yml
command -v shellcheck >/dev/null && shellcheck -e SC1090,SC1091 ci/*.sh || echo "shellcheck no instalado: me lo salto"

paso "rastro de secretos y de datos personales"
"$PY" ci/py/busca_secretos.py
