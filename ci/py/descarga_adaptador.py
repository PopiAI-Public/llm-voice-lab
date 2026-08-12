#!/usr/bin/env python3
"""Baja el adaptador LoRA de un run de MLflow a ./adapter/lora_model.

Uso: descarga_adaptador.py <run_id>
"""
import sys

import mlflow


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"uso: {sys.argv[0]} <run_id>")
    ruta = mlflow.artifacts.download_artifacts(
        run_id=sys.argv[1], artifact_path="lora_model", dst_path="adapter"
    )
    print(f"adaptador en {ruta}")


if __name__ == "__main__":
    main()
