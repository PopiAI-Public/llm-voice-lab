#!/usr/bin/env python3
"""Registra el contenido de ./gguf_out como artefacto `gguf/` de un run.

Escribe directo al volumen del artifact store (MLFLOW_ARTIFACTS_DIR) en vez de
subirlo por HTTP: son GBs, y cualquier proxy por delante de MLflow los corta.

Uso: registra_gguf.py <run_id>
"""
import os
import shutil
import sys

import mlflow


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"uso: {sys.argv[0]} <run_id>")
    run_id = sys.argv[1]
    artifacts = os.environ.get("MLFLOW_ARTIFACTS_DIR")
    if not artifacts:
        raise SystemExit("falta MLFLOW_ARTIFACTS_DIR (ruta del artifact store en el runner)")

    run = mlflow.get_run(run_id)
    destino = os.path.join(artifacts, run.info.experiment_id, run_id, "artifacts", "gguf")
    os.makedirs(destino, exist_ok=True)

    copiados = 0
    for f in os.listdir("gguf_out"):
        if f.endswith(".gguf") or f in ("Modelfile", "ollama_create.json"):
            shutil.copy2(os.path.join("gguf_out", f), destino)
            copiados += 1
    if not copiados:
        raise SystemExit("no hay nada que registrar en gguf_out/")

    mlflow.MlflowClient().set_tag(run_id, "gguf", "sí")
    print(f"{copiados} ficheros registrados como artefacto gguf/ del run {run_id}")


if __name__ == "__main__":
    main()
