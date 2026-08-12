# Arquitectura

## La idea en una frase

Un modelo generalista ya sabe escribir; lo que no sabe es escribir **como tú**.
Un LoRA pequeño entrenado con unos cientos de textos tuyos le enseña el registro
—el ritmo, los giros, dónde pones el matiz— sin tocar el conocimiento del base.

De ahí sale la regla que gobierna todo el diseño:

> **La entrada es sintética, la salida no.**

El brief se lo puede inventar un LLM (de hecho se lo inventa: es "brief
inverso", generado a partir del texto ya escrito). El texto de destino tiene que
ser tuyo, palabra por palabra. Generar textos sintéticos enseñaría la voz del
generador justo donde se mide la tuya, y dejaría la evaluación sin significado.

## Las cuatro capas del dato

| Capa | Dónde vive | Qué es |
|---|---|---|
| **Bruto** | `s3://<bucket>/raw/<fuente>/<fecha>/export.zip` | El export tal cual llegó. Inmutable y versionado: los errores se corrigen reprocesando, jamás editando |
| **Trabajo** | `data/interim/` | Posts y pares recién generados. Desechable: se regenera del bruto |
| **Versionado** | tabla `escribe_como_yo.pares` | El corpus curado. Cada operación = un snapshot, y el snapshot es la versión del dataset |
| **Materialización** | `data/dataset/` | `train.jsonl` / `val.jsonl` + `version.json`. Regenerables bit a bit desde el snapshot |

La regla que las ordena: **lo regenerable es desechable; lo no regenerable es
sagrado**. Solo la capa bruto y la tabla son irreemplazables. Todo lo demás se
puede borrar sin perder nada.

## El flujo

```mermaid
flowchart LR
    Z[export zip] -->|00, desde el portátil| B[(capa bruto<br/>S3 versionado)]
    B -->|trata-export| T[(tabla pares<br/>un snapshot por operación)]
    T -->|exporta-tabla| R[revisión fuera de la máquina]
    R -->|cura-pares| T
    T -->|entrena-lote| M[MLflow: run + adaptador]
    M -->|evalua| V{¿gana en voz?}
    V -->|no| R
    V -->|sí| G[exporta-gguf + publica-hf]
    G --> O[Ollama / Hugging Face]
```

El bucle importante es el de arriba: **cura → entrena → evalúa → cura**. Con un
corpus pequeño, casi todas las mejoras vienen del dataset y casi ninguna de los
hiperparámetros.

## Los scripts, uno por paso

| Script | Entrada | Salida |
|---|---|---|
| `00_prepara_export.py` | zip del export | capa bruto + encadena 01 y 02 |
| `01_filtra_posts.py` | `Shares.csv` | posts filtrados y deduplicados |
| `01b_filtra_comentarios.py` | `Comments.csv` | comentarios que son escritura, no cortesía |
| `01c_filtra_mensajes.py` | `messages.csv` | pares (mensaje recibido → respuesta tuya) |
| `01d_trocea_articulos.py` | `Articles/` del zip | pasajes de artículo del tamaño de un post |
| `02_genera_briefs.py` | textos | pares `{brief, post}` con el brief inverso |
| `03_monta_dataset.py` | snapshot de la tabla | `train.jsonl`, `val.jsonl`, `version.json` |
| `04_entrena.py` | dataset materializado | adaptador LoRA + run en MLflow |
| `05_evalua.py` | briefs + adaptador | `eval.jsonl` con base y afinado lado a lado |
| `06_exporta.py` | adaptador | GGUF fusionado + Modelfile |
| `06b_exporta_adaptador.py` | adaptador | GGUF del adaptador solo (o fusión con mmap) |
| `07_lote.py` | fichero de experimentos | una tanda de runs en secuencia |
| `diag_adaptador.py` | run de MLflow | normas del LoRA y generación de control |

La numeración es el orden, y es deliberada: los pasos se ejecutan a mano, se
inspeccionan sus salidas y se decide si seguir. No hay orquestador porque el
paso más importante —la cura— es humano.

## Por qué un lakehouse para unos cientos de filas

Por el contrato de trazabilidad, no por el volumen. Con ficheros JSONL, la
pregunta "¿qué corpus produjo el modelo bueno?" se responde con un sha256 y una
esperanza. Con una tabla Iceberg se responde con un `snapshot_id` que además se
puede **leer**: reconstruyes el dataset exacto de cualquier momento pasado y
vuelves a entrenar sobre él.

Y la cura —quitar un par, reescribir un brief— deja de ser una edición
destructiva de un fichero para convertirse en una operación versionada con
historial.

Es Iceberg sin S3, sin catálogo REST y sin Spark: PyIceberg sobre disco local y
un catálogo en Postgres. La versión mínima que enseña lo que un lakehouse enseña
de verdad: snapshots, time travel y evolución de esquema.

## Dónde corre cada cosa

| Pieza | Dónde | Por qué |
|---|---|---|
| Subir el export | Portátil | El zip cruza máquinas por el bucket, no por scp |
| Filtrar y generar briefs | CI, en la máquina del laboratorio | Necesita el modelo local |
| Cura | CI, lanzada desde donde sea | Una operación por ejecución, cada una con su snapshot |
| Entrenar y evaluar | CI, con GPU | Una GPU, una cola |
| Leer el corpus | Portátil | Se baja del bucket; nunca por logs de CI |

El día a día no entra por ssh a la máquina: todo son jobs de CI. Ver
[CI](ci.md).

## El contrato de trazabilidad

Todo run de entrenamiento registra en MLflow:

- el modelo base y todos los hiperparámetros,
- la **versión del dataset**: `pares@<snapshot> semilla=<n> val=<frac> split=por-post`,
- el system prompt que el modelo vio de verdad (desde los datos, no desde el
  fichero) y su sha256,
- las versiones de unsloth, trl, transformers, torch y peft,
- la loss de entrenamiento y validación por época,
- el adaptador LoRA como artefacto.

**Un run sin versión de dataset no cuenta como hecho.** Por eso la calcula el
script y no se pasa a mano.
