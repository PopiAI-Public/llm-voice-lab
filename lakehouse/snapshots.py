#!/usr/bin/env python3
"""Historial y time travel de una tabla del lakehouse (--tabla pares|posts).

Sin argumentos lista los snapshots (qué operación, cuántas filas, cuándo).
Con --leer <snapshot_id> cuenta las filas de ESA versión del corpus — la
pregunta que un directorio de JSONLs no puede responder y una tabla Iceberg sí.
"""
import argparse
import datetime


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tabla", default="pares", choices=["pares", "posts"])
    ap.add_argument("--leer", type=int, metavar="SNAPSHOT_ID",
                    help="leer esa versión del corpus y resumirla")
    args = ap.parse_args()

    from catalogo import abre

    tabla = abre().load_table(f"escribe_como_yo.{args.tabla}")

    actual = tabla.current_snapshot()
    vistos = set()
    for s in tabla.snapshots():
        if s.snapshot_id in vistos:
            continue
        vistos.add(s.snapshot_id)
        cuando = datetime.datetime.fromtimestamp(s.timestamp_ms / 1000).isoformat(" ", "seconds")
        marca = " <- actual" if actual and s.snapshot_id == actual.snapshot_id else ""
        operacion, filas = "?", "?"
        if s.summary:
            operacion = s.summary.operation.value
            try:
                filas = s.summary["total-records"]
            except KeyError:
                pass
        print(f"{s.snapshot_id}  {cuando}  {operacion}  {filas} filas{marca}")

    if args.leer:
        filas = tabla.scan(snapshot_id=args.leer).to_arrow()
        origenes = filas.column("origen").to_pylist()
        print(f"\nsnapshot {args.leer}: {filas.num_rows} posts "
              f"({', '.join(sorted(set(origenes)))})")


if __name__ == "__main__":
    main()
