#!/usr/bin/env python3
"""Cliente S3 mínimo (SigV4 sobre stdlib) para la capa bruto y el tránsito.

Un PUT, un HEAD y un GET de objeto es todo lo que este pipeline necesita del
almacén: no hay razón para arrastrar boto3 ni la AWS CLI a la fase de dataset,
que por lo demás va con la librería estándar.

Vale contra cualquier almacén compatible con S3 (RustFS, MinIO, AWS…). La
configuración sale del entorno, con S3_* como nombre canónico y RUSTFS_* como
alias para quien ya tenga ese entorno montado:

    S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY   (obligatorias)
    S3_BUCKET     nombre del bucket (por defecto: datasets)
    S3_REGION     región que se firma (por defecto: us-east-1)

Sin esas variables, config() devuelve None y quien llama decide qué hacer
(el 00 cae a un directorio local como capa bruto).

También sirve de orden suelta, que es como lo usa el CI:

    python almacen_s3.py get trabajo/pares.jsonl pares.jsonl
    python almacen_s3.py put trabajo/eval.jsonl eval.jsonl
"""
import datetime
import hashlib
import hmac
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def _env(*nombres, defecto=None):
    for n in nombres:
        v = os.environ.get(n)
        if v:
            return v
    return defecto


def config():
    """Configuración del almacén desde el entorno, o None si no está puesta."""
    endpoint = _env("S3_ENDPOINT", "RUSTFS_ENDPOINT")
    access = _env("S3_ACCESS_KEY", "RUSTFS_ACCESS_KEY")
    secret = _env("S3_SECRET_KEY", "RUSTFS_SECRET_KEY")
    if not (endpoint and access and secret):
        return None
    return {
        "endpoint": endpoint.rstrip("/"),
        "access": access,
        "secret": secret,
        "bucket": _env("S3_BUCKET", "RUSTFS_BUCKET", defecto="datasets"),
        "region": _env("S3_REGION", "RUSTFS_REGION", defecto="us-east-1"),
    }


def peticion(cfg, metodo, clave, cuerpo=b"", extra=None, consulta=None):
    """Petición SigV4 a <endpoint>/<bucket>/<clave>. Devuelve (status, headers, body).

    `consulta` es el diccionario de parámetros de la URL (p. ej. {"versioning": ""}),
    que entra en la firma: si no se firma igual que se envía, el almacén
    responde 403 sin decir por qué.
    """
    url = f"{cfg['endpoint']}/{cfg['bucket']}/{clave}"
    query = ""
    if consulta:
        query = "&".join(
            f"{urllib.parse.quote(k, safe='')}={urllib.parse.quote(v, safe='')}"
            for k, v in sorted(consulta.items())
        )
        url = f"{url}?{query}"
    u = urllib.parse.urlparse(url)
    # timezone.utc y no datetime.UTC: este módulo lo ejecuta el python3 del
    # sistema, que en muchas máquinas sigue siendo un 3.9. El alias corto es de
    # 3.11 en adelante.
    ahora = datetime.datetime.now(datetime.timezone.utc)
    amz_date, fecha = ahora.strftime("%Y%m%dT%H%M%SZ"), ahora.strftime("%Y%m%d")
    payload_sha = hashlib.sha256(cuerpo).hexdigest()
    region = cfg.get("region", "us-east-1")

    headers = {k.lower(): v for k, v in (extra or {}).items()}
    headers.update({"host": u.netloc, "x-amz-date": amz_date, "x-amz-content-sha256": payload_sha})

    firmadas = sorted(headers)
    canonical = "\n".join(
        [
            metodo,
            urllib.parse.quote(u.path),
            query,
            "".join(f"{h}:{headers[h].strip()}\n" for h in firmadas),
            ";".join(firmadas),
            payload_sha,
        ]
    )
    ambito = f"{fecha}/{region}/s3/aws4_request"
    a_firmar = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, ambito, hashlib.sha256(canonical.encode()).hexdigest()]
    )
    clave_firma = f"AWS4{cfg['secret']}".encode()
    for parte in (fecha, region, "s3", "aws4_request"):
        clave_firma = hmac.new(clave_firma, parte.encode(), hashlib.sha256).digest()
    firma = hmac.new(clave_firma, a_firmar.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={cfg['access']}/{ambito}, "
        f"SignedHeaders={';'.join(firmadas)}, Signature={firma}"
    )

    req = urllib.request.Request(url, data=cuerpo if cuerpo else None, headers=headers, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def exige_config():
    cfg = config()
    if not cfg:
        sys.exit("faltan S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY en el entorno")
    return cfg


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("get", "put"):
        sys.exit(f"uso: {sys.argv[0]} get|put <clave> <fichero>")
    accion, clave, fichero = sys.argv[1], sys.argv[2], sys.argv[3]
    cfg = exige_config()

    if accion == "get":
        st, _, cuerpo = peticion(cfg, "GET", clave)
        if st != 200:
            sys.exit(f"GET {clave} devolvió {st}: {cuerpo.decode(errors='replace')[:300]}")
        with open(fichero, "wb") as f:
            f.write(cuerpo)
        print(f"s3://{cfg['bucket']}/{clave} -> {fichero} ({len(cuerpo)} bytes)")
    else:
        with open(fichero, "rb") as f:
            datos = f.read()
        st, cab, resp = peticion(cfg, "PUT", clave, datos)
        if st != 200:
            sys.exit(f"PUT {clave} devolvió {st}: {resp.decode(errors='replace')[:300]}")
        print(f"{fichero} -> s3://{cfg['bucket']}/{clave} (versión {cab.get('x-amz-version-id', '?')})")


if __name__ == "__main__":
    main()
