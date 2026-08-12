#!/usr/bin/env python3
"""Rastro de secretos y de datos que no deben acabar en el repo.

Este repo se llena de material personal en cuanto se usa: el export, el system
prompt con tu biografía, los briefs de eval. El .gitignore cubre los
directorios, pero no evita que una clave se cuele en un script o que alguien
commitee data/dataset/ con un `git add -f`. Esto sí.

No pretende ser un escáner serio de secretos: es la valla que atrapa lo que ya
ha pasado alguna vez.
"""
import re
import subprocess
import sys

PATRONES = [
    (r"AKIA[0-9A-Z]{16}", "clave de acceso de AWS"),
    (r"hf_[A-Za-z0-9]{30,}", "token de Hugging Face"),
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "token de GitHub"),
    (r"glpat-[A-Za-z0-9_-]{20,}", "token de GitLab"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "clave privada"),
    (r"(?i)\b(password|passwd|secret[_-]?key|access[_-]?key)\s*[=:]\s*[\"']?[^\s\"'{$#]{8,}",
     "credencial en claro"),
]

# Rutas que no deben estar versionadas ni aunque alguien fuerce el add.
PROHIBIDAS = re.compile(
    r"^(data/(?!fixtures/)|outputs/|\.env$|.*\.gguf$|.*\.safetensors$)"
)

# Ficheros que hablan de credenciales por oficio: aquí las coincidencias son
# nombres de variables, no valores.
EXENTOS = {"ci/py/busca_secretos.py", ".env.example", "docs/infraestructura.md", "docs/ci.md"}


def versionados():
    salida = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout
    return [linea for linea in salida.splitlines() if linea]


def main():
    problemas = []

    for ruta in versionados():
        if PROHIBIDAS.match(ruta):
            problemas.append(f"{ruta}: versionado y no debería (mira el .gitignore)")
        if ruta in EXENTOS:
            continue
        try:
            with open(ruta, encoding="utf-8") as f:
                contenido = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        for patron, que in PATRONES:
            for m in re.finditer(patron, contenido):
                linea = contenido[: m.start()].count("\n") + 1
                problemas.append(f"{ruta}:{linea}: posible {que}")

    if problemas:
        print("\n".join(f"  {p}" for p in problemas))
        sys.exit(f"{len(problemas)} problemas: revísalos antes de publicar")
    print("  sin rastro de secretos ni de datos que no toquen")


if __name__ == "__main__":
    main()
