#!/usr/bin/env python3
"""Ingesta el corpus de posts en la tabla Iceberg del lakehouse.

Tabla auxiliar: cada ingesta reemplaza el corpus completo y crea un snapshot
nuevo — cada regeneración o cura del dataset queda versionada, con time travel
para responder "¿qué corpus produjo el modelo bueno?".

El lakehouse ingesta copias: la fuente de verdad sigue siendo el pipeline
(data/interim/posts.jsonl) hasta que la tabla se lo gane.

La que se entrena es `pares` (ingesta_pares.py); esta guarda los posts sin
brief, útil para consultarlos y para regenerar briefs sin volver al export.

El warehouse vive en LAKEHOUSE_DIR (ver catalogo.py). Entorno propio:
requirements-lakehouse.lock.
"""
import argparse
import hashlib
import json


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("posts_jsonl", help="corpus filtrado (salida de 01_filtra_posts.py)")
    ap.add_argument("--origen", required=True, choices=["sintetico", "linkedin"],
                    help="procedencia del corpus — lo sintético jamás sin etiquetar")
    args = ap.parse_args()

    import pyarrow as pa
    from catalogo import abre
    from pyiceberg.exceptions import NamespaceAlreadyExistsError, NoSuchTableError

    with open(args.posts_jsonl, encoding="utf-8") as f:
        filas = [json.loads(linea) for linea in f]

    corpus = pa.table({
        "id": [hashlib.sha256(p["post"].encode("utf-8")).hexdigest()[:16] for p in filas],
        "fecha": [p.get("fecha", "") for p in filas],
        "post": [p["post"] for p in filas],
        "origen": [args.origen] * len(filas),
    })

    catalogo = abre()
    try:
        catalogo.create_namespace("escribe_como_yo")
    except NamespaceAlreadyExistsError:
        pass
    try:
        tabla = catalogo.load_table("escribe_como_yo.posts")
    except NoSuchTableError:
        tabla = catalogo.create_table("escribe_como_yo.posts", schema=corpus.schema)

    tabla.overwrite(corpus)
    snap = tabla.current_snapshot()
    print(f"{len(filas)} posts ({args.origen}) -> snapshot {snap.snapshot_id}")
    print("Ese snapshot ID es la versión de este corpus. Historial: lakehouse/snapshots.py")


if __name__ == "__main__":
    main()
