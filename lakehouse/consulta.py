#!/usr/bin/env python3
"""SQL sobre una tabla del lakehouse con DuckDB (--tabla pares|posts).

PyIceberg lee la tabla (la versión actual o un snapshot concreto con --snapshot)
y DuckDB ejecuta el SQL sobre ella como una vista con el nombre de la tabla.
Sin servicios: dos librerías y un directorio.
"""
import argparse


def consulta_defecto(tabla: str) -> str:
    return f"""
select origen,
       count(*)                 as filas,
       round(avg(length(post))) as long_media,
       min(fecha)               as desde,
       max(fecha)               as hasta
from {tabla}
group by origen
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tabla", default="pares", choices=["pares", "posts"])
    ap.add_argument("--sql", help="consulta sobre la vista con el nombre de la tabla")
    ap.add_argument("--snapshot", type=int, help="leer esa versión del corpus (time travel)")
    ap.add_argument("--jsonl", action="store_true", help="salida JSONL completa (el print tabular trunca)")
    args = ap.parse_args()

    import duckdb
    from catalogo import abre

    tabla = abre().load_table(f"escribe_como_yo.{args.tabla}")
    filas = tabla.scan(snapshot_id=args.snapshot).to_arrow() if args.snapshot else tabla.scan().to_arrow()

    con = duckdb.connect()
    con.register(args.tabla, filas)
    resultado = con.sql(args.sql or consulta_defecto(args.tabla))
    if args.jsonl:
        import json

        columnas = resultado.columns
        for fila in resultado.fetchall():
            print(json.dumps(dict(zip(columnas, fila, strict=True)), ensure_ascii=False, default=str))
    else:
        print(resultado)


if __name__ == "__main__":
    main()
