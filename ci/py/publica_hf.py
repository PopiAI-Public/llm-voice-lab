#!/usr/bin/env python3
"""Sube el adaptador (y el GGUF, si lo hay) de un run a un repo de Hugging Face.

El README del repo lleva la trazabilidad —run y versión del dataset—, y el run
se marca con el tag hf_repo: sin eso, un adaptador publicado es un fichero
suelto que nadie sabe de dónde salió.

Uso: publica_hf.py <run_id> <usuario/repo>
"""
import sys

import mlflow
from huggingface_hub import HfApi

PLANTILLA_README = """# {nombre}

Adaptador LoRA (QLoRA) sobre `{base}` entrenado para escribir con una voz
propia a partir de un brief.

Trazabilidad:
- Run de MLflow: `{run_id}`
- Versión del dataset: `{version}`
- GGUF incluido: {gguf}

Entrenado y evaluado con el pipeline `escribe-como-yo` de llm-voice-lab.
"""


def main():
    if len(sys.argv) != 3:
        raise SystemExit(f"uso: {sys.argv[0]} <run_id> <usuario/repo>")
    run_id, repo = sys.argv[1], sys.argv[2]

    run = mlflow.get_run(run_id)
    version = run.data.params.get("dataset_version", "desconocida")
    base = run.data.params.get("modelo_base", "desconocido")

    adaptador = mlflow.artifacts.download_artifacts(
        run_id=run_id, artifact_path="lora_model", dst_path="artefactos"
    )

    api = HfApi()
    api.create_repo(repo, private=True, exist_ok=True)
    api.upload_folder(folder_path=adaptador, repo_id=repo, path_in_repo="lora_model")

    try:
        gguf = mlflow.artifacts.download_artifacts(
            run_id=run_id, artifact_path="gguf", dst_path="artefactos"
        )
        api.upload_folder(folder_path=gguf, repo_id=repo, path_in_repo="gguf")
        con_gguf = True
    except Exception:  # el run no tiene GGUF: se publica solo el adaptador
        con_gguf = False

    readme = PLANTILLA_README.format(
        nombre=repo.split("/")[-1],
        base=base,
        run_id=run_id,
        version=version,
        gguf="sí (gguf/)" if con_gguf else "no (se regenera desde el adaptador)",
    )
    api.upload_file(
        path_or_fileobj=readme.encode("utf-8"), path_in_repo="README.md", repo_id=repo
    )

    mlflow.MlflowClient().set_tag(run_id, "hf_repo", repo)
    print(f"publicado en https://huggingface.co/{repo} (privado), tag hf_repo puesto en el run")


if __name__ == "__main__":
    main()
