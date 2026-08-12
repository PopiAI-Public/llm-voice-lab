"""Carga de los scripts del pipeline como módulos.

Los scripts se llaman 01_filtra_posts.py y compañía —el orden importa más que
la importabilidad— así que no se pueden importar con `import`. Se cargan por
ruta, que para probar sus funciones puras es suficiente.
"""
import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PIPELINE = RAIZ / "pipelines" / "escribe-como-yo"
LAKEHOUSE = RAIZ / "lakehouse"


def carga(ruta: Path, nombre: str):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo
