#!/usr/bin/env python3
"""Crea el bucket del laboratorio y le activa el versionado de objetos.

Se lanza una vez, después del primer `up`. El versionado no es un detalle: la
capa bruto (`raw/`) guarda los exports tal cual llegan y jamás se editan — los
errores se corrigen reprocesando. Sin versionado, un PUT con la misma clave
borraría el original y ese dato no se puede regenerar.

Estructura de claves que usa el pipeline:
  raw/<fuente>/<fecha>/export.zip   capa bruto, inmutable
  trabajo/…                         tránsito entre máquinas (corpus, evals)

Uso:  python3 infra/prepara_bucket.py    (con las variables S3_* en el entorno)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "pipelines", "escribe-como-yo"))
from almacen_s3 import exige_config, peticion  # noqa: E402

VERSIONADO = (
    '<VersioningConfiguration xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
    "<Status>Enabled</Status></VersioningConfiguration>"
)


def main():
    cfg = exige_config()
    bucket = cfg["bucket"]

    st, _, cuerpo = peticion(cfg, "PUT", "")
    if st in (200, 409):  # 409 = ya existía, que es un final feliz
        print(f"bucket '{bucket}': {'creado' if st == 200 else 'ya existía'}")
    else:
        sys.exit(f"no pude crear el bucket '{bucket}' (HTTP {st}): "
                 f"{cuerpo.decode(errors='replace')[:300]}")

    st, _, cuerpo = peticion(
        cfg, "PUT", "", VERSIONADO.encode("utf-8"),
        {"content-type": "application/xml"}, consulta={"versioning": ""},
    )
    if st not in (200, 204):
        sys.exit(f"no pude activar el versionado (HTTP {st}): "
                 f"{cuerpo.decode(errors='replace')[:300]}\n"
                 f"Actívalo a mano desde la consola: sin él la capa bruto no es inmutable.")
    print(f"bucket '{bucket}': versionado activado")


if __name__ == "__main__":
    main()
