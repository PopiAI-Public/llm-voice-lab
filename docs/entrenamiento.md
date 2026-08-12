# Entrenamiento

QLoRA sobre un modelo de 8B en 4 bits. La vía normal es CI; a mano se usa para
depurar.

```bash
# por CI (recomendado): materializa el dataset desde el snapshot y entrena
gh workflow run entrena-lote -f snapshot=<id>

# a mano, con el venv de entrenamiento y MLflow en el entorno
.venv/bin/python pipelines/escribe-como-yo/04_entrena.py data/dataset outputs/run-001 \
    --solo-post --iteracion 2 --nota "qué cambia respecto al anterior"
```

## La receta por defecto

| Parámetro | Valor | Por qué |
|---|---|---|
| Base | `unsloth/Qwen3-8B-bnb-4bit` | 8B en 4 bits entra en 12 GB con secuencia de 2k |
| `rank` / `alpha` | 16 / 32 | Suficiente para registro y estilo; subirlo con corpus pequeño solo acelera el sobreajuste |
| `learning_rate` | 2e-4 | El estándar para LoRA |
| Épocas | 2 | Punto de partida. Con corpus pequeño se sube: ver abajo |
| Batch efectivo | 16 (2 × 8) | Se baja a 8 o 4 cuando el corpus es pequeño |
| Secuencia | 2048 | Cabe un system largo + brief + texto |
| Módulos | q, k, v, o, gate, up, down | Todos los lineales del bloque |

Los módulos objetivo y el optimizador de 8 bits no son negociables en 12 GB: son
lo que hace que el entrenamiento quepa.

## Los dos ajustes que de verdad importan

### `--solo-post`: dónde cae la loss

Con `--solo-post`, el system y el brief quedan enmascarados y la loss se calcula
**solo sobre tu texto**. La señal entera va a "escribir como yo" en vez de
repartirse entre eso y reproducir un prompt que en inferencia ya viene dado.

Queda registrado como el parámetro `solo_post`. Al comparar runs en MLflow, **no
mezcles losses con y sin él**: miden tokens distintos y no son comparables.

### Los pasos de optimizador, no las épocas

Esto es lo que más veces sale mal. El número de pasos por época es:

```
pasos = pares_de_train / (batch × acumulación)
```

Con un corpus de un centenar de pares y el batch efectivo por defecto salen
menos de diez pasos en total: el warmup de 10 ni se completa, y el gradiente lo
domina el system prompt —idéntico en todos los ejemplos— en vez del texto que
quieres aprender. El adaptador acaba **continuando** el prompt en vez de
responderlo.

La palanca es bajar el batch efectivo para multiplicar los pasos, no subir el
learning rate:

```bash
--solo-post --epocas 8 --batch 2 --acumulacion 4    # batch efectivo 8
```

Pasarse de épocas no cuesta nada mientras `load_best_model_at_end` esté puesto
(y lo está): el trainer guarda por época y se queda con la de mejor `val_loss`.
Quedarse corto sí cuesta.

## Tandas de experimentos

Un fichero de experimentos es un run por línea, con los argumentos extra de
`04_entrena.py`. Los hay preparados en `pipelines/escribe-como-yo/experimentos/`:

| Fichero | Para qué |
|---|---|
| `baseline.txt` | Un run con los defaults. El punto de referencia |
| `corpus-pequeno.txt` | La receta de batch efectivo bajo, con la explicación del porqué |
| `ab-solo-post.txt` | El A/B del enmascaramiento |
| `ab-origenes.txt` | Comparar el corpus con y sin un género de material |

```bash
.venv/bin/python pipelines/escribe-como-yo/07_lote.py experimentos.txt data/dataset
```

`07_lote.py` corre los runs **en secuencia** —una GPU, una cola—, desaloja la
VRAM de Ollama antes de cada uno y no para la tanda si uno falla: lo apunta y
sigue. Al final imprime el resumen.

## Qué registra cada run

Todo lo que hace falta para reproducirlo:

- `dataset_version` — la versión del corpus. Si `03` dejó `version.json`, es el
  snapshot; si no, el sha256 del `train.jsonl`. **Un run sin esto no cuenta como
  hecho.**
- `system_prompt.txt` como artefacto, y su sha256 como parámetro. El system que
  el modelo **vio de verdad**, leído de los datos y no del fichero: cambiarlo
  cambia el `train.jsonl` aunque el snapshot se repita.
- Las versiones de unsloth, trl, transformers, torch y peft. Sin esto,
  "reproducir el run bueno" es una apuesta.
- `train_loss` y `val_loss` por paso, y el adaptador LoRA como artefacto.
- Tags: `proyecto`, `iteracion`, `nota` y `dataset` (`real` o `sintetico`).

Con `MLFLOW_ARTIFACTS_DIR` definido, el adaptador se escribe directo al volumen
del artifact store en vez de subirse por HTTP. Ver
[Infraestructura](infraestructura.md#mlflow).

## La sonda antidegeneración

Al terminar, el script imprime tres cosas y conviene mirarlas:

1. La **cola del primer ejemplo** de entrenamiento, en crudo, y su último token.
   Tiene que terminar en el token de fin: sin EOS aprendido, el modelo no sabe
   parar.
2. Una **generación con un brief del propio train**, recién entrenado y sin
   recargar nada.
3. El **texto real** de ese ejemplo, para comparar.

Si (2) no se parece a (3), el problema es del entrenamiento y no hay que
molestarse en evaluar. Se imprime desde dentro del proceso a propósito: unsloth
parchea las plantillas, así que reproducirlo fuera no demuestra lo mismo.

## Leer la `val_loss`

Sirve para una sola pregunta: **dónde está el fondo**, es decir, en qué época
empieza el sobreajuste. Con corpus pequeño ese fondo llega pronto y a partir de
ahí el modelo memoriza.

Para lo demás, no sirve:

- Entre corpus distintos no es comparable (mide tokens distintos).
- Entre runs con y sin `--solo-post`, tampoco.
- Y una `val_loss` mejor **no** significa que el modelo escriba más como tú. Eso
  lo dice la [evaluación a ciegas](evaluacion.md), leyendo.

Dos runs con la misma semilla, el mismo orden y el mismo corpus guardan el mismo
checkpoint: repetir una tanda idéntica no da dos candidatos, da el mismo dos
veces.
