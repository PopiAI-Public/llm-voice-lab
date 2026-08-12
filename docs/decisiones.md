# Decisiones

Las trampas que ya costaron una tarde. Están aquí para que no cuesten dos.

## El GGUF no lleva chat template

**Síntoma**: el modelo servido devuelve artefactos del export ("Ver más", avisos
legales), ignora el system prompt y escribe como si continuara un texto. En los
logs no aparece nada raro.

**Causa**: `save_pretrained_merged` y `convert_hf_to_gguf.py` pierden el
`tokenizer.chat_template`. Sin `TEMPLATE` en el Modelfile, Ollama cae a
`{{ .Prompt }}` y sirve el brief pelado, sin ChatML y **descartando el SYSTEM**.

**Qué se hizo**: el `TEMPLATE` vive en el exportador (constante `PLANTILLA`) y
viaja también en `ollama_create.json` para el `create` por API. Y hay una
comprobación de dos líneas tras cada `create`, en [Despliegue](despliegue.md).

Lo peligroso de este bug es que la evaluación en la interfaz web mide el bug y
no el adaptador.

## El runner de Ollama cachea la plantilla anterior

Tras un `create`, si el modelo estaba cargado, su proceso sigue sirviendo la
plantilla y el system **anteriores** aunque el manifiesto ya sea el nuevo. Hay
que desalojarlo (`keep_alive: 0`) antes de comprobar nada.

## El split se reparte por texto, no por par

Un mismo texto puede estar en la tabla con varios briefs. Si sus copias caen a
los dos lados del split, el modelo ve en validación algo que ya memorizó: la
`val_loss` baja por fuga y `load_best_model_at_end` —que es quien salva del
sobreajuste— elige la época equivocada.

Por eso el reparto agrupa por texto, el script aborta si detecta solape, y la
política entra en el `dataset_version` (`split=por-post`): el mismo snapshot con
la misma semilla daba un reparto distinto antes del cambio.

## El id del par se deriva de texto + brief

Si saliera solo del texto, dos briefs sobre el mismo colisionarían en una fila y
uno se perdería — y multiplicar briefs sobre un texto ya curado es una de las
dos formas legítimas de ampliar el corpus.

Consecuencia: los ids cambian si se reingesta desde cero, así que ampliar va
siempre con `--anadir`.

## Con corpus pequeño, los pasos importan más que las épocas

Con los defaults (batch efectivo 16, 2 épocas) un corpus de un centenar de pares
da menos de diez pasos de optimizador: el warmup de 10 ni se completa y el
gradiente lo domina el system prompt, idéntico en todos los ejemplos. El
adaptador aprende a **continuar** el prompt en vez de responderlo.

La palanca es bajar el batch efectivo, no subir el learning rate. Ver
[Entrenamiento](entrenamiento.md#los-pasos-de-optimizador-no-las-épocas).

## El texto de entrenamiento tiene que replicar el prompt de inferencia

Renderizar la conversación entera con `apply_chat_template` omite el bloque que
`add_generation_prompt=True` sí añade (y que en Qwen3 incluye un `<think>`
vacío). El afinado aprendería una distribución que en inferencia nunca ve, y sin
EOS aprendido no sabría parar.

Por eso `04_entrena.py` construye el texto en dos partes: la plantilla aplicada
al prompt con `add_generation_prompt=True` más el texto de destino y el token de
fin. Y por eso la sonda imprime la cola del primer ejemplo con su último token:
es la comprobación de que esto sigue siendo cierto.

## La evaluación se comía la GPU

El `Trainer` acumula los logits de validación y los convierte a fp32; con un
vocabulario de 151k, cada ejemplo son cientos de megas. El entrenamiento moría
con `CUDA out of memory` a mitad de la evaluación, pidiendo tres gigas y medio
sobre los ocho que ya ocupaba.

De la evaluación solo se usa la loss, así que no hace falta guardar ni un logit:
`per_device_eval_batch_size=1` y `prediction_loss_only=True`.

## `unsloth` tiene que importarse el primero

Parchea `transformers` y `trl` **al importarse**. Alfabéticamente va el último,
así que cualquier ordenador de imports automático lo mueve detrás y los parches
dejan de aplicarse — sin ningún error visible.

El bloque lleva un `noqa: I001` y un comentario que lo explica. Si alguien lo
quita, `ruff --fix` volverá a romperlo.

## La vía `merge` mata al proceso

Fusionar el LoRA en fp16 con PyTorch necesita del orden de 18 GB: descarga los
pesos del base y monta un modelo de 16 GB en memoria. Con el resto de servicios
arriba, el kernel mata el proceso y lo único que ves es `exit 137`.

`llama-export-lora` hace lo mismo sobre ficheros GGUF con mmap: los gigas del
base van a disco y el pico se queda en un par de gigas, con la misma calidad.
Por eso la vía por defecto es `adaptador` y la alternativa razonable es
`fusion-gguf`.

## Ollama carga tres modelos a la vez si le dejas

`OLLAMA_MAX_LOADED_MODELS` vale **3 por GPU** por defecto. Con 12 GB y modelos
de 8B en 4 bits, el segundo ya no cabe entero: Ollama lo reparte o encola
peticiones, y lo que queda libre no da para entrenar. En el compose va a 1.

Lo mismo con `OLLAMA_NUM_PARALLEL`: cada petición concurrente multiplica el
contexto reservado en VRAM, y aquí los briefs se piden en fila.

Y una que se agradece: la reserva de GPU del compose **no degrada
elegantemente**. Sin dispositivo disponible, Docker se niega a arrancar el
contenedor en vez de servir por CPU. El fallo silencioso equivalente —arrancar y
servir a un décimo de velocidad— se detecta mirando `size_vram` en
`/api/ps`: si es 0 con el modelo cargado, está en la CPU.

## Una GPU no sirve y entrena a la vez

Si el modelo del chat está cargado, el entrenamiento muere a mitad de la
evaluación. Los jobs de CI vacían la **VRAM entera** —no solo el modelo del
generador de briefs— antes de empezar, y los jobs pesados comparten cola para no
pisarse entre ellos.

## La cuantización con todos los cores deja la máquina inservible

`llama-quantize` usa por defecto todos los núcleos, y con `q8_0` son 16 GB
leídos y 8,5 escritos. Con dos hilos tarda más y la máquina sigue usable — que
importa cuando el runner es compartido.

## Nunca se clona `HEAD` de llama.cpp

Ese código se ejecuta en tu runner. La release va fijada
(`LLAMA_CPP_RELEASE`), y actualizarla es una decisión, no un efecto secundario
de que hoy sea otro día.

## El modelo inventa lo que el brief no le da

Con un corpus pequeño, si el brief no trae cifras, nombres o enlaces, el modelo
se los inventa — y lo hace con aplomo. No se arregla entrenando más: se arregla
anclando los briefs con un bloque `Datos:` y asumiendo que el borrador pasa por
revisión humana.

De ahí también el filtro de nombres propios en los comentarios: esos ejemplos
enseñan exactamente la conducta que no quieres.

## Los briefs de evaluación no salen de un LLM

Son la distribución real de inferencia. Si los genera el mismo modelo que generó
los de entrenamiento, la evaluación mide la coincidencia entre dos síntesis y no
la voz. Se escriben a mano, aunque dé pereza.

## Postgres arranca aunque su init falle

El script de inicialización era un `.sh` con shebang `#!/bin/bash`, y la imagen
`postgres:17-alpine` no trae bash. El entrypoint lo intentó, falló con
`bad interpreter`, **y el contenedor siguió arrancando**: sano, healthy, y sin
las bases `mlflow` e `iceberg`. Eso se descubre a mitad del primer
entrenamiento.

Ahora es un `.sql`, que ejecuta el propio entrypoint con `ON_ERROR_STOP=1`: si
falla, falla el arranque. Y `make infra-check` comprueba que ambas bases
aceptan usuario y contraseña, porque "el contenedor está levantado" no es lo
mismo que "la infraestructura sirve".

Ojo con el orden: el init **solo corre con el volumen vacío**. Si el volumen ya
existía cuando se arregló el script, hay que recrearlo (`down -v`) o crear las
bases a mano.

## La contraseña de Postgres se escribe una vez

`LAKEHOUSE_CATALOGO` es una URI que lleva dentro usuario, contraseña y puerto.
Tenerlos escritos a mano al lado de `POSTGRES_PASSWORD` garantiza que algún día
se cambie uno y no el otro. Se deriva:

```
LAKEHOUSE_CATALOGO=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@localhost:${POSTGRES_PUERTO}/iceberg
```

Funciona tanto al hacer `source` del `.env` en bash como en la interpolación de
docker compose. A cambio, la contraseña no puede llevar `@ : / ? #` ni espacios
sin escapar: parten la URI.

## `ruff --fix` moderniza a versiones de Python que no tienes

Dos veces, y las dos silenciosas:

1. Reordenó los imports de `04_entrena.py` y dejó `unsloth` detrás de
   transformers (ver arriba).
2. Cambió `datetime.timezone.utc` por `datetime.UTC`, que es de Python 3.11. La
   fase de dataset se ejecuta con el `python3` **del sistema** —en macOS, un
   3.9— y el cliente S3 dejó de arrancar.

Por eso `target-version = "py39"` en `pyproject.toml` aunque los venvs sean
3.12, y por eso hay un test que lo comprueba junto con los alias concretos que
ya mordieron.

## `uv --managed-python` no existe antes de la 0.6

Es el flag que usaban las órdenes de creación de entornos, y en una máquina con
`uv 0.5.x` fallan todas con un mensaje de uso poco claro. `--python-preference
only-managed` significa lo mismo y funciona en las dos.

## El corpus no viaja por los logs de la forja

Va servidor → bucket → tu máquina, por la red local. Un job que imprima el
corpus lo deja en un log que vive en un servicio de terceros, y ese log no se
borra fácilmente.
