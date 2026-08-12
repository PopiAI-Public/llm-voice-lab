# Flujo de trabajo

Cómo se usa este repositorio día a día, una vez está [puesto en
marcha](puesta-en-marcha.md).

## El ciclo

El trabajo real no es escribir código: es el bucle **curar → entrenar →
evaluar → curar**. Con un corpus pequeño, casi todas las mejoras vienen del
dataset y casi ninguna de los hiperparámetros.

```
1. exporta-tabla        vuelca el corpus al bucket y lo lees fuera de la máquina
2. cura-pares           quitas lo que no es tu voz, reescribes briefs   → snapshot
3. entrena-lote         entrenas desde ese snapshot                    → run
4. evalua               generas base contra afinado con los mismos briefs
5. lees el eval.jsonl   y decides: ¿otra pasada de cura, o promocionar?
6. exporta-gguf         solo para el run que se promociona
   publica-hf
```

Cada paso es un job: se lanzan desde la web de la forja o con `gh` / `glab`. Lo
que decide es el paso 5, y ese lo haces tú leyendo. Ver [CI](ci.md) para las
órdenes concretas.

## Dónde se hace cada cosa

| Dónde | Qué |
|---|---|
| El portátil | Subir el export, preparar la cura, leer las evaluaciones, editar el repo |
| La máquina con GPU | Todo lo que entrena, evalúa o exporta — vía CI, no por ssh |
| El bucket | El corpus cuando cruza de una a otra. Nunca por logs ni artifacts |

## Tocar el código

### Antes de un push

```bash
make calidad
```

Es exactamente lo que corre el CI: `ruff`, los tests, la sintaxis de los YAML de
las dos forjas y el rastreador de secretos. No necesita GPU, ni infraestructura,
ni datos reales, así que no hay excusa para descubrirlo en rojo.

### Ramas y commits

Rama por cambio y `main` siempre en verde: los jobs se lanzan desde `main` y un
`main` roto significa que no puedes entrenar cuando lo necesitas.

En el mensaje del commit, el porqué antes que el qué. El diff ya cuenta el qué.

### Añadir un script al pipeline

1. Numéralo según su sitio en el orden (`01e_…` si es otra fuente de material).
2. Docstring de cabecera explicando **por qué** existe y qué decide.
3. Si produce pares, que salgan en el formato de siempre (`{fecha, post, brief}`)
   y entren en la tabla con su propio `--origen`: es lo que después permite
   entrenar con y sin ese material.
4. Si tiene funciones puras, tests en `tests/`.
5. Menciónalo en `pipelines/escribe-como-yo/README.md`.

### Añadir un job de CI

Son **tres ficheros**, y hay un test que lo comprueba:

1. `ci/<nombre>.sh` con la lógica, que empieza comprobando lo que necesita.
2. `.github/workflows/<nombre>.yml` que mapea los inputs a variables de entorno.
3. Una entrada en `.gitlab-ci.yml` con las variables equivalentes.

Pruébalo ejecutando el script directamente, con las variables puestas. No hace
falta lanzarlo en la forja para saber si funciona.

### Cambiar dependencias

Los lockfiles (`requirements-*.lock`) son parte de la reproducibilidad de cada
entrenamiento: un run registra las versiones con las que corrió. Regenerarlos es
una decisión deliberada, no un efecto secundario:

```bash
uv pip freeze --python .venv/bin/python > pipelines/escribe-como-yo/requirements-entreno.lock
```

Después, un entrenamiento de control con el mismo snapshot que el último run
bueno. Si la loss se mueve, el cambio de entorno tiene la culpa.

### Cambiar el system prompt

Cambia el `train.jsonl` aunque el snapshot sea el mismo, porque entra en cada
ejemplo. El run registra su sha256 para que se note. Y el mismo texto tiene que
ir en el Modelfile al desplegar — de eso se encarga el exportador cogiéndolo del
run, no del fichero.

## Trabajar con agentes

El repo trae `AGENTS.md` con las reglas duras (qué no ejecutar, qué no tocar,
cómo verificar sin GPU) y `CLAUDE.md`, que lo importa para Claude Code. En
`.claude/` hay además reglas por ruta —Python del pipeline, CI, documentación—
que se cargan solas al abrir un fichero de esa zona, y permisos que dejan pasar
lo que solo verifica y piden confirmación para lo que cuesta GPU o toca datos.

Lo que conviene saber: **un agente puede recorrer casi todo el repo sin
infraestructura**. `make dataset-fixture` ejercita el pipeline de datos con el
export sintético, `make calidad` valida todo lo demás. Lo que no puede es juzgar
si el modelo escribe como tú — eso sigue siendo cosa de leer.

## Qué NO automatizar

- **La cura.** Es el paso donde se decide la calidad, y es humano por diseño.
- **El veredicto de la evaluación.** Ninguna métrica dice si suena a ti.
- **Los briefs de evaluación.** Si los escribe un modelo, la evaluación deja de
  medir la voz y pasa a medir el parecido entre dos síntesis.
