#!/usr/bin/env python3
"""Filtra y deduplica los posts del export de LinkedIn.

Entrada: Shares.csv (columna ShareCommentary).
Salida: JSONL con {"fecha", "post"}, un post por línea.
Fuera: posts de menos de 180 caracteres (reposts, agradecimientos) y duplicados.
"""
import argparse
import csv
import json
import re

MIN_CARACTERES = 180


def limpia(texto: str) -> str:
    """Deshace el encomillado por línea del export de LinkedIn.

    ShareCommentary llega con cada línea envuelta en comillas
    (linea1"\\n""\\n"linea2; la línea "" es una línea en blanco) y las comillas
    reales del texto dobladas. Quitar exactamente una comilla por extremo de
    línea restaura el post original, citas legítimas incluidas.
    """
    lineas = []
    for linea in texto.split("\n"):
        if linea.startswith('"'):
            linea = linea[1:]
        if linea.endswith('"'):
            linea = linea[:-1]
        lineas.append(linea)
    return "\n".join(lineas).strip()


def normaliza(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().lower()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("shares_csv", help="Shares.csv del export de LinkedIn")
    ap.add_argument("salida_jsonl", help="JSONL de posts filtrados")
    args = ap.parse_args()

    posts = []
    vistos = set()
    total = cortos = duplicados = 0
    with open(args.shares_csv, newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            texto = limpia((fila.get("ShareCommentary") or "").strip())
            if not texto:
                continue
            total += 1
            if len(texto) < MIN_CARACTERES:
                cortos += 1
                continue
            clave = normaliza(texto)
            if clave in vistos:
                duplicados += 1
                continue
            vistos.add(clave)
            posts.append({"fecha": (fila.get("Date") or "").strip(), "post": texto})

    with open(args.salida_jsonl, "w", encoding="utf-8") as f:
        for p in posts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    print(
        f"{total} posts con texto: {cortos} cortos fuera, {duplicados} duplicados fuera "
        f"-> {len(posts)} guardados en {args.salida_jsonl}"
    )


if __name__ == "__main__":
    main()
