# CI

El día a día no entra por ssh a la máquina del laboratorio: todo son jobs.

## Una lógica, dos forjas

La lógica vive en `ci/*.sh`. Los YAML de GitHub Actions y de GitLab solo
traducen sus inputs a variables de entorno y llaman al script. Eso permite tener
los dos CI en paridad sin duplicar nada, y de paso probar cualquier job en local
ejecutando su script a mano.

```
.github/workflows/evalua.yml ──┐
                               ├──► ci/evalua.sh ──► 05_evalua.py
.gitlab-ci.yml (job evalua) ───┘
```

## El repertorio

| Job | Qué hace | Runner |
|---|---|---|
| `calidad` | Lint, tests, sintaxis de los YAML, rastro de secretos | cualquiera |
| `trata-export` | Export del bucket → filtrado → briefs → tabla | lakehouse |
| `cura-pares` | Una operación de cura = un snapshot | lakehouse (escritura) |
| `amplia-corpus` | Suma pares sin tocar lo curado | lakehouse (escritura) |
| `exporta-tabla` | Vuelca la tabla al bucket como JSONL | lakehouse (lectura) |
| `entrena-lote` | Materializa el dataset desde un snapshot y entrena | GPU |
| `evalua` | Eval a ciegas de un run | GPU |
| `diagnostico` | Normas del LoRA y generación de control | GPU |
| `exporta-gguf` | GGUF + Modelfile del run promocionado | GPU |
| `publica-hf` | Adaptador → Hugging Face con trazabilidad | GPU |

`calidad` es el único que corre solo, en cada push. Todos los demás son
manuales: los lanza una persona que sabe qué está haciendo.

## Lanzarlos

**GitHub**: cada job es un workflow con `workflow_dispatch`.

```bash
gh workflow run trata-export  -f fecha=2026-08-01
gh workflow run entrena-lote  -f snapshot=<id>
gh workflow run evalua        -f run=<run_id>
gh workflow run exporta-gguf  -f run=<run_id> -f via=adaptador
```

**GitLab**: un solo pipeline con variables. En *Build → Pipelines → Run
pipeline* salen como formulario (las variables llevan `description`, y las de
opciones cerradas salen como desplegable). Se rellenan las que toquen y se lanza
manualmente el job correspondiente.

```bash
glab ci run --variables RUN:<run_id>       # y luego se dispara el job manual
```

## Requisitos del runner

Los jobs esperan las variables **en el entorno del runner**, no como secrets de
la forja. Es deliberado: las credenciales del almacén y la URI del catálogo dan
acceso a tu corpus, y no tienen por qué pasar por un servicio externo. En
GitHub, la forma habitual es un runner self-hosted con un fichero de entorno; en
GitLab, variables definidas a nivel de runner.

| Variable | La necesitan |
|---|---|
| `MLFLOW_TRACKING_URI` | entrena, evalúa, diagnostica, exporta, publica |
| `MLFLOW_ARTIFACTS_DIR` | exporta-gguf (escritura) |
| `LAKEHOUSE_DIR`, `LAKEHOUSE_CATALOGO` | todos los que tocan la tabla |
| `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | los que bajan o suben al bucket |
| `LLM_HOST` | trata-export (los briefs) |
| `OLLAMA_NATIVO` | los que necesitan la GPU libre |
| `HF_TOKEN` | publica-hf |
| `MODELO_*` | los que cargan o exportan modelos |

Además:

- **GPU visible** en los jobs de entrenamiento. Si el runner va en contenedor,
  eso significa el [NVIDIA Container Toolkit](requisitos.md#gpu-driver-y-toolkit-de-nvidia)
  instalado y el runtime de Docker configurado en el host.
- **El warehouse montado en la misma ruta que en el host**. Los metadatos de
  Iceberg guardan URIs absolutas: si dentro del contenedor está en otra ruta, la
  tabla no se abre. En `entrena-lote` y `exporta-tabla` basta con solo lectura;
  `trata-export`, `cura-pares` y `amplia-corpus` necesitan escritura porque
  crean snapshots.
- **El artifact store de MLflow montado** en `exporta-gguf`, que escribe gigas
  directos a disco.

Cada script comprueba lo suyo al empezar y falla con el nombre de lo que falta.
Es a propósito: descubrir que faltaba una variable veinte minutos después,
mientras se instalaba torch, es tiempo tirado.

## Serialización

El runner es uno y estos jobs mueven gigas: si dos coinciden, el kernel mata al
que esté descargando (`exit 137`). Por eso los jobs de GPU comparten cola:

- GitHub: `concurrency: group: runner-gpu`.
- GitLab: `resource_group: runner-gpu`.

## Los entornos

Cada job crea su venv desde el lockfile que le toca, con `uv` (se instala solo
si no está). Las órdenes usan `--python-preference only-managed` y no
`--managed-python`: significan lo mismo, pero el segundo no existe antes de
`uv 0.6` y hace fallar el job con un mensaje de uso poco claro.

- `.venv-lakehouse` — pyiceberg y duckdb. Ligero.
- `.venv` — unsloth, trl, torch. Pesa gigas; solo donde hace falta.
- `.venv-publica` — mlflow y huggingface_hub. Sin lockfile a propósito: este
  paso no afecta a la reproducibilidad de ningún run.

Los lockfiles se regeneran con `uv pip freeze` **tras un cambio deliberado**, y
cada run registra las versiones que usó de verdad.

## El job de calidad

`ci/calidad.sh` es lo que puedes ejecutar en local antes de un push
(`make calidad`):

1. `ruff` sobre todo el repo.
2. `pytest` sobre `tests/`: las funciones puras del filtrado, la firma SigV4 del
   cliente S3 contra un servidor local, y los contratos del repo (que no haya
   datos versionados fuera de fixtures, que los briefs de eval estén bien
   formados, que la fase de dataset siga siendo compatible con el `python3` del
   sistema…).
3. Sintaxis de los YAML de las dos forjas.
4. `shellcheck` sobre `ci/*.sh`, si está instalado.
5. Rastro de secretos y de datos personales sobre lo que git tiene versionado.

Ese último paso merece una nota: no es un escáner serio de secretos, es la valla
que atrapa lo que ya ha pasado alguna vez — una clave pegada en un script, un
`git add -f data/` con el corpus real dentro.
