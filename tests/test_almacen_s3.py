"""El cliente S3: la firma y la compatibilidad de versión de Python.

Estos tests existen por un fallo concreto: `ruff --fix` "modernizó"
`datetime.timezone.utc` a `datetime.UTC` (que es de Python 3.11) y el cliente
dejó de arrancar bajo el `python3` del sistema, que en muchas máquinas es un
3.9. Los scripts de la fase de dataset se ejecutan con ese intérprete, no con
el venv, así que ahí no hay red de seguridad salvo esta.
"""
import ast
import http.server
import re
import threading
from pathlib import Path

import pytest
from conftest import PIPELINE, RAIZ, carga

almacen_s3 = carga(PIPELINE / "almacen_s3.py", "almacen_s3_test")


class Manejador(http.server.BaseHTTPRequestHandler):
    """Servidor de un solo uso que guarda lo que recibe y responde 200."""

    recibido = {}

    def _responde(self):
        Manejador.recibido = {
            "metodo": self.command,
            "ruta": self.path,
            "cabeceras": {k.lower(): v for k, v in self.headers.items()},
        }
        cuerpo = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("x-amz-version-id", "v1")
        self.end_headers()
        self.wfile.write(cuerpo)

    do_GET = do_PUT = do_HEAD = _responde

    def log_message(self, *args):
        pass


@pytest.fixture
def servidor():
    httpd = http.server.HTTPServer(("127.0.0.1", 0), Manejador)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def cfg(servidor):
    return {"endpoint": servidor, "access": "clave", "secret": "secreto",
            "bucket": "datasets", "region": "us-east-1"}


class TestFirma:
    def test_firma_una_peticion_completa(self, cfg):
        # Ejercita todo el camino: fecha, hash del cuerpo y cabecera de firma.
        # Si algo del módulo no existe en esta versión de Python, revienta aquí.
        estado, cabeceras, cuerpo = almacen_s3.peticion(cfg, "PUT", "trabajo/x.jsonl", b"contenido")
        assert estado == 200
        assert cabeceras["x-amz-version-id"] == "v1"
        assert cuerpo == b'{"ok":true}'

        enviado = Manejador.recibido["cabeceras"]
        assert re.match(
            r"AWS4-HMAC-SHA256 Credential=clave/\d{8}/us-east-1/s3/aws4_request, "
            r"SignedHeaders=[a-z0-9;-]+, Signature=[0-9a-f]{64}$",
            enviado["authorization"],
        )
        # el hash del cuerpo va firmado y también como cabecera
        assert len(enviado["x-amz-content-sha256"]) == 64

    def test_la_consulta_entra_en_la_url(self, cfg):
        almacen_s3.peticion(cfg, "PUT", "", b"<xml/>", consulta={"versioning": ""})
        assert Manejador.recibido["ruta"].endswith("?versioning=")

    def test_la_region_viaja_en_el_ambito_de_la_firma(self, cfg):
        cfg["region"] = "eu-west-1"
        almacen_s3.peticion(cfg, "GET", "trabajo/x.jsonl")
        assert "/eu-west-1/s3/aws4_request" in Manejador.recibido["cabeceras"]["authorization"]


class TestCompatibilidadDePython:
    def test_ruff_apunta_a_la_version_del_python_del_sistema(self):
        # Contrato, no estilo: con un target alto, `ruff --fix` reescribe la
        # fase de dataset a sintaxis que el intérprete del sistema no entiende.
        # Leído con una expresión regular a propósito: tomllib es de 3.11 y
        # estos tests también deberían poder correr en un intérprete viejo.
        config = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
        assert re.search(r'^target-version\s*=\s*"py39"', config, re.M), (
            "pyproject.toml debe fijar target-version = \"py39\""
        )

    @pytest.mark.parametrize("script", [
        "almacen_s3.py", "00_prepara_export.py", "01_filtra_posts.py",
        "01b_filtra_comentarios.py", "01c_filtra_mensajes.py",
        "01d_trocea_articulos.py", "02_genera_briefs.py",
    ])
    def test_la_fase_de_dataset_no_usa_alias_de_python_reciente(self, script):
        # Sobre el AST y no sobre el texto: en el texto cuentan los comentarios,
        # y este fichero necesita nombrar los alias para explicarlos.
        # No es un análisis de compatibilidad completo — es la valla justo en
        # los sitios donde ya se cayó alguien.
        prohibidos = {"UTC": "3.11 (usa datetime.timezone.utc)",
                      "batched": "3.12"}
        modulos = {"tomllib": "3.11"}

        arbol = ast.parse(Path(PIPELINE / script).read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Attribute) and nodo.attr in prohibidos:
                pytest.fail(f"{script}: .{nodo.attr} es de Python {prohibidos[nodo.attr]}; "
                            f"aquí corre el python3 del sistema")
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    assert alias.name.split(".")[0] not in modulos, (
                        f"{script}: {alias.name} es de Python {modulos.get(alias.name)}"
                    )
            if isinstance(nodo, ast.ImportFrom) and (nodo.module or "").split(".")[0] in modulos:
                pytest.fail(f"{script}: {nodo.module} es de Python {modulos[nodo.module]}")
