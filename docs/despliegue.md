# Despliegue

Solo para el run que se promociona. El GGUF pesa gigas y se regenera desde el
adaptador, así que no se guarda uno por run.

```bash
gh workflow run exporta-gguf -f run=<run_id> -f via=adaptador
gh workflow run publica-hf   -f run=<run_id> -f repo=usuario/mi-voz
```

## Las tres vías, y cuál elegir

| Vía | Qué produce | Memoria del proceso | Cuándo |
|---|---|---|---|
| `adaptador` | GGUF solo del adaptador (~160 MB con r=16) | < 1 GB | **La normal.** Ollama aplica el LoRA en runtime sobre el base |
| `fusion-gguf` | Modelo fusionado y cuantizado | Un par de GB | Cuando quieres un modelo autocontenido sin pagar el pico de RAM |
| `merge` | Modelo fusionado con PyTorch | ~18 GB | Casi nunca. Solo si necesitas el fp16 intermedio |

La vía `merge` descarga los pesos fp16 del base y monta un modelo de 16 GB en
memoria. Si el resto de servicios está arriba, el kernel mata el proceso y lo
único que ves es un `exit 137`. `fusion-gguf` da **la misma calidad** trabajando
sobre ficheros GGUF con mmap: los gigas del base van a disco, no a RAM.

La vía `adaptador` tiene además otra ventaja: el artefacto que distribuyes pasa
de gigas a megas. A cambio, Ollama necesita tener el modelo base, que se baja
una vez.

## El chat template: el error que no avisa

**El GGUF no lleva chat template y hay que ponérselo.**

`save_pretrained_merged` y `convert_hf_to_gguf.py` pierden el
`tokenizer.chat_template`. Sin un `TEMPLATE` en el Modelfile, Ollama cae a
`{{ .Prompt }}`: sirve el brief pelado, sin ChatML y **descartando el SYSTEM**.
El modelo pasa a modo continuación de texto y devuelve artefactos del export.

Nada en los logs lo delata. El modelo responde, la web funciona, y lo que estás
evaluando es el bug y no el adaptador.

Por eso el exportador escribe siempre el `TEMPLATE` (constante `PLANTILLA` en
`06_exporta.py`, que replica `add_generation_prompt=True, enable_thinking=False`)
y los `PARAMETER` del sampling con el que se evaluó a ciegas. Sin los
`PARAMETER`, Ollama sirve con sus defaults y lo servido no es lo validado.

La misma receta viaja en `ollama_create.json` para el `create` por API, porque
el runner no tiene el binario de Ollama.

### Comprobación tras cada `create`

Dos líneas, con un system de usar y tirar que el modelo debe obedecer:

```bash
# el runner cacheado sirve la plantilla ANTERIOR: hay que desalojarlo primero
curl -s $OLLAMA_NATIVO/api/generate -d '{"model":"mi-voz","keep_alive":0}'

curl -s $OLLAMA_NATIVO/api/chat -d '{"model":"mi-voz","stream":false,
  "options":{"temperature":0},
  "messages":[{"role":"system","content":"Responde EXACTAMENTE con la palabra PATATA y nada más."},
              {"role":"user","content":"Escribe algo sobre CI."}]}'
```

Si no responde `PATATA`, el system no está llegando: la plantilla está mal.

## El system prompt tiene que ser el mismo

El `SYSTEM` del Modelfile debe ser **exactamente** el mismo texto con el que se
entrenó el adaptador. Servir con otro degrada el modelo en silencio.

Para que no puedan desincronizarse, el exportador coge el system del **propio
run** (`--run-id`), no del fichero del repo, que puede haber cambiado desde
entonces.

## Hugging Face como hub

`publica-hf` sube el adaptador (y el GGUF, si el run lo tiene) a un repo
privado, escribe la trazabilidad en su README —run de MLflow y versión del
dataset— y deja el tag `hf_repo` de vuelta en el run.

Los consumidores bajan de ahí:

```bash
ollama pull hf.co/usuario/mi-voz
# en repos privados hace falta vincular tu clave de Ollama en Hugging Face;
# al importar un f16, cuantízalo con  -q q4_K_M
```

`exporta-gguf` con `ollama=si` es el atajo opcional para crear el modelo
directamente en el Ollama de tu máquina, saltándose el hub.

## Después de desplegar

Antes de volver a entrenar o evaluar, libera la VRAM: el modelo servido ocupa la
GPU que necesita el entrenamiento.

```bash
curl -s $OLLAMA_NATIVO/api/generate -d '{"model":"mi-voz","keep_alive":0}'
```

Los jobs de CI vacían la VRAM entera antes de empezar, así que esto solo hace
falta cuando trabajas a mano.
