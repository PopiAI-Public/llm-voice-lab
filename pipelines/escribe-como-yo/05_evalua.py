#!/usr/bin/env python3
"""Evalúa el afinado contra el modelo base con los mismos briefs.

Para cada brief genera un borrador con el modelo base (con el mismo system
prompt) y otro con base+adaptador, y escribe un JSONL con ambos para revisión
a ciegas. Con --run-id, sube el resultado como artefacto del run en MLflow
(la "muestra de generaciones" del contrato de registro).

Corre en el server (GPU). El veredicto lo das tú leyendo las salidas: si el
afinado no gana claramente en voz, el problema es el dataset.
"""
import argparse
import json
import os

AQUI = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("briefs_txt", help="un brief por línea; los de verdad se escriben a mano")
    ap.add_argument("adapter_dir", help="directorio lora_model del run a evaluar")
    ap.add_argument("salida_jsonl", help="JSONL con {brief, base, afinado}")
    ap.add_argument("--base", default=os.environ.get("MODELO_BASE", "unsloth/Qwen3-8B-bnb-4bit"),
                    help="mismo base con el que se entrenó el adaptador (env MODELO_BASE)")
    ap.add_argument("--system", default=os.path.join(AQUI, "system_prompt.txt"))
    ap.add_argument("--run-id", help="run de MLflow al que subir el resultado como artefacto")
    ap.add_argument("--limite", type=int, help="evaluar solo los N primeros briefs (para probar)")
    ap.add_argument("--max-tokens", type=int, default=700)
    args = ap.parse_args()

    with open(args.briefs_txt, encoding="utf-8") as f:
        briefs = [linea.strip() for linea in f if linea.strip()]
    if args.limite:
        briefs = briefs[: args.limite]
    with open(args.system, encoding="utf-8") as f:
        system = f.read().strip()

    # Vía vainilla (transformers+PEFT): una sola carga del base en 4 bits con el
    # adaptador encima; la columna base se genera con el adaptador desactivado.
    # diag_adaptador.py demostró que unsloth no alteraba las generaciones, y en
    # 12 GB no caben dos cargas del base — memoria y simplicidad antes que
    # velocidad de inferencia.
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForCausalLM.from_pretrained(args.base, device_map={"": 0})
    model = PeftModel.from_pretrained(model, args.adapter_dir)
    model.eval()

    def genera(brief: str) -> str:
        mensajes = [
            {"role": "system", "content": system},
            {"role": "user", "content": brief},
        ]
        entrada = tokenizer.apply_chat_template(
            mensajes, add_generation_prompt=True, enable_thinking=False,
            return_tensors="pt",
        )
        if not torch.is_tensor(entrada):  # según versión, BatchEncoding
            entrada = entrada["input_ids"]
        entrada = entrada.to(model.device)
        with torch.no_grad():
            salida = model.generate(
                input_ids=entrada, max_new_tokens=args.max_tokens,
                temperature=0.7, top_p=0.9, do_sample=True,
                # mismas condiciones que Ollama en producción (repeat_penalty
                # 1.1 por defecto); además corta bucles y ecos del brief
                repetition_penalty=1.1,
            )
        return tokenizer.decode(salida[0][entrada.shape[1]:], skip_special_tokens=True).strip()

    resultados = []
    print(f"Generando base y afinado ({len(briefs)} briefs)…")
    for i, brief in enumerate(briefs, 1):
        with model.disable_adapter():
            base = genera(brief)
        resultados.append({"brief": brief, "base": base, "afinado": genera(brief)})
        print(f"  [{i}/{len(briefs)}]", flush=True)

    with open(args.salida_jsonl, "w", encoding="utf-8") as f:
        for r in resultados:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(resultados)} comparaciones en {args.salida_jsonl}")

    if args.run_id:
        import mlflow

        with mlflow.start_run(run_id=args.run_id):
            mlflow.log_artifact(args.salida_jsonl, artifact_path="eval")
        print(f"Subido como artefacto eval/ del run {args.run_id}")


if __name__ == "__main__":
    main()
