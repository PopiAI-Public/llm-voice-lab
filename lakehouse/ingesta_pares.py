#!/usr/bin/env python3
"""Ingesta los pares brief→post en la tabla `escribe_como_yo.pares`.

Esta tabla es el corpus que se cura: cada ingesta (o cada cura posterior con
SQL) reemplaza el contenido y crea un snapshot. El snapshot ID es la versión
del dataset que consume el entrenamiento — el contrato de fase 2.

Por defecto reemplaza la tabla entera (primera carga de un export). Con
--anadir, conserva lo que ya hay y solo suma los pares nuevos: es el modo para
incorporar material sin perder la cura, que vive en la tabla y no en ficheros.
"""
import argparse
import hashlib
import json


def identifica(post: str, brief: str) -> str:
    """id del par, no del post: el mismo post puede entrar con varios briefs.

    Multiplicar briefs sobre un post ya curado es aumento legítimo (el target
    sigue siendo texto del autor), y con el id derivado solo del post esas
    variantes colisionaban en una sola fila.
    """
    return hashlib.sha256(f"{post}\x00{brief}".encode()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pares_jsonl", help="salida de 02_genera_briefs.py (curada o por curar)")
    ap.add_argument("--origen", required=True,
                    choices=["sintetico", "linkedin", "linkedin-comentario", "linkedin-dm",
                             "linkedin-articulo", "rechazo", "ficha"],
                    help="procedencia del material: es lo que permite montar el dataset "
                         "con y sin un género (03_monta_dataset.py --origenes)")
    ap.add_argument("--anadir", action="store_true",
                    help="sumar a lo que ya hay en la tabla en vez de reemplazarla")
    args = ap.parse_args()

    import pyarrow as pa
    from catalogo import abre
    from pyiceberg.exceptions import NamespaceAlreadyExistsError, NoSuchTableError

    with open(args.pares_jsonl, encoding="utf-8") as f:
        filas = [json.loads(linea) for linea in f]

    nuevos = [
        {
            "id": identifica(p["post"], p["brief"]),
            "fecha": p.get("fecha", ""),
            "post": p["post"],
            "brief": p["brief"],
            "origen": args.origen,
        }
        for p in filas
    ]

    catalogo = abre()
    try:
        catalogo.create_namespace("escribe_como_yo")
    except NamespaceAlreadyExistsError:
        pass
    try:
        tabla = catalogo.load_table("escribe_como_yo.pares")
    except NoSuchTableError:
        tabla = catalogo.create_table(
            "escribe_como_yo.pares", schema=pa.Table.from_pylist(nuevos).schema
        )

    if args.anadir:
        actual = tabla.scan().to_arrow()
        existentes = actual.to_pylist()
        ya = {p["id"] for p in existentes}
        suman = [p for p in nuevos if p["id"] not in ya]
        repetidos = len(nuevos) - len(suman)
        corpus = pa.Table.from_pylist(existentes + suman, schema=actual.schema)
        tabla.overwrite(corpus)
        print(f"+{len(suman)} pares ({args.origen})"
              f"{f', {repetidos} ya estaban' if repetidos else ''}"
              f" -> {len(corpus)} en total, snapshot {tabla.current_snapshot().snapshot_id}")
        print("Ese snapshot ID es la versión del dataset: 03_monta_dataset.py lo consume.")
        return

    corpus = pa.Table.from_pylist(nuevos)
    tabla.overwrite(corpus)
    print(f"{len(filas)} pares ({args.origen}) -> snapshot {tabla.current_snapshot().snapshot_id}")
    print("Ese snapshot ID es la versión del dataset: 03_monta_dataset.py lo consume.")


if __name__ == "__main__":
    main()
