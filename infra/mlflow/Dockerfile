# La imagen oficial de MLflow no trae el driver de PostgreSQL. Instalarlo en el
# `command` funciona, pero lo reinstala en cada arranque y ata el servicio a que
# PyPI esté disponible justo entonces: mejor hornearlo una vez.
ARG MLFLOW_VERSION=v3.14.0
FROM ghcr.io/mlflow/mlflow:${MLFLOW_VERSION}

RUN pip install --no-cache-dir psycopg2-binary==2.9.10
