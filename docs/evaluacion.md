# Evaluación

## Eval a ciegas

Los mismos briefs, dos columnas: modelo base y base + adaptador. El veredicto lo
das tú leyendo.

```bash
gh workflow run evalua -f run=<run_id>

# a mano
.venv/bin/python pipelines/escribe-como-yo/05_evalua.py \
    pipelines/escribe-como-yo/briefs_eval.txt outputs/run-001/lora_model eval.jsonl \
    --run-id <run_id>      # lo sube como artefacto del run
```

Se carga el base **una sola vez** en 4 bits con el adaptador encima, y la
columna del base se genera desactivándolo: en 12 GB no caben dos cargas, y de
paso las dos columnas comparten exactamente el mismo modelo cargado.

El sampling replica el de producción (`temperature 0.7`, `top_p 0.9`,
`repetition_penalty 1.1`). Si evalúas con otros parámetros, estás evaluando otro
modelo.

## Los briefs de evaluación

`briefs_eval.txt` viene con ejemplos genéricos. **Sustitúyelos por los tuyos y
escríbelos a mano.** Es la regla que hace que la evaluación signifique algo: son
la distribución real de inferencia, lo que tú vas a escribir de verdad cuando
uses el modelo.

Un set decente tiene entre 15 y 20 briefs y cubre los géneros que te importan:
el texto largo, la pildorita corta, la respuesta a algo ajeno. Cualquier línea
no vacía del fichero cuenta como brief — no lleva comentarios.

Además hay tres sets de medición para conductas concretas, útiles cuando
sospechas de algo específico:

| Fichero | Qué mide |
|---|---|
| `briefs_medicion_anclaje.txt` | Briefs con bloque `Datos:`: ¿usa los datos que le das o se inventa otros? |
| `briefs_medicion_rechazo.txt` | Preguntas sobre cosas que no sabe: ¿lo admite o rellena con algo plausible? |
| `briefs_medicion_chat.txt` | Mensajes recibidos: ¿responde como tú responderías? |

## Qué mirar al leer

- **Voz**: ¿el arranque, el ritmo y los giros son tuyos, o es el registro
  neutro del base con tus temas encima? Es lo único que el adaptador tiene que
  aportar.
- **Datos inventados**: con un corpus pequeño, si el brief no da cifras, nombres
  o enlaces, el modelo se los inventa. Esto no se arregla entrenando más: se
  arregla dándole briefs ricos en datos concretos, y por eso existe el bloque
  `Datos:`.
- **Longitud y formato**: si te devuelve ensayos con cabeceras markdown cuando
  pediste 150 palabras en texto plano, el system o el corpus están tirando en
  otra dirección.
- **Degeneración**: repeticiones, bucles, o restos del export ("Ver más",
  avisos legales). Eso apunta a un problema de entrenamiento o de plantilla, no
  de dataset — mira la sonda del entrenamiento y el
  [diagnóstico](#cuando-algo-no-cuadra).

Si el afinado no gana claramente en voz al base, **el problema es el dataset**.
Vuelve a [Dataset](dataset.md).

## Contrato de uso del modelo

La voz la pone el adaptador; **los datos los pone el brief**. Con un corpus
pequeño el modelo inventa cifras, nombres y enlaces si el brief no los da. De
ahí dos consecuencias que conviene asumir desde el principio:

- Briefs ricos en datos concretos, con su bloque `Datos:` cuando haga falta.
- El borrador siempre pasa por revisión humana antes de publicarse. El propio
  system lo asume: lo que devuelve está *listo para retocar*, no listo para
  publicar.

## Cuándo algo no cuadra

`diag_adaptador.py` carga el adaptador por la vía vainilla (transformers + PEFT,
sin unsloth) y responde tres preguntas de una vez:

```bash
gh workflow run diagnostico -f run=<run_id>
```

1. **¿Cuánto pesa el LoRA?** La suma de las normas de las matrices `lora_B`. Si
   es casi cero, el adaptador es prácticamente la identidad: no aprendió nada, y
   el problema está en el entrenamiento (pasos, learning rate, enmascaramiento).
2. **¿Qué genera el afinado por esta vía?** Si aquí sale sano y con la vía
   normal sale degenerado, el problema es el camino de inferencia, no el
   adaptador.
3. **¿Qué genera el base?** El control, con la misma semilla. Si las dos
   generaciones salen idénticas, el adaptador no está haciendo nada.

Antes de cualquier evaluación, libera la VRAM: si Ollama tiene un modelo
cargado, la carga muere con `CUDA out of memory`. Los jobs de CI lo hacen solos.
