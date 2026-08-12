#!/usr/bin/env python3
"""Lanza una tanda de entrenamientos en secuencia: una GPU, una cola.

Cada línea del fichero de experimentos son los argumentos extra de un run de
04_entrena.py (líneas vacías y comentarios con # se ignoran). Ejemplo:

    --nota "baseline defaults"
    --solo-post --nota "A/B enmascaramiento"
    --base unsloth/Llama-3.1-8B-bnb-4bit --nota "probar llama"

Antes de cada run desaloja los modelos residentes del Ollama nativo (la 3060
no da para servir inferencia y entrenar a la vez). Un fallo no para la cola:
se apunta y se sigue. Ejecutar con el python del venv de entrenamiento y las
variables MLFLOW_* en el entorno (incluida MLFLOW_ARTIFACTS_DIR para que los
adaptadores se escriban directos al artifact store, sin pasar por Cloudflare).
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))


def desaloja_ollama(host: str):
    try:
        with urllib.request.urlopen(f"{host}/api/ps", timeout=5) as resp:
            modelos = [m["name"] for m in json.load(resp).get("models", [])]
        for nombre in modelos:
            cuerpo = json.dumps({"model": nombre, "keep_alive": 0}).encode("utf-8")
            urllib.request.urlopen(
                urllib.request.Request(f"{host}/api/generate", data=cuerpo), timeout=30
            )
        if modelos:
            print(f"VRAM desalojada: {', '.join(modelos)}")
    except OSError as e:
        print(f"aviso: no pude hablar con Ollama en {host} ({e}); sigo")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("experimentos_txt", help="un run por línea: argumentos extra de 04_entrena.py")
    ap.add_argument("dataset_dir", help="directorio con train.jsonl y val.jsonl (común a la tanda)")
    ap.add_argument("--prefijo", default="outputs/lote", help="prefijo de los directorios de salida")
    ap.add_argument("--ollama", default=os.environ.get("OLLAMA_NATIVO", "http://localhost:11435"))
    args = ap.parse_args()

    with open(args.experimentos_txt, encoding="utf-8") as f:
        lineas = [x.strip() for x in f if x.strip() and not x.strip().startswith("#")]

    resultados = []
    for i, linea in enumerate(lineas, 1):
        print(f"\n=== run {i}/{len(lineas)}: {linea} ===", flush=True)
        desaloja_ollama(args.ollama)
        salida_dir = f"{args.prefijo}-{i:02d}"
        cmd = [sys.executable, os.path.join(AQUI, "04_entrena.py"),
               args.dataset_dir, salida_dir] + shlex.split(linea)
        rc = subprocess.run(cmd).returncode
        resultados.append((linea, salida_dir, rc))
        print(f"=== run {i}: {'OK' if rc == 0 else f'FALLO (rc={rc})'} ===", flush=True)

    print("\nResumen de la tanda:")
    for linea, salida_dir, rc in resultados:
        print(f"  [{'OK' if rc == 0 else 'FALLO'}] {salida_dir} · {linea}")
    if any(rc != 0 for _, _, rc in resultados):
        sys.exit(1)


if __name__ == "__main__":
    main()
