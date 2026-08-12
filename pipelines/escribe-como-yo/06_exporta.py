#!/usr/bin/env python3
"""Exporta el run promocionado a Ollama: GGUF q4_k_m + Modelfile.

Solo para el run que se promociona (regla de artefactos: el GGUF pesa GBs y
se regenera desde el adaptador — no se guarda uno por run). El SYSTEM del
Modelfile replica exactamente el system prompt del entrenamiento: usar otra
plantilla en inferencia degrada el modelo en silencio.

Corre en el server (GPU). Al terminar imprime el ollama create.
"""
import argparse
import json
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
# Versión fijada del conversor: este código se ejecuta en el runner y clonar
# HEAD sería invitar a la cadena de suministro a entrenar con nosotros.
LLAMA_CPP = os.environ.get("LLAMA_CPP_RELEASE", "b10228")

# El GGUF que sale de save_pretrained_merged + convert_hf_to_gguf.py NO lleva
# chat template: sin este TEMPLATE, Ollama cae a "{{ .Prompt }}" y sirve el
# brief pelado — sin ChatML y descartando el SYSTEM. El modelo pasa a modo
# continuación de texto y devuelve artefactos del export ("Ver más"): la voz
# desaparece y nada en los logs lo delata.
#
# Replica el prompt del entrenamiento: apply_chat_template(add_generation_prompt
# =True, enable_thinking=False), que en Qwen3 abre la respuesta con el bloque
# <think> vacío. Prerrellenarlo aquí da la misma generación que dejar que lo
# emita el modelo (verificado a igualdad de semilla) y evita que asome en el chat.
PLANTILLA = (
    "{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}"
    "{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}"
    "<|im_start|>assistant\n<think>\n\n</think>\n\n{{ .Response }}<|im_end|>\n"
)

PARAMETROS = {"temperature": 0.7, "top_p": 0.9, "repeat_penalty": 1.1,
              "num_predict": 700, "stop": ["<|im_end|>"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("adapter_dir", help="directorio lora_model del run promocionado")
    ap.add_argument("salida_dir", help="directorio para el GGUF y el Modelfile")
    ap.add_argument("--cuantizacion", default="q4_K_M", help="se la aplica Ollama en el create")
    ap.add_argument("--nombre", default=os.environ.get("MODELO_OLLAMA", "mi-voz"),
                    help="nombre del modelo en Ollama (env MODELO_OLLAMA)")
    ap.add_argument("--system", default=os.path.join(AQUI, "system_prompt.txt"))
    ap.add_argument("--run-id", help="run de MLflow: usa su system_prompt registrado "
                    "(garantiza el mismo system con el que entrenó el adaptador)")
    args = ap.parse_args()

    if args.run_id:
        import mlflow

        ruta_system = mlflow.artifacts.download_artifacts(
            run_id=args.run_id, artifact_path="system_prompt.txt", dst_path="system_del_run"
        )
        with open(ruta_system, encoding="utf-8") as f:
            system = f.read().strip()
    else:
        with open(args.system, encoding="utf-8") as f:
            system = f.read().strip()

    # unsloth SIEMPRE primero: parchea transformers al importarse
    from unsloth import FastLanguageModel

    # from_pretrained sobre el directorio del adaptador carga base 4-bit + LoRA
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.adapter_dir, max_seq_length=2048, load_in_4bit=True
    )

    os.makedirs(args.salida_dir, exist_ok=True)

    # Sin compilar nada (el builder de llama.cpp de unsloth es frágil en
    # contenedores viejos): fusionar el LoRA a fp16, convertir a GGUF f16 con
    # el conversor PYTHON de llama.cpp, y la cuantización la hace el Ollama
    # del host en el propio create (-q). El f16 pesa ~16GB pero es temporal.
    import shutil
    import subprocess
    import sys

    dir_merged = os.path.join(args.salida_dir, "merged16")
    model.save_pretrained_merged(dir_merged, tokenizer, save_method="merged_16bit")

    repo_llama = os.path.join(args.salida_dir, "llama.cpp")
    if not os.path.isdir(repo_llama):
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", LLAMA_CPP,
             "https://github.com/ggml-org/llama.cpp", repo_llama],
            check=True,
        )
    gguf = f"{args.nombre}-f16.gguf"
    subprocess.run(
        [sys.executable, os.path.join(repo_llama, "convert_hf_to_gguf.py"), dir_merged,
         "--outfile", os.path.join(args.salida_dir, gguf), "--outtype", "f16"],
        check=True,
    )
    shutil.rmtree(dir_merged)
    shutil.rmtree(repo_llama)

    # Modelfile con el SYSTEM del run, la PLANTILLA del entrenamiento y el
    # sampling con el que se evaluó a ciegas — sin los PARAMETER, Ollama sirve
    # con sus defaults (temp 0.8) y lo servido no es lo validado.
    with open(os.path.join(args.salida_dir, "Modelfile"), "w", encoding="utf-8") as f:
        f.write(
            f'FROM ./{gguf}\n\nSYSTEM """{system}"""\n'
            f'\nTEMPLATE """{PLANTILLA}"""\n'
            "\nPARAMETER temperature 0.7"
            "\nPARAMETER top_p 0.9"
            "\nPARAMETER repeat_penalty 1.1"
            "\nPARAMETER num_predict 700"
            '\nPARAMETER stop "<|im_end|>"\n'
        )

    # Mismo contenido para el create por API (el CI no tiene el binario de
    # ollama en el runner): así el cuerpo del create no se parsea del Modelfile.
    with open(os.path.join(args.salida_dir, "ollama_create.json"), "w", encoding="utf-8") as f:
        json.dump({"system": system, "template": PLANTILLA, "parameters": PARAMETROS},
                  f, ensure_ascii=False, indent=2)

    print(f"GGUF f16 y Modelfile en {args.salida_dir}")
    print(f"Siguiente paso (la cuantización la hace Ollama):\n"
          f"  cd {args.salida_dir} && ollama create {args.nombre} -q {args.cuantizacion} -f Modelfile")


if __name__ == "__main__":
    main()
