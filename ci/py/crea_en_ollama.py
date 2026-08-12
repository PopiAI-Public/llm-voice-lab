#!/usr/bin/env python3
"""Crea el modelo en Ollama por API, desde gguf_out/ollama_create.json.

Por API y no con el binario porque el runner no lo tiene: sube el GGUF como
blob y llama a /api/create con el system, la plantilla y los parámetros que
dejó el exportador — lo que se sirve tiene que ser lo que se evaluó.

Uso: crea_en_ollama.py <nombre>   (Ollama en OLLAMA_NATIVO)
"""
import hashlib
import json
import os
import sys
import urllib.request

TIMEOUT_LARGO = 3600


def pide(ollama, ruta, cuerpo, timeout=TIMEOUT_LARGO):
    p = urllib.request.Request(
        f"{ollama}{ruta}", data=json.dumps(cuerpo).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(p, timeout=timeout) as r:
        return r.read().decode()[:300]


def sube_blob(ollama, ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 22), b""):
            h.update(trozo)
    digest = f"sha256:{h.hexdigest()}"
    with open(ruta, "rb") as f:
        p = urllib.request.Request(
            f"{ollama}/api/blobs/{digest}", data=f, method="POST",
            headers={"Content-Length": str(os.path.getsize(ruta))},
        )
        with urllib.request.urlopen(p, timeout=TIMEOUT_LARGO) as r:
            print(f"  blob {os.path.basename(ruta)} subido ({r.status})")
    return digest


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"uso: {sys.argv[0]} <nombre>")
    nombre = sys.argv[1]
    ollama = os.environ.get("OLLAMA_NATIVO", "").rstrip("/")
    if not ollama:
        raise SystemExit("falta OLLAMA_NATIVO en el entorno")

    with open("gguf_out/ollama_create.json", encoding="utf-8") as f:
        receta = json.load(f)

    cuerpo = {
        "model": nombre,
        "system": receta["system"],
        "template": receta["template"],
        "parameters": receta["parameters"],
        "stream": False,
    }

    if "adapter" in receta:
        # Vía ligera: el LoRA se aplica en runtime sobre el base, que tiene que
        # estar en Ollama. El pull es descarga a disco, no memoria.
        print(f"base {receta['from']}: asegurando que está")
        print(" ", pide(ollama, "/api/pull", {"model": receta["from"], "stream": False}))
        digest = sube_blob(ollama, os.path.join("gguf_out", receta["adapter"]))
        cuerpo.update({"from": receta["from"], "adapters": {receta["adapter"]: digest}})
    else:
        # Vía merge: se sube el modelo entero. Puede haber dos .gguf en el
        # directorio, y pedirle a Ollama que cuantice el que ya viene
        # cuantizado devuelve un 500.
        ficheros = sorted(f for f in os.listdir("gguf_out") if f.endswith(".gguf"))
        ya_q = next(
            (f for f in ficheros if not any(k in f.lower() for k in ("f16", "bf16", "adapter"))), None
        )
        gguf = ya_q or next(f for f in ficheros if "f16" in f)
        print(f"subiendo {gguf} ({'ya cuantizado' if ya_q else 'f16, cuantiza Ollama'})")
        digest = sube_blob(ollama, os.path.join("gguf_out", gguf))
        cuerpo["files"] = {gguf: digest}
        if not ya_q:
            cuerpo["quantize"] = "q4_K_M"

    print("create:", pide(ollama, "/api/create", cuerpo))

    # Desalojar: si el modelo estaba cargado, su runner sigue sirviendo la
    # plantilla y el system ANTERIORES aunque el manifiesto ya sea el nuevo.
    pide(ollama, "/api/generate", {"model": nombre, "keep_alive": 0}, timeout=120)
    print(f"modelo '{nombre}' creado en {ollama}")


if __name__ == "__main__":
    main()
