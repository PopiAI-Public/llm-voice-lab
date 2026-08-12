# Convenciones

Las reglas del repo. Cada una está porque su ausencia costó algo.

## Datos

**Se commitea el dato que es parte del código; se ignora el que es producto del
sistema o de tu vida.**

| Va al repo | No va al repo |
|---|---|
| Fixtures sintéticos (`data/fixtures/`) | Exports reales y todo lo derivado de ellos |
| Sets de evaluación (`briefs_eval.txt`) | `data/interim/`, `data/dataset/` |
| Esquemas y ficheros de experimentos | `outputs/`, checkpoints, adaptadores, GGUF |
| El system prompt (es configuración) | El `.env` |

`data/fixtures/` es la única excepción dentro de `data/`. El test
`test_no_hay_datos_reales_versionados` lo comprueba, y el job de calidad falla
si algo se cuela.

Cuando rellenes el system prompt con tu biografía, ten presente que **sí se
versiona**: es configuración del modelo y tiene que viajar con el código. Si eso
no te encaja, sácalo a un fichero ignorado y apúntalo con `--system`.

## Trazabilidad

**Ningún entrenamiento sin registro.** Todo run va a MLflow con modelo base,
hiperparámetros, versión del dataset, métricas por época y el adaptador como
artefacto. Un run sin versión de dataset no cuenta como hecho — por eso la
calcula el script y no se pasa a mano.

**El entrenamiento consume una versión identificada del dataset**, nunca "los
ficheros que haya hoy en la carpeta". La versión es el snapshot de la tabla más
los parámetros del reparto:

```
pares@<snapshot> semilla=<n> val=<frac> split=por-post
```

Si el dataset se montó a la antigua, sin `version.json`, cae al sha256 del
`train.jsonl`. Mismo campo en MLflow, distinta fuente.

## Nada de framework prematuro

`core/` está vacío a propósito y se queda así hasta que exista el **segundo**
pipeline. Solo entonces se extrae lo que resulte común de verdad. Con un solo
caso, el código se escribe concreto y sin abstracciones: la abstracción que sale
de un único ejemplo casi siempre es la equivocada.

## Artefactos

- El **adaptador LoRA se guarda siempre**: pesa megas y cuesta horas de GPU
  reproducirlo.
- El **GGUF solo el del run promocionado**: pesa gigas y se regenera desde el
  adaptador.
- Los runs con dataset sintético se etiquetan `dataset: sintetico` en MLflow.
  Sin eso, un ensayo se confunde con un run real al comparar.

## Código

- **Un script por paso**, numerado por orden de ejecución. No hay orquestador
  porque el paso más importante —la cura— es humano.
- **La fase de dataset va con la librería estándar y con el `python3` del
  sistema.** Filtrar, generar briefs y hablar con S3 no necesitan dependencias,
  y eso permite tratar el export en cualquier máquina sin montar un entorno. El
  suelo es **Python 3.9**, que es lo que trae macOS: por eso `ruff` tiene
  `target-version = "py39"` y hay un test que lo vigila. Los venvs (lakehouse y
  entrenamiento) sí son 3.12, y ahí no hay restricción.
- **Los imports pesados van dentro de `main()`**, después de validar los
  argumentos: importar unsloth tarda casi un minuto y no hay razón para pagarlo
  antes de saber si los argumentos valen. Por eso `E402` está desactivado.
- **Los comentarios explican el porqué, no el qué.** Si un comentario dice lo
  que ya dice el código, sobra; si dice por qué el código no es lo obvio, es lo
  más valioso del fichero.
- **Todo lo configurable pasa por variable de entorno con un default sensato**,
  y el default vale para trabajar en local.
- Español en nombres y comentarios, como el resto del repo. Los identificadores
  de librerías, en su idioma original.

## CI

- **La lógica vive en `ci/*.sh`**, no en los YAML. Hay dos forjas y una sola
  verdad.
- **Los inputs se pasan por `env:`, nunca interpolados en el `run:`**, y cada
  script los valida con una expresión regular antes de usarlos.
- **Las credenciales viven en el entorno del runner**, no como secrets de la
  forja: dan acceso a tu corpus.
- **Cada job comprueba sus requisitos al empezar** y falla con el nombre de lo
  que falta.

## Al añadir algo

Antes de meter un script nuevo, pregúntate:

1. ¿Produce dato que hay que versionar? Entonces va a la tabla, con su `origen`.
2. ¿Necesita correr en la máquina del laboratorio? Entonces necesita un job en
   `ci/` y su entrada en las dos forjas.
3. ¿Tiene funciones puras? Entonces tiene tests en `tests/`.
4. ¿Introduce una decisión que sorprendería a alguien dentro de seis meses?
   Entonces va a [Decisiones](decisiones.md).
