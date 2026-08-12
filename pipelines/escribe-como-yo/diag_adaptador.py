#!/usr/bin/env python3
"""Diagnóstico del adaptador por la vía vainilla (transformers+PEFT, sin unsloth).

Tres respuestas en un run:
  1. ¿Cuánto pesa el LoRA? (normas de las matrices B: ~0 = adaptador casi identidad)
  2. ¿Qué genera el afinado cargado por la vía vainilla? (si aquí sale sano y con
     unsloth degenerado, el bug es del camino de inferencia de unsloth)
  3. ¿Qué genera el base por esa misma vía? (control)

Uso:  diag_adaptador.py <run_id> [brief]

Sin brief usa el primero de briefs_eval.txt. Lo suyo es pasarle un brief que
esté en el train: si con material que el modelo ha visto tampoco se parece al
original, el problema no es de generalización.
"""
import os
import sys

import mlflow
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

AQUI = os.path.dirname(os.path.abspath(__file__))


def brief_por_defecto() -> str:
    with open(os.path.join(AQUI, "briefs_eval.txt"), encoding="utf-8") as f:
        for linea in f:
            if linea.strip():
                return linea.strip()
    raise SystemExit("briefs_eval.txt está vacío: pasa el brief como segundo argumento")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(f"uso: {sys.argv[0]} <run_id> [brief]")
    run_id = sys.argv[1]
    brief = sys.argv[2] if len(sys.argv) > 2 else brief_por_defecto()
    base_id = os.environ.get("MODELO_BASE", "unsloth/Qwen3-8B-bnb-4bit")

    adaptador = mlflow.artifacts.download_artifacts(
        run_id=run_id, artifact_path="lora_model", dst_path="adapter_diag"
    )

    tok = AutoTokenizer.from_pretrained(base_id)
    model = AutoModelForCausalLM.from_pretrained(base_id, device_map={"": 0})
    model = PeftModel.from_pretrained(model, adaptador)
    model.eval()

    normas = [
        (n, float(p.norm())) for n, p in model.named_parameters() if "lora_B" in n
    ]
    total = sum(v for _, v in normas)
    print(f"== normas lora_B: suma total {total:.4f} sobre {len(normas)} matrices ==")
    for n, v in normas[:4]:
        print(f"  {v:.5f}  {n}")

    with open(os.path.join(AQUI, "system_prompt.txt"), encoding="utf-8") as f:
        system = f.read().strip()
    mensajes = [
        {"role": "system", "content": system},
        {"role": "user", "content": brief},
    ]
    entrada = tok.apply_chat_template(
        mensajes, add_generation_prompt=True, enable_thinking=False, return_tensors="pt"
    )
    if not torch.is_tensor(entrada):  # según versión, devuelve BatchEncoding
        entrada = entrada["input_ids"]
    entrada = entrada.to(model.device)

    def genera():
        return model.generate(
            input_ids=entrada, max_new_tokens=350,
            temperature=0.7, top_p=0.9, do_sample=True,
        )

    # Misma semilla en los dos: si las generaciones salen idénticas, el
    # adaptador no está haciendo nada (y las normas de arriba lo confirmarán).
    torch.manual_seed(42)
    salidas = [("afinado (peft vainilla)", genera())]
    with model.disable_adapter():
        salidas.append(("base (adapter off)", genera()))

    for etiqueta, salida in salidas:
        print(f"\n== {etiqueta} ==")
        print(tok.decode(salida[0][entrada.shape[1]:], skip_special_tokens=True)[:900])


if __name__ == "__main__":
    main()
