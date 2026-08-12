#!/usr/bin/env python3
"""Cura la tabla de pares: cada operación es un snapshot nuevo.

La revisión manual del dataset, sobre la tabla y versionada:

  # ver qué hay (ids incluidos)
  cura_pares.py --lista
  cura_pares.py --lista --filtro "brief like '%hoy día%'"

  # fuera pares que no me representan (por id, separados por comas)
  cura_pares.py --quitar a1b2c3d4e5f6a7b8,f0e1d2c3b4a59687

  # reescribir el brief de un par
  cura_pares.py --reescribe a1b2c3d4e5f6a7b8 --brief "Post sobre X. Ángulo: Y."

  # reescribir en lote (una cura = un snapshot): JSONL con {"id", "brief"}
  cura_pares.py --reescribe-lote reescrituras.jsonl

Cada operación crea un snapshot: la cura queda auditable con time travel
(snapshots.py) y cualquier versión puede entrenarse con `entrena-lote`
pasando su snapshot ID.
"""
import argparse


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lista", action="store_true", help="listar pares (id, brief, inicio del post)")
    ap.add_argument("--filtro", help="con --lista: cláusula SQL sobre id/fecha/post/brief/origen")
    ap.add_argument("--quitar", metavar="IDS", help="ids separados por comas: fuera de la tabla")
    ap.add_argument("--reescribe", metavar="ID", help="id del par cuyo brief se reescribe")
    ap.add_argument("--brief", help="el brief nuevo (con --reescribe)")
    ap.add_argument("--reescribe-lote", metavar="JSONL", help="fichero JSONL con {id, brief} por línea")
    args = ap.parse_args()

    if not (args.lista or args.quitar or args.reescribe or args.reescribe_lote):
        ap.error("di qué hacer: --lista, --quitar, --reescribe o --reescribe-lote")
    if args.reescribe and not args.brief:
        ap.error("--reescribe necesita --brief")

    import duckdb
    import pyarrow as pa
    from catalogo import abre

    tabla = abre().load_table("escribe_como_yo.pares")
    filas = tabla.scan().to_arrow()

    if args.lista:
        con = duckdb.connect()
        con.register("pares", filas)
        donde = f"where {args.filtro}" if args.filtro else ""
        print(con.sql(
            f"select id, left(brief, 60) as brief, left(post, 50) as post "
            f"from pares {donde} order by fecha"
        ))
        return

    pares = filas.to_pylist()
    ids = {p["id"] for p in pares}

    if args.quitar:
        fuera = {i.strip() for i in args.quitar.split(",")}
        desconocidos = fuera - ids
        if desconocidos:
            raise SystemExit(f"ids que no existen en la tabla: {', '.join(sorted(desconocidos))}")
        pares = [p for p in pares if p["id"] not in fuera]
        print(f"fuera {len(fuera)} pares", end="")

    if args.reescribe:
        if args.reescribe not in ids:
            raise SystemExit(f"id no encontrado: {args.reescribe}")
        for p in pares:
            if p["id"] == args.reescribe:
                p["brief"] = args.brief
        print(f"brief de {args.reescribe} reescrito", end="")

    if args.reescribe_lote:
        import json

        with open(args.reescribe_lote, encoding="utf-8") as f:
            nuevos = {}
            for linea in f:
                r = json.loads(linea)
                if r["id"] in nuevos:
                    raise SystemExit(f"id repetido en el lote: {r['id']}")
                campos = {c: r[c] for c in ("brief", "post") if c in r}
                if not campos:
                    raise SystemExit(f"la fila de {r['id']} no trae ni brief ni post")
                nuevos[r["id"]] = campos
        desconocidos = set(nuevos) - ids
        if desconocidos:
            raise SystemExit(f"ids que no existen en la tabla: {', '.join(sorted(desconocidos))}")
        for p in pares:
            if p["id"] in nuevos:
                p.update(nuevos[p["id"]])
        print(f"{len(nuevos)} pares reescritos en lote", end="")

    tabla.overwrite(pa.Table.from_pylist(pares, schema=filas.schema))
    print(f" -> quedan {len(pares)} pares, snapshot {tabla.current_snapshot().snapshot_id}")


if __name__ == "__main__":
    main()
