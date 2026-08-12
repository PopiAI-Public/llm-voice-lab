#!/usr/bin/env python3
"""Entrena el QLoRA de escribe-como-yo y registra el run en MLflow.

Corre en la máquina con GPU, no en el portátil. Entorno: el venv congelado en
requirements-entreno.lock (unsloth + trl + mlflow) y MLFLOW_TRACKING_URI
apuntando al MLflow del stack. Probado en una RTX 3060 de 12 GB, que es el
suelo razonable para un 8B en 4 bits con secuencia de 2k.

El run registra params, la versión del dataset (sha256 de train.jsonl), la loss
de train y validación, y el adaptador LoRA como artefacto. Un run sin versión
de dataset no cuenta como hecho — por eso se calcula aquí y no se pasa a mano.
"""
import argparse
import hashlib
import json
import os
import shutil
from importlib.metadata import version as version_de


def sha256_fichero(ruta: str) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset_dir", help="directorio con train.jsonl y val.jsonl")
    ap.add_argument("salida_dir", help="directorio del run bajo outputs/ (checkpoints y adaptador)")
    ap.add_argument("--base", default=os.environ.get("MODELO_BASE", "unsloth/Qwen3-8B-bnb-4bit"),
                    help="modelo base en 4 bits (env MODELO_BASE)")
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--epocas", type=float, default=2)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--acumulacion", type=int, default=8)
    ap.add_argument("--secuencia", type=int, default=2048)
    ap.add_argument("--solo-post", action="store_true",
                    help="la loss solo sobre el post (enmascara system y brief)")
    ap.add_argument("--sintetico", action="store_true", help="etiqueta el run como dataset sintético")
    ap.add_argument("--iteracion", default="1")
    ap.add_argument("--nota", default="", help="qué cambia respecto al run anterior")
    args = ap.parse_args()

    ruta_train = os.path.join(args.dataset_dir, "train.jsonl")
    ruta_val = os.path.join(args.dataset_dir, "val.jsonl")
    sha_train = sha256_fichero(ruta_train)

    # Contrato fase 2: si el dataset viene de un snapshot de la tabla de pares,
    # 03 deja version.json y esa es la versión. Si no, el sha del fichero (fase 1).
    ruta_version = os.path.join(args.dataset_dir, "version.json")
    if os.path.exists(ruta_version):
        with open(ruta_version, encoding="utf-8") as f:
            version_dataset = json.load(f)["dataset_version"]
    else:
        version_dataset = sha_train

    # Imports pesados tras validar argumentos: unsloth tarda casi un minuto en
    # cargar y no hay razón para pagarlo antes de saber si los argumentos valen.
    #
    # EL ORDEN IMPORTA y por eso este bloque lleva `noqa`: unsloth parchea
    # transformers y trl AL IMPORTARSE. Si un ordenador de imports lo mueve
    # detrás (alfabéticamente va el último), los parches no se aplican y el
    # entrenamiento sale mal sin decir nada.
    from unsloth import FastLanguageModel  # noqa: I001
    from unsloth.chat_templates import train_on_responses_only

    import mlflow
    import torch
    from datasets import load_dataset
    from trl import SFTConfig, SFTTrainer

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base,
        max_seq_length=args.secuencia,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.rank,
        lora_alpha=args.alpha,
        lora_dropout=0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
    )

    datos = load_dataset("json", data_files={"train": ruta_train, "val": ruta_val})

    # El texto de entrenamiento replica EXACTAMENTE el prompt de inferencia de
    # 05_evalua.py (add_generation_prompt + enable_thinking=False, que en Qwen3
    # añade el bloque <think> vacío) y termina en eos. Renderizar la conversación
    # entera con apply_chat_template omite ese bloque: el afinado aprende una
    # distribución que en inferencia nunca ve, y sin EOS aprendido no sabe parar.
    def a_texto(ejemplo):
        conv = ejemplo["conversations"]
        try:
            prompt = tokenizer.apply_chat_template(
                conv[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
        except TypeError:  # plantilla sin soporte de enable_thinking
            prompt = tokenizer.apply_chat_template(conv[:-1], tokenize=False, add_generation_prompt=True)
        return {"text": prompt + conv[-1]["content"] + tokenizer.eos_token}

    datos = datos.map(a_texto)

    batch, acumulacion = args.batch, args.acumulacion
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=datos["train"],
        eval_dataset=datos["val"],
        args=SFTConfig(
            dataset_text_field="text",
            max_length=args.secuencia,
            # unsloth parchea el default de eos_token con un placeholder que TRL 0.24 rechaza
            eos_token=tokenizer.eos_token,
            per_device_train_batch_size=batch,
            gradient_accumulation_steps=acumulacion,
            num_train_epochs=args.epocas,
            learning_rate=args.lr,
            warmup_steps=10,
            weight_decay=0.01,
            optim="adamw_8bit",
            bf16=torch.cuda.is_bf16_supported(),
            fp16=not torch.cuda.is_bf16_supported(),
            eval_strategy="epoch",
            # La evaluación petaba la GPU con CUDA out of memory (pedía 3.5GB
            # extra sobre los 8 que ya ocupa el entrenamiento): el Trainer
            # acumula los logits de validación y los convierte a fp32, y con un
            # vocabulario de 151k cada ejemplo son cientos de MB. De la eval
            # solo se usa la loss, así que no hace falta guardar ni un logit.
            per_device_eval_batch_size=1,
            prediction_loss_only=True,
            # con corpus pequeño el sobreajuste llega en pocas épocas: guardar
            # por época y quedarse con la de mejor val_loss
            save_strategy="epoch",
            save_total_limit=2,
            load_best_model_at_end=True,
            metric_for_best_model="eval_loss",
            logging_steps=1,
            output_dir=args.salida_dir,
            report_to="none",  # el registro en MLflow se hace a mano, abajo
            seed=42,
        ),
    )

    if args.solo_post:
        trainer = train_on_responses_only(
            trainer,
            instruction_part="<|im_start|>user\n",
            response_part="<|im_start|>assistant\n",
        )

    mlflow.set_experiment("escribe-como-yo")
    with mlflow.start_run():
        mlflow.set_tags({
            "proyecto": "escribe-como-yo",
            "iteracion": args.iteracion,
            "dataset": "sintetico" if args.sintetico else "real",
            "nota": args.nota,
        })
        # el system que el modelo VIO (desde los datos, no desde el fichero):
        # cambia el system => cambia el train.jsonl aunque snapshot y semilla
        # se repitan, y esto lo deja explícito en el run
        system_visto = datos["train"][0]["conversations"][0]["content"]
        mlflow.log_text(system_visto, "system_prompt.txt")
        mlflow.log_params({
            "system_prompt_sha256": hashlib.sha256(system_visto.encode("utf-8")).hexdigest(),
            "modelo_base": args.base,
            "rank": args.rank,
            "alpha": args.alpha,
            "learning_rate": args.lr,
            "epocas": args.epocas,
            "batch_efectivo": batch * acumulacion,
            "secuencia": args.secuencia,
            "solo_post": args.solo_post,
            "dataset_version": version_dataset,
            "train_sha256": sha_train,
            "n_train": len(datos["train"]),
            "n_val": len(datos["val"]),
            # entorno: sin esto, "reproducir el run bueno" es una apuesta
            **{f"version_{p}": version_de(p) for p in ("unsloth", "trl", "transformers", "torch", "peft")},
        })

        trainer.train()

        for registro in trainer.state.log_history:
            if "loss" in registro:
                mlflow.log_metric("train_loss", registro["loss"], step=registro["step"])
            if "eval_loss" in registro:
                mlflow.log_metric("val_loss", registro["eval_loss"], step=registro["step"])

        ruta_lora = os.path.join(args.salida_dir, "lora_model")
        model.save_pretrained(ruta_lora)
        tokenizer.save_pretrained(ruta_lora)

        # Sonda antidegeneración: (1) el texto EXACTO que vio el modelo (unsloth
        # parchea plantillas: no fiarse de reproducciones locales) y (2) generar
        # con un brief del propio train recién entrenado, sin recarga de por
        # medio. Si esto no se parece al post real, el bug es del entrenamiento.
        print("== sonda: cola del primer ejemplo de train ==")
        print(repr(datos["train"][0]["text"][-300:]))
        ids_sonda = tokenizer(datos["train"][0]["text"], add_special_tokens=False)["input_ids"]
        print(f"último token: {ids_sonda[-1]} ({tokenizer.decode([ids_sonda[-1]])!r}); "
              f"eos_token_id: {tokenizer.eos_token_id}")

        FastLanguageModel.for_inference(model)
        conv_sonda = datos["train"][0]["conversations"]
        try:
            entrada = tokenizer.apply_chat_template(
                conv_sonda[:-1], add_generation_prompt=True, enable_thinking=False,
                return_tensors="pt",
            )
        except TypeError:
            entrada = tokenizer.apply_chat_template(
                conv_sonda[:-1], add_generation_prompt=True, return_tensors="pt"
            )
        import torch as _torch
        with _torch.no_grad():
            salida_sonda = model.generate(
                input_ids=entrada.to(model.device), max_new_tokens=400,
                temperature=0.7, top_p=0.9, do_sample=True,
            )
        print("== sonda: generación con el brief del primer ejemplo de train ==")
        print(tokenizer.decode(salida_sonda[0][entrada.shape[1]:], skip_special_tokens=True)[:1200])
        print("== sonda: post real de ese ejemplo ==")
        print(conv_sonda[-1]["content"][:400])

        # Cloudflare corta subidas >100MB: con MLFLOW_ARTIFACTS_DIR (la ruta del
        # bind mount del artifact store en el host) se escribe directo a disco.
        artifacts_dir = os.environ.get("MLFLOW_ARTIFACTS_DIR")
        if artifacts_dir:
            run = mlflow.active_run()
            destino = os.path.join(
                artifacts_dir, run.info.experiment_id, run.info.run_id, "artifacts", "lora_model"
            )
            shutil.copytree(ruta_lora, destino, dirs_exist_ok=True)
        else:
            mlflow.log_artifacts(ruta_lora, artifact_path="lora_model")

        print(f"Run registrado. Dataset {version_dataset[:12]}…, adaptador en {ruta_lora}")


if __name__ == "__main__":
    main()
