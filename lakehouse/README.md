# lakehouse

Tabla Iceberg del corpus sobre disco local, con PyIceberg y catálogo en
Postgres. Sin S3, sin catálogo REST y sin Spark: la versión mínima que enseña lo
que un lakehouse enseña de verdad — snapshots, time travel y evolución de
esquema.

Por qué una tabla para unos cientos de filas, en
[Arquitectura](../docs/arquitectura.md#por-qué-un-lakehouse-para-unos-cientos-de-filas).

## Las tablas

| Tabla | Qué guarda |
|---|---|
| `escribe_como_yo.pares` | El corpus que se entrena: `{id, fecha, post, brief, origen}` |
| `escribe_como_yo.posts` | Textos sin brief. Auxiliar: para consultarlos y regenerar briefs sin volver al export |

## Las herramientas

```bash
# entorno (una vez)
make venv-lakehouse
set -a && . ./.env && set +a

# ingesta: reemplaza el corpus y crea un snapshot
.venv-lakehouse/bin/python lakehouse/ingesta_pares.py data/interim/pares.jsonl --origen linkedin
#   --anadir  suma sin tocar lo curado (los ids repetidos se ignoran)

# cura: cada operación = un snapshot
.venv-lakehouse/bin/python lakehouse/cura_pares.py --lista --filtro "origen = 'linkedin'"
.venv-lakehouse/bin/python lakehouse/cura_pares.py --quitar <id>,<id>
.venv-lakehouse/bin/python lakehouse/cura_pares.py --reescribe <id> --brief "Post sobre X. Ángulo: Y."
.venv-lakehouse/bin/python lakehouse/cura_pares.py --reescribe-lote reescrituras.jsonl

# historial y time travel
.venv-lakehouse/bin/python lakehouse/snapshots.py
.venv-lakehouse/bin/python lakehouse/snapshots.py --leer <snapshot_id>

# SQL con DuckDB sobre la tabla (o sobre un snapshot pasado)
.venv-lakehouse/bin/python lakehouse/consulta.py --sql "select origen, count(*) from pares group by 1"
.venv-lakehouse/bin/python lakehouse/consulta.py --sql "select * from pares" --jsonl
```

Nada de esto exige entrar a la máquina: los jobs `cura-pares`, `amplia-corpus` y
`exporta-tabla` corren estas mismas órdenes desde CI. Ver [CI](../docs/ci.md).

## Dónde vive

El warehouse (parquet + metadatos de Iceberg) está en `LAKEHOUSE_DIR`; el
catálogo solo guarda punteros. Sin `LAKEHOUSE_CATALOGO`, `catalogo.py` cae a un
SQLite dentro del propio warehouse — suficiente para trabajar solo.

> `LAKEHOUSE_DIR` tiene que ser una ruta **absoluta y estable**: los metadatos
> guardan URIs absolutas y mover el warehouse deja la tabla ilegible. Si el CI
> corre en contenedor, móntalo dentro con la misma ruta que fuera.

## La regla

El lakehouse ingesta **copias**: la fuente de verdad sigue siendo la capa bruto
(el export original en el bucket) hasta que la tabla se lo gane. Lo que la tabla
sí posee en exclusiva es la **cura**: eso no está en ningún otro sitio, y por eso
entra en la copia de seguridad.
