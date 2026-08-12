# Puesta en marcha

De repo clonado a primer entrenamiento. Los pasos 1 a 4 no necesitan GPU ni
datos tuyos: sirven para comprobar que todo está en su sitio.

Antes de empezar, ten instalado lo que pide [Requisitos](requisitos.md) —
Docker, `uv` y, si vas a entrenar aquí, el driver y el container toolkit de
NVIDIA. Cada uno con su orden de comprobación.

## 1. Configuración

```bash
cp .env.example .env
```

Lo que hay que rellenar sí o sí antes de nada:

| Variable | Qué poner |
|---|---|
| `POSTGRES_PASSWORD` | Una contraseña **sin `@ : / ? #` ni espacios**: viaja dentro de una URI y esos caracteres la parten. `LAKEHOUSE_CATALOGO` la hereda sola |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | Las credenciales del almacén; las inventas tú, RustFS las adopta |
| `LAKEHOUSE_DIR` | **Ruta absoluta** del warehouse Iceberg. Ver el aviso de abajo |
| `AUTOR` | Tu nombre tal como aparece en el export de mensajes (solo si vas a usar los DM) |

> **`LAKEHOUSE_DIR` no se cambia después.** Los metadatos de Iceberg guardan
> URIs absolutas: mover el warehouse de sitio deja la tabla ilegible. Elige una
> ruta estable desde el principio (`/srv/llm-voice-lab/lakehouse`, un disco
> montado, lo que sea que no vaya a moverse) y si el CI corre en contenedor,
> móntala **dentro con la misma ruta que fuera**.

## 2. Infraestructura

```bash
make infra-init    # crea volumes/ con los permisos que pide RustFS (pide sudo)
make infra-up      # Postgres + MLflow + RustFS
make bucket        # crea el bucket y le activa el versionado
make infra-check   # comprueba que todo está usable de verdad
```

`infra-check` no es opcional la primera vez: verifica que las bases `mlflow` e
`iceberg` existen y aceptan tu usuario y contraseña, que MLflow responde y que
el bucket está accesible. Un contenedor "healthy" no garantiza ninguna de las
tres cosas.

Si falla la parte de Postgres justo después del primer arranque, casi siempre es
que el volumen ya existía de un intento anterior: el script de inicialización
solo corre con el volumen vacío. `docker compose ... down -v` y otra vez.

Detalle de cada servicio, puertos y volúmenes: [Infraestructura](infraestructura.md).

## 3. Entornos de Python

Son dos, a propósito. El del lakehouse es ligero y el de entrenamiento pesa
gigas: separarlos permite trabajar con el corpus en una máquina sin GPU.

```bash
make venv-lakehouse    # pyiceberg + duckdb
make venv-entreno      # unsloth + trl + torch — solo donde haya GPU
```

Ambos usan [uv](https://docs.astral.sh/uv/) y parten de un lockfile: el entorno
de entrenamiento es parte de la reproducibilidad de un run, no un detalle.

## 4. Ensayo con el fixture

El repo trae un export sintético (`data/fixtures/Shares.csv`, 101 textos
generados) para recorrer el pipeline sin tocar nada tuyo:

```bash
make dataset-fixture   # filtra el fixture -> data/interim/posts.jsonl
```

Si quieres seguir hasta el final con el fixture, necesitas ya un modelo local
(paso 5) para los briefs. **Etiqueta esos runs como sintéticos**: `04_entrena.py
--sintetico` pone el tag `dataset: sintetico` en MLflow, y sin él un run de
mentira se confunde con uno real al comparar.

## 5. Modelos locales

```bash
make infra-up-gpu                  # añade Ollama y LiteLLM
docker exec -it llm-voice-lab-ollama-1 ollama pull qwen3.5:4b   # el de los briefs
```

`MODELO_BRIEFS` es pequeño a propósito: escribir el brief inverso es
reformulación, y uno grande solo añade minutos por texto.

Comprobación de que la pasarela contesta:

```bash
curl -s $LLM_HOST/v1/models | head
```

## 6. Tu material

Pide tu export a LinkedIn (Configuración → Privacidad de datos → Obtener una
copia de tus datos; el completo tarda un día). Cuando llegue:

```bash
set -a && . ./.env && set +a

# sube el zip a la capa bruto y filtra, sin generar briefs todavía
python3 pipelines/escribe-como-yo/00_prepara_export.py ~/Downloads/export.zip --sin-briefs
```

A partir de aquí el trabajo es el corpus, y es donde se decide el resultado:
[Dataset](dataset.md).

## 7. Tu system prompt

`pipelines/escribe-como-yo/system_prompt.txt` viene como plantilla con huecos
`<ASÍ>`. Rellénalos antes del primer entrenamiento de verdad.

Dos cosas que conviene saber:

- El system entra en **cada ejemplo de entrenamiento**, así que cambiarlo cambia
  el `train.jsonl` aunque el snapshot sea el mismo. Por eso el run registra su
  sha256.
- El mismo texto tiene que ir en el `SYSTEM` del Modelfile al desplegar. Servir
  con otro system degrada el modelo en silencio; el exportador lo coge del
  propio run para que no puedan desincronizarse.

## 8. Primer entrenamiento

Con el corpus en la tabla y curado:

```bash
# a mano
.venv-lakehouse/bin/python pipelines/escribe-como-yo/03_monta_dataset.py data/dataset
.venv/bin/python pipelines/escribe-como-yo/04_entrena.py data/dataset outputs/run-001 \
    --solo-post --nota "primer run real"

# o por CI, que es la vía normal
gh workflow run entrena-lote -f snapshot=<id>
```

Luego, [Evaluación](evaluacion.md).

## Qué falla normalmente la primera vez

| Síntoma | Causa |
|---|---|
| `NoSuchTableError` al montar el dataset | No has ingerido nada aún, o `LAKEHOUSE_DIR` apunta a otro sitio que cuando ingeriste |
| El 02 se queda colgado | El modelo de los briefs tiene el razonamiento activado: quema miles de tokens y agota el timeout. Se apaga en la config de LiteLLM |
| `CUDA out of memory` a mitad de la evaluación | Ollama tiene un modelo cargado. Desalójalo antes de entrenar (los jobs de CI lo hacen solos) |
| El adaptador no cambia nada | Pocos pasos de optimizador: con corpus pequeño hay que bajar el batch efectivo. Ver [Entrenamiento](entrenamiento.md) |
