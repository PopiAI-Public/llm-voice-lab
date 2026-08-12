# Infraestructura

Todo está en `infra/docker-compose.yml`. Se levanta desde la raíz del repo:

```bash
make infra-up        # Postgres + MLflow + RustFS
make infra-up-gpu    # además Ollama + LiteLLM
make infra-check     # comprueba que están usables, no solo levantados
make infra-down      # para todo; los datos siguen en volumes/
make infra-logs      # seguir los logs
```

O a mano, que es lo mismo:

```bash
docker compose -f infra/docker-compose.yml --env-file .env up -d
```

## Los servicios

| Servicio | Puerto (host) | Para qué | Perfil |
|---|---|---|---|
| `postgres` | 5432 | Backend de MLflow y catálogo del lakehouse | por defecto |
| `mlflow` | 5000 | Tracking de runs y artifact store | por defecto |
| `rustfs` | 9000 (API), 9001 (consola) | Almacén S3: capa bruto y tránsito | por defecto |
| `ollama` | 11435 | Sirve los modelos locales | `gpu` |
| `litellm` | 11434 | API OpenAI-compatible por delante de Ollama | `gpu` |

Los puertos salen del `.env`, por si alguno choca con algo que ya tengas.

### Postgres

Dos bases, creadas al primer arranque por `infra/postgres/init/01-bases.sql`:

- `mlflow` — runs, parámetros, métricas. **No** los artefactos.
- `iceberg` — el catálogo del lakehouse: punteros a los metadatos de las tablas.
  Los datos no están aquí, están en `LAKEHOUSE_DIR`.

Las crea `POSTGRES_USER`, que queda como dueño de ambas: **ese mismo usuario y
contraseña sirven para las dos**, y son los que usan MLflow (en su
`--backend-store-uri`) y PyIceberg (en `LAKEHOUSE_CATALOGO`).

Está expuesto en el host porque el catálogo se abre desde procesos que no son
contenedores: los venvs del pipeline hablan con él directamente. MLflow, en
cambio, lo alcanza por el nombre de servicio dentro de la red de compose.

`LAKEHOUSE_CATALOGO` se deriva de `POSTGRES_USER`, `POSTGRES_PASSWORD` y
`POSTGRES_PUERTO` en el `.env` para que no puedan desincronizarse. La
contrapartida es que la contraseña no puede llevar `@ : / ? #` ni espacios sin
escapar: va dentro de una URI y la parten.

Sin `LAKEHOUSE_CATALOGO` en el entorno, el código cae a un SQLite dentro del
warehouse. Funciona para trabajar solo; con Postgres hay escritores concurrentes
de verdad.

> El script de inicialización **solo se ejecuta con el volumen vacío**. Si
> cambias la contraseña después, Postgres conserva la antigua: hay que
> cambiarla con `ALTER USER` o recrear el volumen con `down -v` (que borra los
> runs). Y si alguna vez ese script falla, el contenedor arranca igualmente sin
> las bases — por eso existe `make infra-check`.

### MLflow

La imagen oficial no trae el driver de PostgreSQL, así que se hornea en
`infra/mlflow/Dockerfile` en vez de instalarlo en cada arranque.

El artifact store es un **bind mount** (`MLFLOW_ARTIFACTS_DIR`), no un volumen
con nombre, y esto importa: los jobs de CI escriben los adaptadores **directos a
ese directorio** en lugar de subirlos por HTTP. Un adaptador son ~170 MB y un
GGUF varios gigas; cualquier proxy o CDN por delante corta esas subidas, y el
fallo aparece al final del entrenamiento, cuando ya has gastado la GPU.

Por la misma razón, `MLFLOW_TRACKING_URI` apunta al puerto directo y no a un
dominio detrás de un proxy. Si quieres una GUI accesible desde fuera, pon el
proxy **solo para la interfaz** y deja que los entrenamientos hablen por el
puerto.

### RustFS

Almacén S3 de un nodo. Sirve para dos cosas:

- **Capa bruto**: `raw/<fuente>/<fecha>/export.zip`, con versionado de objetos
  activado. El export jamás se edita.
- **Tránsito**: `trabajo/…`, para mover el corpus y las evaluaciones entre la
  máquina del laboratorio y donde tú leas. Nada de eso pasa por los logs ni por
  los artifacts de la forja.

El contenedor corre como UID 10001 y necesita ser dueño de su directorio; de eso
se encarga `make infra-init`.

Vale cualquier almacén compatible con S3: el cliente del pipeline
(`almacen_s3.py`) habla SigV4 con la librería estándar y acepta también nombres
`RUSTFS_*` como alias de `S3_*`. Para usar MinIO, cambia la imagen y las
variables del servicio; el resto del repo no se entera.

### Ollama y LiteLLM (perfil `gpu`)

Ollama queda en el **11435** y LiteLLM ocupa el 11434, que es el puerto clásico:
así cualquier cliente OpenAI-compatible apunta a la pasarela sin cambiar nada.
Esa distinción aparece en dos variables distintas y no son intercambiables:

- `LLM_HOST` → la pasarela, es a quien se le piden los briefs.
- `OLLAMA_NATIVO` → Ollama de verdad, es a quien hay que **desalojar la VRAM**
  antes de entrenar.

**La GPU la usa solo Ollama.** LiteLLM es un proxy HTTP: no carga modelos, no
necesita CUDA y no reserva dispositivo ninguno. Si alguna vez parece que LiteLLM
"va lento por la GPU", el problema está detrás, en Ollama.

#### Cómo se le da la GPU

Con la reserva estándar de compose:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```

Esa reserva **no es decorativa y no degrada elegantemente**: si el host no puede
dar el dispositivo, Docker se niega a arrancar el contenedor con
`could not select device driver "nvidia" with capabilities: [[gpu]]`. Es una
buena noticia — significa que nadie acaba sirviendo por CPU durante semanas sin
enterarse. Si ves ese error, el problema es el driver o el container toolkit:
[Requisitos](requisitos.md#gpu-driver-y-toolkit-de-nvidia).

#### Los dos ajustes de VRAM que no vienen bien por defecto

| Variable | Aquí | Por defecto en Ollama |
|---|---|---|
| `OLLAMA_MAX_LOADED_MODELS` | 1 | 3 por GPU |
| `OLLAMA_NUM_PARALLEL` | 1 | 1 (pero conviene fijarlo) |
| `OLLAMA_KEEP_ALIVE` | 5m | 5m |

El primero importa de verdad: con tres modelos cargables a la vez y una tarjeta
de 12 GB, el segundo modelo de 8B ya no cabe entero. Ollama entonces lo reparte
o encola peticiones, y lo que quede libre no da para entrenar. Uno cada vez, que
es como se usa este laboratorio.

El segundo multiplica el contexto reservado por cada petición concurrente. Aquí
los briefs se piden en fila, así que no hay nada que ganar y sí memoria que
perder.

Con una sola GPU no caben servir y entrenar a la vez. Los jobs de CI vacían la
VRAM entera antes de cargar nada; `OLLAMA_KEEP_ALIVE` limita cuánto se queda un
modelo residente si nadie lo usa.

#### Comprobar que de verdad va por GPU

`make infra-check` lo hace por ti cuando el perfil está levantado. A mano:

```bash
# 1. el contenedor ve la tarjeta
docker compose -f infra/docker-compose.yml --env-file .env exec ollama nvidia-smi

# 2. y la usa: con un modelo cargado, size_vram > 0 significa que está en la
#    tarjeta. Si sale 0, se está sirviendo por CPU.
curl -s $OLLAMA_NATIVO/api/ps | python3 -m json.tool
```

`size_vram` a 0 con `size` alto es exactamente el síntoma de "arrancó sin GPU":
funciona, responde, y va diez veces más lento de lo que debería.

Los modelos que sirve LiteLLM se declaran en `infra/litellm/config.yaml`. La
entrada de tu afinado devuelve 404 hasta que lo crees con
[`exporta-gguf`](despliegue.md): es lo esperado.

## Volúmenes y copias

| Ruta | Qué guarda | ¿Se puede perder? |
|---|---|---|
| `volumes/rustfs/` | Capa bruto: los exports originales | **No.** Es lo único irreemplazable junto con la tabla |
| `LAKEHOUSE_DIR` | La tabla Iceberg: corpus curado y su historial | **No.** La cura son horas de trabajo humano |
| `volumes/mlflow/` | Adaptadores y GGUF | Duele: cada adaptador son horas de GPU |
| Volumen `postgres` | Runs, métricas y el catálogo | Duele: sin el catálogo hay que recuperar la tabla a mano |
| Volumen `ollama` | Modelos descargados | Sí, se vuelven a bajar |

Las dos primeras filas son las que tienen que entrar en tu copia de seguridad.
`volumes/` está en el `.gitignore`: nada de esto se versiona en git.

## Red

Nada de este compose está pensado para internet. Son servicios de red local, sin
autenticación entre ellos:

- MLflow no lleva auth. Si lo publicas, ponle una delante.
- La consola de RustFS y el Postgres tampoco deberían salir del segmento local.
- El único secreto que sale de tu red es `HF_TOKEN`, y es justo para hablar con
  Hugging Face.

TLS, autenticación y exposición son cosa de tu infraestructura (un proxy inverso
por delante), no de este repo.
