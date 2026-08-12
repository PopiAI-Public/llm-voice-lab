# Dataset

Aquí se decide el resultado. Con un corpus pequeño, casi todas las mejoras
vienen del dataset y casi ninguna de los hiperparámetros.

## La regla

> **La entrada es sintética, la salida no.**

El brief se lo inventa un modelo a partir del texto ya escrito. El texto de
destino es tuyo, palabra por palabra. Nunca se generan textos sintéticos: eso
enseñaría la voz del generador justo donde se mide la tuya.

Corolario: **los briefs de evaluación jamás salen de un LLM**. Son la
distribución real de inferencia — lo que tú escribirás cuando uses el modelo — y
si los genera el mismo modelo que generó los de entrenamiento, la evaluación
mide la coincidencia entre dos síntesis, no la voz.

## Del export al corpus

```bash
set -a && . ./.env && set +a

# 1. El zip a la capa bruto, y de ahí a posts filtrados y pares con brief
python3 pipelines/escribe-como-yo/00_prepara_export.py ~/Downloads/export.zip

# la vía normal es por CI, que hace lo mismo dentro de la máquina del laboratorio:
gh workflow run trata-export -f fecha=2026-08-01
```

El `00` deja el zip en la capa bruto (y se niega a pisar una fecha con otro
contenido), extrae el `Shares_*.csv` y encadena el 01 y el 02 con ficheros de
trabajo por fecha, de modo que el **modo reanudable** del 02 nunca mezcle dos
exports distintos. Con `--ingesta` remata en la tabla: del zip al snapshot de
una orden.

### 01 — filtrado

Fuera los textos de menos de 180 caracteres (reposts, agradecimientos) y los
duplicados. El filtro también deshace el encomillado por línea que mete el
export, respetando las comillas legítimas del texto.

### 02 — brief inverso

Para cada texto le pide al modelo local la consigna de la que podría haber
salido: tema, ángulo, intención. Reanudable: si el fichero de salida ya existe,
continúa donde se quedó.

El generador repite siempre los mismos defectos —pega el recuento de palabras,
escribe mal "Ángulo", remata con una coletilla de plantilla— y el script los
limpia al vuelo. Es preferible eso a un paso de saneado aparte que se olvide.

## Otras fuentes

El export trae más material tuyo que las publicaciones. Cada fuente entra con su
propio `--origen`, y eso es lo que después permite entrenar **con y sin** ella y
comparar:

| Script | Fuente | Qué aporta y qué se descarta |
|---|---|---|
| `01b_filtra_comentarios.py` | `Comments.csv` | Texto tuyo que no está en el corpus. Fuera lo corto y la cortesía sin tesis; fuera también los que citan a alguien por su nombre, porque enseñan a inventar atribuciones |
| `01c_filtra_mensajes.py` | `messages.csv` | Pares (mensaje recibido → respuesta tuya). Aquí el problema factual se cae solo: los datos los pone el interlocutor |
| `01d_trocea_articulos.py` | `Articles/` | Pasajes del tamaño de un post. Fuera el código y el registro de tutorial, que es otro género |

Sobre los mensajes privados, dos filtros que no son opcionales:

- **Sensibles**: fuera todo mensaje con importes, facturas, IBAN, teléfonos o
  correos. Con un corpus pequeño hay memorización literal, y un modelo que
  suelta el presupuesto de un cliente hace más daño que uno que escribe flojo.
- **Anti-fuga**: fuera las respuestas que introducen entidades que no estaban en
  el mensaje recibido. En un post eso sería una alucinación; aquí es un dato que
  el modelo solo puede haber sacado de memorizar tus conversaciones. El objetivo
  es que aprenda **cómo** hablas, no **qué** contaste.

Los tres scripts avisan de lo mismo al terminar: **léelos antes de ingerir**.
Son material de entrenamiento, no un volcado.

## La tabla

```bash
# ingesta: reemplaza el corpus (primera carga de un export)
.venv-lakehouse/bin/python lakehouse/ingesta_pares.py data/interim/pares.jsonl --origen linkedin

# ampliación: suma sin tocar lo curado; los ids repetidos se ignoran
.venv-lakehouse/bin/python lakehouse/ingesta_pares.py mas_pares.jsonl --origen linkedin-comentario --anadir
```

El **id del par se deriva de texto + brief**, no solo del texto. Si saliera solo
del texto, dos briefs sobre el mismo post colisionarían en una fila y uno se
perdería — y multiplicar briefs sobre un texto ya curado es una de las dos
formas legítimas de ampliar el corpus.

Consecuencia práctica: los ids cambian si se reingesta desde cero, así que la
ampliación va siempre con `--anadir`, nunca reemplazando.

## Cura

La revisión manual vive en la tabla y queda versionada: cada operación deja un
snapshot, y cualquier estado pasado se puede leer o entrenar.

```bash
# leer el corpus fuera de la máquina: se vuelca al bucket y se baja de ahí
gh workflow run exporta-tabla -f tabla=pares

# curar: una operación por ejecución
gh workflow run cura-pares -f quitar=<id>,<id>
gh workflow run cura-pares -f reescribe=<id> -f brief="Post sobre X. Ángulo: Y."
gh workflow run cura-pares -f lote=trabajo/reescrituras.jsonl
```

A mano, con el venv del lakehouse:

```bash
.venv-lakehouse/bin/python lakehouse/cura_pares.py --lista --filtro "brief like '%hoy día%'"
.venv-lakehouse/bin/python lakehouse/cura_pares.py --quitar <id>,<id>
.venv-lakehouse/bin/python lakehouse/snapshots.py           # el historial
.venv-lakehouse/bin/python lakehouse/consulta.py --sql "select origen, count(*) from pares group by 1"
```

### El método, en tres pasadas

1. **Quitar lo que no es tu voz escribiendo**: ofertas de terceros,
   recomendaciones ajenas, anuncios, cualquier cosa que publicaste sin
   escribirla.
2. **Limpieza mecánica** de los artefactos que dejó el generador de briefs:
   recuentos pegados, comillas sueltas, erratas.
3. **Pasada de voz**: reescribir los briefs para que suenen a nota tuya real y
   no a consigna de LLM. Recuerda que la entrada es la parte sintética; el texto
   ya es tuyo.

La tercera se puede delegar a otro modelo (dándole tus textos como referencia y
pidiendo solo los cambiados en JSONL), pero **validando su salida antes de
aplicarla en lote**: ids que existan y sin duplicar, briefs cortos, sin frases
copiadas del texto. El job de ampliación valida la forma; el contenido lo
validas tú.

## Ampliar el corpus

Dos vías legítimas, las dos con `--anadir`:

```bash
# comentarios del export: texto tuyo que no estaba en el corpus
python3 pipelines/escribe-como-yo/01b_filtra_comentarios.py Comments.csv data/interim/comentarios.jsonl
python3 pipelines/escribe-como-yo/02_genera_briefs.py data/interim/comentarios.jsonl \
    data/interim/pares_comentarios.jsonl --tipo comentario
gh workflow run amplia-corpus -f jsonl=trabajo/comentarios.jsonl -f origen=linkedin-comentario

# segundo brief de textos que ya están: más caminos hacia el mismo destino tuyo
gh workflow run amplia-corpus -f jsonl=trabajo/brief2.jsonl -f origen=linkedin
```

`--tipo comentario` usa una plantilla distinta: un comentario responde a algo
que no está en el corpus, así que el brief tiene que sostener ese contexto,
porque en inferencia es lo único que el modelo recibe.

Si el material nuevo es de otro género, entra con su propio `origen` y
`03_monta_dataset.py --origenes` permite montar el dataset con y sin él. **Cuál
gana lo dice la eval a ciegas, no la intuición**: un género corto y reactivo
puede arrastrar el registro largo si es mayoría.

## Materializar

```bash
.venv-lakehouse/bin/python pipelines/escribe-como-yo/03_monta_dataset.py data/dataset
#   --snapshot <id>   reconstruye el dataset exacto de cualquier versión pasada
#   --origenes a,b    monta solo con esos géneros
#   --val 0.10        fracción de validación
#   --semilla 42      reparto reproducible
```

Escribe `train.jsonl`, `val.jsonl` y `version.json`. La versión del dataset es:

```
pares@<snapshot> semilla=<n> val=<frac> split=por-post [origenes=…]
```

Mismo snapshot y misma semilla ⇒ mismo `train.jsonl` bit a bit.

**El split se reparte por texto, no por par.** Un mismo texto puede estar en la
tabla con varios briefs, y si sus copias caen a los dos lados el modelo ve en
validación algo que ya memorizó en entrenamiento: la `val_loss` baja por fuga y
`load_best_model_at_end` —que es quien salva del sobreajuste— elige la época
equivocada. El script además comprueba el solape y aborta si lo hay.

Antes de entrenar: **lee los JSONL enteros**. La cura se hace en la tabla, no
aquí, pero mirar el resultado final es lo que descubre que algo se torció.
