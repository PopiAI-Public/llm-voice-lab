"""Apertura del catálogo del lakehouse.

Con LAKEHOUSE_CATALOGO definido (la URI del Postgres del stack; ver
.env.example) usa ese catálogo — escritores concurrentes de verdad. Sin él,
cae al SQLite del warehouse: suficiente para trabajo local de una persona.
Los datos (parquet + metadatos Iceberg) viven en LAKEHOUSE_DIR en ambos casos;
el catálogo solo guarda punteros.

LAKEHOUSE_DIR debe ser una ruta ABSOLUTA y estable: los metadatos de Iceberg
guardan URIs absolutas, así que mover el warehouse de sitio rompe la tabla. El
valor por defecto (data/lakehouse dentro del repo) vale para probar en local;
en el servidor se fija a la ruta del volumen y se monta ahí en todas partes.
"""
import os

from pyiceberg.catalog.sql import SqlCatalog

POR_DEFECTO = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "lakehouse")
)


def abre() -> SqlCatalog:
    warehouse = os.path.abspath(os.environ.get("LAKEHOUSE_DIR", POR_DEFECTO))
    os.makedirs(warehouse, exist_ok=True)
    uri = os.environ.get("LAKEHOUSE_CATALOGO", f"sqlite:///{warehouse}/catalogo.db")
    return SqlCatalog("lakehouse", uri=uri, warehouse=f"file://{warehouse}")
