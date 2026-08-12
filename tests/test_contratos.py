"""Contratos del repo que no son código: ficheros que tienen que estar y reglas
que se olvidan justo cuando importan.
"""
import json
import subprocess

import pytest
from conftest import LAKEHOUSE, PIPELINE, RAIZ, carga

ingesta_pares = carga(LAKEHOUSE / "ingesta_pares.py", "ingesta_pares")
almacen_s3 = carga(PIPELINE / "almacen_s3.py", "almacen_s3")


class TestIdentidadDelPar:
    def test_el_id_depende_del_brief_y_no_solo_del_post(self):
        # dos briefs sobre el mismo post son dos ejemplos legítimos: si el id
        # saliera solo del post, colisionarían en una fila y uno se perdería
        a = ingesta_pares.identifica("mismo post", "brief uno")
        b = ingesta_pares.identifica("mismo post", "brief dos")
        assert a != b

    def test_el_id_es_estable(self):
        assert ingesta_pares.identifica("post", "brief") == ingesta_pares.identifica("post", "brief")


class TestConfiguracionS3:
    def test_sin_variables_no_hay_configuracion(self, monkeypatch):
        for v in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY",
                  "RUSTFS_ENDPOINT", "RUSTFS_ACCESS_KEY", "RUSTFS_SECRET_KEY"):
            monkeypatch.delenv(v, raising=False)
        assert almacen_s3.config() is None

    def test_acepta_el_alias_rustfs(self, monkeypatch):
        for v in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
            monkeypatch.delenv(v, raising=False)
        monkeypatch.setenv("RUSTFS_ENDPOINT", "http://localhost:9000/")
        monkeypatch.setenv("RUSTFS_ACCESS_KEY", "clave")
        monkeypatch.setenv("RUSTFS_SECRET_KEY", "secreto")
        cfg = almacen_s3.config()
        assert cfg["endpoint"] == "http://localhost:9000"   # sin la barra final
        assert cfg["bucket"] == "datasets"


class TestFicherosDelPipeline:
    @pytest.mark.parametrize("nombre", [
        "system_prompt.txt", "briefs_eval.txt", "experimentos/baseline.txt",
    ])
    def test_existen(self, nombre):
        assert (PIPELINE / nombre).is_file()

    def test_los_briefs_de_eval_son_uno_por_linea_y_sin_comentarios(self):
        # 05_evalua.py trata CUALQUIER línea no vacía como un brief: un
        # comentario con # se evaluaría como si fuera uno más
        lineas = (PIPELINE / "briefs_eval.txt").read_text(encoding="utf-8").splitlines()
        utiles = [x for x in lineas if x.strip()]
        assert utiles, "briefs_eval.txt está vacío"
        assert not any(x.lstrip().startswith("#") for x in utiles)

    def test_el_fixture_sintetico_esta_generado(self):
        assert (RAIZ / "data" / "fixtures" / "Shares.csv").is_file()


class TestReglasDelRepo:
    def test_no_hay_datos_reales_versionados(self):
        versionados = subprocess.run(
            ["git", "ls-files", "data"], cwd=RAIZ, capture_output=True, text=True, check=True
        ).stdout.split()
        intrusos = [f for f in versionados if not f.startswith("data/fixtures/")]
        assert not intrusos, f"datos versionados fuera de fixtures: {intrusos}"

    def test_el_fixture_produce_pares_bien_formados(self, tmp_path):
        salida = tmp_path / "posts.jsonl"
        subprocess.run(
            ["python3", str(PIPELINE / "01_filtra_posts.py"),
             str(RAIZ / "data" / "fixtures" / "Shares.csv"), str(salida)],
            cwd=RAIZ, check=True, capture_output=True,
        )
        filas = [json.loads(x) for x in salida.read_text(encoding="utf-8").splitlines()]
        assert filas
        assert all(len(f["post"]) >= 180 for f in filas)
        assert len({f["post"] for f in filas}) == len(filas)   # sin duplicados
