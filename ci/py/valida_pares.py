#!/usr/bin/env python3
"""Comprueba un JSONL de pares antes de que toque la tabla.

Una ingesta mal formada no falla: entra y se descubre en la eval, tres horas de
GPU después. Sale más barato mirar aquí.

Uso: valida_pares.py <fichero.jsonl>
"""
import json
import sys


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"uso: {sys.argv[0]} <fichero.jsonl>")

    filas = []
    with open(sys.argv[1], encoding="utf-8") as f:
        for n, linea in enumerate(f, 1):
            if not linea.strip():
                continue
            try:
                filas.append(json.loads(linea))
            except json.JSONDecodeError as e:
                raise SystemExit(f"línea {n}: JSON inválido ({e})") from e

    if not filas:
        raise SystemExit("el fichero no trae ni una fila")

    faltan = [i for i, p in enumerate(filas, 1) if not p.get("post") or not p.get("brief")]
    if faltan:
        raise SystemExit(f"filas sin post o sin brief: {faltan[:10]}")

    print(f"{len(filas)} pares listos para ingerir")


if __name__ == "__main__":
    main()
