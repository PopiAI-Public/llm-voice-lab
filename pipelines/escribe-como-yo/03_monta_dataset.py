#!/usr/bin/env python3
"""Monta train.jsonl / val.jsonl desde un snapshot de la tabla de pares.

El contrato de fase 2: el dataset no es "los ficheros que haya en la carpeta"
sino una versión identificada — un snapshot de `escribe_como_yo.pares` más la
semilla y fracción del split. Todo queda en version.json junto a los JSONL, y
04_entrena.py lo registra en MLflow como dataset_version.

Cada ejemplo: system fijo (system_prompt.txt) + user (brief) + assistant (post).
Requiere el venv del lakehouse (lee la tabla Iceberg). Time travel: --snapshot
reconstruye el dataset exacto de cualquier versión pasada del corpus.
"""
import argparse
import json
import os
import random
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "..", "lakehouse"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("salida_dir", help="directorio para train.jsonl, val.jsonl y version.json")
    ap.add_argument("--snapshot", type=int, help="versión del corpus; por defecto la actual")
    ap.add_argument("--system", default=os.path.join(AQUI, "system_prompt.txt"))
    ap.add_argument("--val", type=float, default=0.10, help="fracción de validación")
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--origenes", help="orígenes a incluir, separados por comas "
                    "(por defecto todos): permite entrenar con y sin un material "
                    "y comparar en la eval a ciegas")
    args = ap.parse_args()

    from catalogo import abre

    with open(args.system, encoding="utf-8") as f:
        system = f.read().strip()

    tabla = abre().load_table("escribe_como_yo.pares")
    snapshot = args.snapshot or tabla.current_snapshot().snapshot_id
    pares = tabla.scan(snapshot_id=snapshot).to_arrow().to_pylist()
    if args.origenes:
        pedidos = {o.strip() for o in args.origenes.split(",")}
        hay = {p["origen"] for p in pares}
        if pedidos - hay:
            raise SystemExit(f"orígenes que no están en el snapshot: "
                             f"{', '.join(sorted(pedidos - hay))} (hay: {', '.join(sorted(hay))})")
        pares = [p for p in pares if p["origen"] in pedidos]
    origenes = sorted({p["origen"] for p in pares})

    def ejemplo(p):
        return {
            "conversations": [
                {"role": "system", "content": system},
                {"role": "user", "content": p["brief"]},
                {"role": "assistant", "content": p["post"]},
            ]
        }

    # El split se reparte por POST, no por par: un mismo post puede estar en la
    # tabla con varios briefs, y si sus copias caen a los dos lados el modelo ve
    # en validación un texto que ya memorizó en train. La val_loss bajaría por
    # fuga y load_best_model_at_end — que es quien nos salva del sobreajuste —
    # elegiría la época equivocada.
    por_post = {}
    for p in pares:
        por_post.setdefault(p["post"], []).append(p)
    grupos = sorted(por_post.values(), key=lambda g: g[0]["post"])
    random.Random(args.semilla).shuffle(grupos)

    n_val_posts = max(1, round(len(grupos) * args.val))
    val = [ejemplo(p) for g in grupos[:n_val_posts] for p in g]
    train = [ejemplo(p) for g in grupos[n_val_posts:] for p in g]
    random.Random(args.semilla).shuffle(train)
    random.Random(args.semilla).shuffle(val)

    solapan = {c["conversations"][2]["content"] for c in train} & {
        c["conversations"][2]["content"] for c in val
    }
    if solapan:
        raise SystemExit(f"fuga: {len(solapan)} posts en train y val a la vez")

    os.makedirs(args.salida_dir, exist_ok=True)
    for nombre, filas in (("train", train), ("val", val)):
        with open(os.path.join(args.salida_dir, f"{nombre}.jsonl"), "w", encoding="utf-8") as f:
            for fila in filas:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")

    # El split entra en la versión: desde que se reparte por post, el mismo
    # snapshot y la misma semilla dan un reparto distinto al de antes. Sin este
    # sufijo, dos dataset_version idénticos reconstruirían ficheros diferentes.
    version = f"pares@{snapshot} semilla={args.semilla} val={args.val} split=por-post"
    if args.origenes:
        version += f" origenes={','.join(origenes)}"
    with open(os.path.join(args.salida_dir, "version.json"), "w", encoding="utf-8") as f:
        json.dump({"dataset_version": version, "snapshot": snapshot,
                   "semilla": args.semilla, "val": args.val, "split": "por-post",
                   "n_train": len(train), "n_val": len(val),
                   "n_posts": len(grupos), "n_posts_val": n_val_posts,
                   "origenes": origenes}, f, ensure_ascii=False, indent=2)

    print(f"{len(train)} train / {len(val)} val en {args.salida_dir} "
          f"({len(grupos)} posts únicos, {n_val_posts} en val; origen: {', '.join(origenes)})")
    print(f"Versión del dataset: {version}")
    print("Antes de entrenar: lee los JSONL enteros. La cura se hace en la tabla, no aquí.")


if __name__ == "__main__":
    main()
