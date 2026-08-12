#!/usr/bin/env python3
"""Trata el export de LinkedIn de una orden: zip -> bruto -> posts -> pares.

La capa bruto es un bucket S3 (versionado e inmutable: se niega a pisar un
export de la misma fecha con otro contenido). Con S3_ENDPOINT / S3_ACCESS_KEY /
S3_SECRET_KEY en el entorno (ver .env.example):

  00_prepara_export.py ~/Downloads/export.zip   # sube el zip a s3 y lo trata aquí
  00_prepara_export.py --fecha 2026-08-01       # lo baja de s3 y lo trata aquí

Así el zip cruza máquinas solo vía el bucket: el portátil sube, el servidor
trata (--ingesta remata en la tabla). Sin las variables de S3 cae a un
directorio local (RAW_LINKEDIN_DIR o data/raw/linkedin/) como capa bruto.

Tras el bruto, encadena 01_filtra_posts.py y 02_genera_briefs.py con ficheros
de trabajo por fecha (posts_<fecha>.jsonl, pares_<fecha>.jsonl): cada export
es su propia tanda y el modo reanudable del 02 nunca mezcla exports. El 02
necesita un modelo servido en LLM_HOST; --sin-briefs se para tras el filtrado.
La ingesta usa LAKEHOUSE_PYTHON (por defecto ~/venvs/lakehouse/bin/python).
"""
import argparse
import filecmp
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent

sys.path.insert(0, str(AQUI))
from almacen_s3 import config as config_s3  # noqa: E402
from almacen_s3 import peticion as s3  # noqa: E402

MODELO_BRIEFS = os.environ.get("MODELO_BRIEFS", "qwen3.5:4b")


# --- capa bruto en S3 -------------------------------------------------------

def sha256_fichero(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def clave_bruto(fecha: str) -> str:
    return f"raw/linkedin/{fecha}/export.zip"


def sube_bruto_s3(cfg, zip_path: Path, fecha: str) -> None:
    clave = clave_bruto(fecha)
    local_sha = sha256_fichero(zip_path)
    st, cab, _ = s3(cfg, "HEAD", clave)
    if st == 200:
        if cab.get("x-amz-meta-sha256") == local_sha:
            print(f"bruto: s3://{cfg['bucket']}/{clave} ya tiene este mismo zip")
            return
        sys.exit(
            f"s3://{cfg['bucket']}/{clave} ya existe con otro contenido — la capa "
            f"bruto es inmutable; usa otra --fecha para un export distinto"
        )
    st, cab, cuerpo = s3(
        cfg, "PUT", clave, zip_path.read_bytes(),
        {"content-type": "application/zip", "x-amz-meta-sha256": local_sha,
         "x-amz-meta-nombre": zip_path.name},
    )
    if st != 200:
        sys.exit(f"PUT {clave} devolvió {st}: {cuerpo.decode(errors='replace')[:300]}")
    print(f"bruto: s3://{cfg['bucket']}/{clave} (versión {cab.get('x-amz-version-id', '?')})")


def baja_bruto_s3(cfg, fecha: str, destino_dir: Path) -> Path:
    clave = clave_bruto(fecha)
    st, cab, cuerpo = s3(cfg, "GET", clave)
    if st != 200:
        sys.exit(f"no hay export del {fecha} en s3://{cfg['bucket']}/{clave} (HTTP {st})")
    esperado = cab.get("x-amz-meta-sha256")
    if esperado and hashlib.sha256(cuerpo).hexdigest() != esperado:
        sys.exit(f"descarga corrupta de {clave}: sha256 no coincide con el metadato")
    destino = destino_dir / f"export_{fecha}.zip"
    destino.write_bytes(cuerpo)
    print(f"bruto: s3://{cfg['bucket']}/{clave} -> {destino.relative_to(RAIZ)}")
    return destino


# --- capa bruto en directorio local (sin S3) --------------------------------

def a_bruto_local(zip_path: Path, fecha: str) -> Path:
    base = os.environ.get("RAW_LINKEDIN_DIR")
    bruto = (Path(base) if base else RAIZ / "data" / "raw" / "linkedin") / fecha
    bruto.mkdir(parents=True, exist_ok=True)
    destino = bruto / zip_path.name
    if destino.exists():
        if not filecmp.cmp(zip_path, destino, shallow=False):
            sys.exit(
                f"{destino} ya existe con otro contenido — la capa bruto es "
                f"inmutable; usa otra --fecha para un export distinto"
            )
    else:
        shutil.copy2(zip_path, destino)
    print(f"bruto: {destino}")
    return destino


# --- tratamiento ------------------------------------------------------------

def extrae_shares(zip_local: Path, destino_dir: Path) -> Path:
    with zipfile.ZipFile(zip_local) as z:
        nombres = [n for n in z.namelist() if re.fullmatch(r"Shares[^/]*\.csv", n)]
        if len(nombres) != 1:
            sys.exit(f"esperaba un Shares*.csv en el zip, hay {len(nombres)}: {nombres}")
        return Path(z.extract(nombres[0], destino_dir))


def fecha_del_nombre(zip_path: Path):
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})", zip_path.name)
    if not m:
        return None
    mes, dia, anio = m.groups()
    return f"{anio}-{mes}-{dia}"


def corre(script: str, *args: str) -> None:
    orden = [sys.executable, str(AQUI / script), *args]
    print(f"\n== {' '.join(str(a) for a in orden)}", flush=True)
    subprocess.run(orden, check=True, cwd=RAIZ)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("export_zip", nargs="?", help="zip del export; omítelo para bajarlo de S3 con --fecha")
    ap.add_argument("--fecha", help="fecha del export AAAA-MM-DD (por defecto, la del nombre del zip)")
    ap.add_argument("--modelo", default=MODELO_BRIEFS,
                    help="modelo para el brief inverso (env MODELO_BRIEFS)")
    ap.add_argument("--limite", type=int, help="solo N briefs (para probar)")
    ap.add_argument("--sin-briefs", action="store_true", help="parar tras el filtrado (sin modelo)")
    ap.add_argument("--ingesta", action="store_true", help="ingestar los pares en el lakehouse al acabar")
    args = ap.parse_args()

    cfg = config_s3()
    interim = RAIZ / "data" / "interim"
    interim.mkdir(parents=True, exist_ok=True)

    if args.export_zip:
        zip_local = Path(args.export_zip).expanduser().resolve()
        if not zip_local.is_file():
            sys.exit(f"no existe: {zip_local}")
        fecha = args.fecha or fecha_del_nombre(zip_local)
        if not fecha:
            sys.exit("el nombre del zip no lleva fecha; pásala con --fecha AAAA-MM-DD")
        if cfg:
            sube_bruto_s3(cfg, zip_local, fecha)
            shares = extrae_shares(zip_local, interim)
        else:
            copia = a_bruto_local(zip_local, fecha)
            shares = extrae_shares(copia, copia.parent)
    else:
        if not (cfg and args.fecha):
            sys.exit("sin zip local hacen falta las variables S3_* en el entorno y --fecha para bajarlo")
        fecha = args.fecha
        zip_local = baja_bruto_s3(cfg, fecha, interim)
        shares = extrae_shares(zip_local, interim)

    posts = interim / f"posts_{fecha}.jsonl"
    pares = interim / f"pares_{fecha}.jsonl"

    corre("01_filtra_posts.py", str(shares), str(posts))
    if args.sin_briefs:
        print(f"\nsin briefs: siguiente paso -> 02_genera_briefs.py "
              f"{posts.relative_to(RAIZ)} {pares.relative_to(RAIZ)}")
        return

    extra = ["--limite", str(args.limite)] if args.limite else []
    corre("02_genera_briefs.py", str(posts), str(pares), "--modelo", args.modelo, *extra)

    if args.ingesta:
        python_lake = os.environ.get(
            "LAKEHOUSE_PYTHON", str(Path.home() / "venvs" / "lakehouse" / "bin" / "python")
        )
        orden = [python_lake, str(RAIZ / "lakehouse" / "ingesta_pares.py"),
                 str(pares), "--origen", "linkedin"]
        print(f"\n== {' '.join(orden)}", flush=True)
        subprocess.run(orden, check=True, cwd=RAIZ)
    else:
        print(f"\npares listos: {pares.relative_to(RAIZ)} — ingesta cuando toque:")
        print(f"  $LAKEHOUSE_PYTHON lakehouse/ingesta_pares.py {pares.relative_to(RAIZ)} --origen linkedin")


if __name__ == "__main__":
    main()
