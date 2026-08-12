# AGENTS.md

Instrucciones para agentes de codificación que trabajen en este repositorio.
Claude Code las lee a través de `CLAUDE.md`, que importa este fichero.

## Qué es esto

Laboratorio para afinar un LLM con la voz de una persona: pipeline de datos,
lakehouse Iceberg, entrenamiento QLoRA con trazabilidad en MLflow, evaluación a
ciegas y despliegue a Ollama. Corre en una máquina con una GPU de consumo.

No hay build ni paquete: son scripts que se ejecutan en orden (`00` → `07`).
La documentación completa está en `docs/`.

## Órdenes

```bash
make                 # lista los objetivos disponibles
make calidad         # lo que corre el CI: ruff, pytest, YAML, secretos
make test            # solo los tests
make dataset-fixture # ensaya el pipeline con el export sintético, sin GPU
```

**Antes de dar por terminado un cambio, ejecuta `make calidad`.** No hace falta
GPU, ni infraestructura, ni datos reales.

## Lo que NO debes hacer sin que te lo pidan

- **Lanzar jobs de CI** (`gh workflow run`, `glab ci run`): entrenan durante
  horas en una GPU compartida y algunos escriben en la tabla del corpus.
- **`docker compose down -v`** ni borrar `volumes/`: se lleva por delante los
  runs de MLflow y el catálogo del lakehouse.
- **Tocar `data/`, `outputs/` o `.env`**: contienen material personal y
  credenciales. `data/fixtures/` sí es del repo.
- **Ejecutar `ruff --fix` a ciegas** (ver abajo).
- **Regenerar los lockfiles**: son parte de la reproducibilidad de cada
  entrenamiento, no un detalle de instalación.

## Reglas del repo

- **Datos**: `data/` y `outputs/` nunca se commitean, salvo `data/fixtures/`. Se
  versiona el dato que es parte del código (fixtures, esquemas, sets de
  evaluación); se ignora el que es producto del sistema o de la vida del
  usuario.
- **Trazabilidad**: todo entrenamiento registra en MLflow la versión del dataset
  (snapshot de la tabla + parámetros del split). Un run sin versión de dataset
  no cuenta como hecho.
- **La entrada es sintética, la salida no**: el brief puede generarlo un LLM; el
  texto de destino es siempre de la persona. Nunca generes textos de destino
  sintéticos, ni briefs de evaluación con un modelo.
- **Sin framework prematuro**: `core/` está vacío a propósito hasta que exista
  un segundo pipeline.
- **CI**: la lógica vive en `ci/*.sh`; los YAML de GitHub y GitLab solo mapean
  inputs a variables de entorno. Añadir un job son tres ficheros, no uno.
- **Configuración por entorno**: nada de hosts, rutas ni nombres incrustados en
  el código. Variable con default sensato, documentada en `.env.example`.

## Trampas que ya han mordido

Están todas explicadas en `docs/decisiones.md`. Las que afectan a quien edita
código:

1. **`unsloth` se importa antes que transformers y trl** en `04_entrena.py`: los
   parchea al importarse. El bloque lleva `noqa: I001` — no lo quites.
2. **`ruff --fix` ha roto cosas dos veces, en silencio**: reordenó ese import y
   convirtió `datetime.timezone.utc` en `datetime.UTC`, que es de Python 3.11 y
   revienta bajo el `python3` del sistema. Revisa siempre su diff.
3. **La fase de dataset corre con el `python3` del sistema, no con un venv**:
   `00`, `01x`, `02` y `almacen_s3.py` tienen que funcionar en **Python 3.9** y
   solo con la librería estándar. Por eso `target-version = "py39"`.
4. **El split del dataset se reparte por texto, no por par**: repartir por par
   mete el mismo texto a los dos lados y falsea la `val_loss`.
5. **El GGUF no lleva chat template**: sin `TEMPLATE` en el Modelfile, Ollama
   descarta el system y sirve el brief pelado. Nada en los logs lo delata.

## Cómo verificar un cambio sin GPU ni infraestructura

Casi todo se puede comprobar en local:

| Cambio | Cómo comprobarlo |
|---|---|
| Filtros del pipeline | `make test` — hay tests de sus funciones puras |
| Cualquier script | `make calidad` |
| El pipeline de datos entero | `make dataset-fixture` (usa el export sintético) |
| Un job de CI | Ejecuta su script: `FECHA=... ./ci/trata_export.sh` falla pronto y con nombre si falta algo del entorno |
| El compose | `docker compose -f infra/docker-compose.yml --env-file .env config` |
| La documentación | `make test` valida enlaces, anclas, rutas, órdenes y variables citadas |

Lo que **no** se puede verificar en local: que el entrenamiento converja, que la
GPU esté bien enganchada y que el modelo servido responda. Eso pide la máquina
con tarjeta, y lo decide una persona leyendo la evaluación.

## Estilo

Español en nombres, comentarios y documentación; los identificadores de
librerías, en su idioma original. Los comentarios explican **el porqué**, no el
qué: si el código no es lo obvio, di por qué no lo es. Los docstrings de
cabecera de cada script son parte de la documentación y se mantienen al día.

Si tu cambio introduce una decisión que sorprendería a alguien dentro de seis
meses, escríbela en `docs/decisiones.md`.
