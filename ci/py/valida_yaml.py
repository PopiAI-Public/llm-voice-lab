#!/usr/bin/env python3
"""Comprueba que los ficheros de CI son YAML válido.

No valida el esquema de cada forja (eso lo dirá ella), pero sí evita el error
que más veces cuesta un push: una indentación mal puesta en un workflow que
solo se descubre al lanzarlo.

Uso: valida_yaml.py <fichero.yml> [...]
"""
import sys

import yaml


def main():
    if len(sys.argv) < 2:
        raise SystemExit(f"uso: {sys.argv[0]} <fichero.yml> [...]")
    fallos = 0
    for ruta in sys.argv[1:]:
        try:
            with open(ruta, encoding="utf-8") as f:
                yaml.safe_load(f)
            print(f"  ok  {ruta}")
        except (OSError, yaml.YAMLError) as e:
            print(f"  FALLO  {ruta}: {e}")
            fallos += 1
    if fallos:
        raise SystemExit(f"{fallos} ficheros de CI con problemas")


if __name__ == "__main__":
    main()
