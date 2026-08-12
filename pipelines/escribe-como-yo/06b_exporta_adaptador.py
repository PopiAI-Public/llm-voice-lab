#!/usr/bin/env python3
"""Exporta el adaptador a GGUF sin fusionarlo, para servirlo con ADAPTER.

La vía del 06 (merge fp16 + convertir el modelo entero) necesita del orden de
18GB de RAM: descarga los 15GB del base y monta un fp16 de 16GB. En el server,
con el stack arriba, quedan menos de 10GB disponibles y el proceso muere con
exit 137 — cuatro veces seguidas, dos de ellas recién reiniciado.

Esto convierte SOLO el adaptador (unos 160MB con r=16), lo que baja el proceso
de 18GB a menos de 1GB, y deja que Ollama aplique el LoRA en runtime sobre el
modelo base. El despliegue deja de depender de cuánta memoria libre haya ese
día, y de paso el artefacto pasa de 3.5GB a 160MB.

A cambio Ollama necesita tener el modelo base, que se baja una vez.
"""
import argparse
import json
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
LLAMA_CPP = os.environ.get("LLAMA_CPP_RELEASE", "b10228")  # release fijada: no clonar HEAD en CI

# El adaptador se entrenó sobre el 4-bit de unsloth, que es el modelo oficial
# cuantizado; el conversor necesita la config del original, no sus pesos.
# Si cambias MODELO_BASE, cambia también estos tres a la misma familia.
BASE_HF = os.environ.get("MODELO_BASE_HF", "Qwen/Qwen3-8B")
BASE_OLLAMA = os.environ.get("MODELO_BASE_OLLAMA", "qwen3:8b")
# GGUF f16 del base ya convertido: para fusionar con llama-export-lora hace
# falta el modelo sin cuantizar, y bajarlo hecho evita convertirlo aquí.
BASE_GGUF_HF = os.environ.get("MODELO_BASE_GGUF_HF", "unsloth/Qwen3-8B-GGUF")
BASE_GGUF_FICHERO = os.environ.get("MODELO_BASE_GGUF_FICHERO", "Qwen3-8B-BF16.gguf")


def fusiona(repo, salida_dir, adapter_gguf, nombre, cuantizacion="q4_K_M"):
    """Fusiona el adaptador con el GGUF del base y cuantiza el resultado.

    llama-export-lora trabaja sobre ficheros GGUF con mmap: los 16GB del base
    van a DISCO, no a RAM, así que el pico se queda en un par de gigas. Es la
    misma calidad que fusionar en fp16 con PyTorch —que es lo que mata al
    server— pero sin necesitar 18GB libres.
    """
    from huggingface_hub import hf_hub_download

    print(f"bajando el GGUF f16 del base ({BASE_GGUF_FICHERO})…")
    base = hf_hub_download(repo_id=BASE_GGUF_HF, filename=BASE_GGUF_FICHERO,
                           local_dir=os.path.join(salida_dir, "base"))

    build = os.path.join(repo, "build")
    subprocess.run(["cmake", "-S", repo, "-B", build, "-DCMAKE_BUILD_TYPE=Release",
                    "-DGGML_CUDA=OFF", "-DLLAMA_CURL=OFF"], check=True)
    # el runner es compartido con otros repos: compilar con un job por core deja
    # la máquina sin aire si coincide con el CI de otro proyecto
    subprocess.run(["cmake", "--build", build, "--target", "llama-export-lora",
                    "llama-quantize", "-j", "2"], check=True)

    f16 = os.path.join(salida_dir, f"{nombre}-merged-f16.gguf")
    subprocess.run([os.path.join(build, "bin", "llama-export-lora"),
                    "-m", base, "--lora", os.path.join(salida_dir, adapter_gguf),
                    "-o", f16], check=True)

    q = f"{nombre}-{cuantizacion}.gguf"
    # el último argumento son los hilos: por defecto usa todos los cores y deja
    # la máquina inservible mientras dura (con q8_0 son 16GB leídos y 8.5
    # escritos). Con 2 tarda más y el server sigue usable.
    subprocess.run([os.path.join(build, "bin", "llama-quantize"),
                    f16, os.path.join(salida_dir, q), cuantizacion, "2"], check=True)

    os.remove(f16)                                   # 16GB temporales
    import shutil
    shutil.rmtree(os.path.join(salida_dir, "base"))  # otros 16GB
    print(f"fusionado y cuantizado ({cuantizacion}): {q}")
    return q


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("adapter_dir", help="directorio lora_model del run promocionado")
    ap.add_argument("salida_dir", help="directorio para el GGUF del adaptador y el Modelfile")
    ap.add_argument("--nombre", default=os.environ.get("MODELO_OLLAMA", "mi-voz"),
                    help="nombre del modelo en Ollama (env MODELO_OLLAMA)")
    ap.add_argument("--base-hf", default=BASE_HF, help="id del base en HF (solo se lee su config)")
    ap.add_argument("--base-ollama", default=BASE_OLLAMA, help="modelo base que usará el FROM")
    ap.add_argument("--system", default=os.path.join(AQUI, "system_prompt.txt"))
    ap.add_argument("--run-id", help="run de MLflow: usa su system_prompt registrado")
    ap.add_argument("--cuantizacion", default="q4_K_M",
                    help="q4_K_M pesa menos; q8_0 es casi sin pérdida y conserva "
                         "mejor el efecto del adaptador, a cambio de VRAM")
    ap.add_argument("--fusionar", action="store_true",
                    help="además, fusionar el adaptador con el GGUF del base "
                         "(llama-export-lora) y cuantizar: modelo autocontenido, "
                         "con la calidad del merge y sin el pico de RAM de PyTorch")
    args = ap.parse_args()

    if args.run_id:
        import mlflow

        ruta = mlflow.artifacts.download_artifacts(
            run_id=args.run_id, artifact_path="system_prompt.txt", dst_path="system_del_run"
        )
        with open(ruta, encoding="utf-8") as f:
            system = f.read().strip()
    else:
        with open(args.system, encoding="utf-8") as f:
            system = f.read().strip()

    os.makedirs(args.salida_dir, exist_ok=True)
    repo = os.path.join(args.salida_dir, "llama.cpp")
    if not os.path.isdir(repo):
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", LLAMA_CPP,
             "https://github.com/ggml-org/llama.cpp", repo],
            check=True,
        )

    gguf = f"{args.nombre}-adapter.gguf"
    # --base-model-id descarga solo la config del base (KB), nunca los pesos:
    # es justo lo que evita los 15GB que matan al 06 en este server
    subprocess.run(
        [sys.executable, os.path.join(repo, "convert_lora_to_gguf.py"), args.adapter_dir,
         "--base-model-id", args.base_hf,
         "--outfile", os.path.join(args.salida_dir, gguf), "--outtype", "f16"],
        check=True,
    )

    fusionado = None
    if args.fusionar:
        fusionado = fusiona(repo, args.salida_dir, gguf, args.nombre, args.cuantizacion)

    # mismo TEMPLATE y mismos PARAMETER que el 06: lo que se sirve tiene que ser
    # lo que se evaluó, y el GGUF sigue sin traer chat template
    from importlib.machinery import SourceFileLoader

    seis = SourceFileLoader("seis", os.path.join(AQUI, "06_exporta.py")).load_module()

    origen = f"FROM ./{fusionado}\n\n" if fusionado else f"FROM {args.base_ollama}\n\nADAPTER ./{gguf}\n\n"
    with open(os.path.join(args.salida_dir, "Modelfile"), "w", encoding="utf-8") as f:
        f.write(
            origen +
            f'SYSTEM """{system}"""\n'
            f'\nTEMPLATE """{seis.PLANTILLA}"""\n'
            "\nPARAMETER temperature 0.7"
            "\nPARAMETER top_p 0.9"
            "\nPARAMETER repeat_penalty 1.1"
            "\nPARAMETER num_predict 700"
            '\nPARAMETER stop "<|im_end|>"\n'
        )

    receta = {"system": system, "template": seis.PLANTILLA, "parameters": seis.PARAMETROS}
    receta.update({"fusionado": fusionado} if fusionado
                  else {"from": args.base_ollama, "adapter": gguf})
    with open(os.path.join(args.salida_dir, "ollama_create.json"), "w", encoding="utf-8") as f:
        json.dump(receta, f, ensure_ascii=False, indent=2)

    tam = os.path.getsize(os.path.join(args.salida_dir, gguf)) / 1e6
    print(f"adaptador GGUF ({tam:.0f} MB) y Modelfile en {args.salida_dir}")
    print(f"En el server, una sola vez:  ollama pull {args.base_ollama}")
    print(f"Y después:  cd {args.salida_dir} && ollama create {args.nombre} -f Modelfile")


if __name__ == "__main__":
    main()
