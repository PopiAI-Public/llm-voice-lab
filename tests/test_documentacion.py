"""La documentación como contrato verificable.

No comprueba que lo escrito sea cierto —eso no lo puede hacer un test— pero sí
que lo que cita exista: enlaces, ficheros, órdenes de make y variables de
entorno. Es justo la parte de la documentación que se desfasa sola cuando se
renombra algo, y la que más rabia da encontrar rota al seguir una guía.
"""
import json
import re
import subprocess

import pytest
from conftest import RAIZ

DOCS = (sorted(RAIZ.glob("*.md")) + sorted(RAIZ.glob("docs/*.md"))
        + [RAIZ / "lakehouse" / "README.md",
           RAIZ / "pipelines" / "escribe-como-yo" / "README.md"])

# Rutas que aparecen en la documentación pero que no existen hasta que alguien
# usa el laboratorio: son ejemplos, no referencias.
PREFIJOS_DE_EJEMPLO = ("s3:", "data/interim", "data/dataset", "data/raw", "outputs/",
                       "volumes/", "trabajo/", "raw/")

# Variables del entorno de Docker o de terceros, que no van en el .env del repo.
VARIABLES_AJENAS = {
    "POSTGRES_DB", "RUSTFS_VOLUMES", "RUSTFS_ADDRESS", "PGPASSWORD", "UV_LINK_MODE",
    "HF_HUB_ENABLE_HF_TRANSFER", "RAW_LINKEDIN_DIR", "OLLAMA_HOST", "COMPOSE_PROJECT_NAME",
    "MLFLOW_VERSION", "RUSTFS_VERSION", "OLLAMA_VERSION", "LITELLM_VERSION",
}

RUTA = re.compile(r"`((?:[\w.-]+/)+[\w.-]+\.(?:py|sh|sql|ya?ml|txt|lock|toml|md|csv|jsonl))`")
ENLACE = re.compile(r"\[([^\]]+)\]\(([^)#]+?)(?:#([^)]*))?\)")
VARIABLE = re.compile(r"`([A-Z][A-Z0-9_]{3,})`")


def texto(doc):
    return doc.read_text(encoding="utf-8")


def anclas(doc):
    """Los identificadores que genera un encabezado, como los calcula GitHub."""
    salida = set()
    for titulo in re.findall(r"^#{1,6}\s+(.+?)\s*$", texto(doc), re.M):
        limpio = re.sub(r"`|\*|_", "", titulo).lower()
        salida.add(re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", limpio)).strip("-"))
    return salida


@pytest.mark.parametrize("doc", DOCS, ids=lambda d: str(d.relative_to(RAIZ)))
class TestReferencias:
    def test_los_enlaces_apuntan_a_algo_que_existe(self, doc):
        rotos = [
            destino for _, destino, _ in ENLACE.findall(texto(doc))
            if not destino.startswith(("http", "mailto"))
            and not (doc.parent / destino).exists()
        ]
        assert not rotos, f"enlaces rotos en {doc.name}: {rotos}"

    def test_las_anclas_apuntan_a_una_seccion_real(self, doc):
        # Un enlace a docs/x.md#seccion-que-ya-no-existe no da error en ningún
        # sitio: te deja arriba del documento y a buscarla a mano.
        rotas = []
        for _, destino, ancla in ENLACE.findall(texto(doc)):
            if not ancla or destino.startswith(("http", "mailto")) or not destino.endswith(".md"):
                continue
            objetivo = doc.parent / destino
            if objetivo.exists() and ancla not in anclas(objetivo):
                rotas.append(f"{destino}#{ancla}")
        assert not rotas, f"anclas rotas en {doc.name}: {rotas}"

    def test_los_ficheros_citados_existen(self, doc):
        faltan = [
            r for r in RUTA.findall(texto(doc))
            if not r.startswith(PREFIJOS_DE_EJEMPLO) and not (RAIZ / r).exists()
        ]
        assert not faltan, f"{doc.name} cita ficheros que no existen: {faltan}"

    def test_las_ordenes_de_make_existen(self, doc):
        makefile = (RAIZ / "Makefile").read_text(encoding="utf-8")
        objetivos = set(re.findall(r"^([a-z][\w-]*):", makefile, re.M))
        citadas = {m.group(1) or m.group(2)
                   for m in re.finditer(r"`make ([a-z][\w-]*)`|^\s*make ([a-z][\w-]*)", texto(doc), re.M)}
        assert citadas <= objetivos, (
            f"{doc.name} cita objetivos que no están en el Makefile: {citadas - objetivos}"
        )

    def test_las_variables_de_entorno_estan_declaradas(self, doc):
        env = (RAIZ / ".env.example").read_text(encoding="utf-8")
        declaradas = set(re.findall(r"^([A-Z][A-Z0-9_]+)=", env, re.M))
        sufijos = ("URI", "DIR", "KEY", "HOST", "TOKEN", "USER", "PASSWORD", "PUERTO", "BUCKET",
                   "ENDPOINT", "CATALOGO", "NATIVO", "BASE", "BRIEFS", "OLLAMA", "RELEASE",
                   "SECRET", "REGION", "PYTHON", "ALIVE", "AUTOR", "CONSOLA")
        citadas = {v for v in VARIABLE.findall(texto(doc))
                   if v.split("_")[-1] in sufijos and v not in VARIABLES_AJENAS}
        assert citadas <= declaradas, (
            f"{doc.name} cita variables que no están en .env.example: {citadas - declaradas}"
        )


class TestInventario:
    def test_todos_los_jobs_de_ci_estan_en_las_dos_forjas(self):
        # La paridad entre forjas es una promesa del repo: si se añade un script
        # de CI y solo se conecta a una, deja de ser cierta.
        scripts = {p.stem.replace("_", "-") for p in (RAIZ / "ci").glob("*.sh")} - {"comun"}
        github = {p.stem for p in (RAIZ / ".github" / "workflows").glob("*.yml")}
        ci_gitlab = (RAIZ / ".gitlab-ci.yml").read_text(encoding="utf-8")
        gitlab = set(re.findall(r"^([a-z][\w-]*):\s*$", ci_gitlab, re.M))

        assert scripts <= github, f"jobs sin workflow de GitHub: {scripts - github}"
        assert scripts <= gitlab, f"jobs sin job de GitLab: {scripts - gitlab}"

    def test_la_documentacion_indexada_en_el_readme_existe(self):
        readme = (RAIZ / "README.md").read_text(encoding="utf-8")
        enlazados = {d for _, d, _ in ENLACE.findall(readme) if d.startswith("docs/")}
        en_disco = {f"docs/{p.name}" for p in (RAIZ / "docs").glob("*.md")}
        assert en_disco == enlazados, (
            f"la tabla del README y docs/ no coinciden. Sin enlazar: {en_disco - enlazados}; "
            f"enlazados y ausentes: {enlazados - en_disco}"
        )

    def test_la_configuracion_de_agentes_esta_completa(self):
        # Claude Code lee CLAUDE.md, no AGENTS.md: el puente es el import. Si
        # alguien renombra AGENTS.md, Claude se queda sin las reglas del repo y
        # no lo dice.
        claude = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
        assert "@AGENTS.md" in claude, "CLAUDE.md debe importar AGENTS.md"
        assert (RAIZ / "AGENTS.md").is_file()

    def test_los_permisos_de_claude_son_json_valido(self):
        # Un settings.json malformado no da error: se ignora, y con él los
        # permisos que evitan que un agente lance un entrenamiento de tres horas.
        config = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))
        permisos = config["permissions"]
        assert {"allow", "ask", "deny"} <= set(permisos)
        # lo que no debe pasar desapercibido, pase lo que pase
        assert any("gh workflow run" in r for r in permisos["ask"])
        assert any(".env" in r for r in permisos["deny"])

    def test_las_reglas_por_ruta_declaran_sus_rutas(self):
        # Una regla sin `paths` se carga en todas las sesiones: deja de ser una
        # regla por ruta y pasa a gastar contexto siempre.
        reglas = list((RAIZ / ".claude" / "rules").glob("*.md"))
        assert reglas, "no hay reglas en .claude/rules/"
        for regla in reglas:
            texto_regla = regla.read_text(encoding="utf-8")
            assert texto_regla.startswith("---\n"), f"{regla.name} no tiene frontmatter"
            frontmatter = texto_regla.split("---")[1]
            assert "paths:" in frontmatter, f"{regla.name} no declara `paths`"

    def test_los_scripts_de_ci_son_ejecutables(self):
        modos = subprocess.run(["git", "ls-files", "-s", "ci", "infra"],
                               cwd=RAIZ, capture_output=True, text=True, check=True).stdout
        no_ejecutables = [
            linea.split("\t")[-1] for linea in modos.splitlines()
            if linea.split("\t")[-1].endswith(".sh") and not linea.startswith("100755")
        ]
        assert not no_ejecutables, f"scripts sin permiso de ejecución: {no_ejecutables}"
