# Requisitos

Qué hace falta tener instalado antes de [ponerlo en marcha](puesta-en-marcha.md),
según hasta dónde quieras llegar.

| Quieres… | Necesitas |
|---|---|
| Tratar el export y preparar el corpus | `python3` (3.9+) y `git` |
| Levantar la infraestructura | Docker con el plugin de compose |
| Generar los briefs | Lo anterior + una GPU con el toolkit de NVIDIA, o un modelo servido en otra máquina |
| Entrenar, evaluar y exportar | Todo lo anterior + `uv` + GPU NVIDIA con 12 GB |
| Lanzar los jobs desde CI | Todo lo anterior + un runner propio y `gh` o `glab` |

Aquí no se reproducen las instrucciones de instalación: caducan y las oficiales
están mejor mantenidas. Va el enlace de cada una, y **la orden con la que
compruebas que ha quedado bien**, que es la parte que suele faltar.

## Python

La fase de dataset va con la librería estándar y usa el `python3` del sistema:
en macOS y en cualquier Linux reciente ya está. El suelo es **3.9**.

```bash
python3 --version
```

Los entornos del lakehouse y del entrenamiento son 3.12 y los crea `uv` por su
cuenta: no tienes que instalar ese Python a mano.

## Docker

- **Linux (el servidor)**: [Docker Engine](https://docs.docker.com/engine/install/),
  y después los [pasos posteriores a la instalación](https://docs.docker.com/engine/install/linux-postinstall/#manage-docker-as-a-non-root-user)
  para usarlo sin `sudo`. Sin eso, el `make infra-*` te pedirá contraseña a cada paso.
- **macOS o Windows (el portátil)**: [Docker Desktop](https://docs.docker.com/desktop/).

Hace falta el **plugin de compose** (`docker compose`, sin guion), que viene con
las instalaciones actuales de las dos:

```bash
docker compose version
```

## GPU: driver y toolkit de NVIDIA

Son **dos cosas distintas** y las dos hacen falta para el perfil `gpu` y para
todos los jobs que entrenan:

1. El **driver de NVIDIA** en el host — [guía de instalación](https://docs.nvidia.com/datacenter/tesla/tesla-installation-notes/index.html).
   En Ubuntu, lo habitual es instalarlo desde los repositorios de la
   distribución (`ubuntu-drivers devices` te dice cuál toca).
2. El **NVIDIA Container Toolkit**, que es lo que permite a un contenedor ver la
   GPU — [guía de instalación](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
   Después de instalarlo hay que configurar el runtime de Docker
   (`nvidia-ctk runtime configure --runtime=docker`) y reiniciar Docker; viene
   en esa misma guía.

Comprobación, en este orden — si falla la primera, el problema es el driver; si
falla la segunda, es el toolkit o la configuración del runtime:

```bash
nvidia-smi                                                    # el host ve la GPU
docker run --rm --runtime=nvidia --gpus all ubuntu nvidia-smi # un contenedor también
```

> **Docker Desktop en macOS y Windows no da acceso a GPU NVIDIA.** El perfil
> `gpu` del compose, y por tanto entrenar, evaluar y exportar, es cosa de una
> máquina Linux con la tarjeta puesta. En el portátil se trabaja el corpus y se
> lanzan los jobs; el trabajo pesado ocurre en la otra máquina.

## uv

Gestor de entornos y paquetes de Python; lo usan `make venv-*` y todos los jobs
de CI (que lo instalan solos si no está) —
[instalación](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv --version
```

Las órdenes del repo usan `--python-preference only-managed`, que funciona desde
las versiones antiguas. Si ves guías por ahí con `--managed-python`, ese es el
equivalente moderno y solo existe desde `uv 0.6`.

## Utilidades

- **make** — los atajos del repo. En Linux viene en `build-essential`; en macOS,
  con las Command Line Tools de Xcode (`xcode-select --install`).
- **git** — para clonar el repo y porque el job de calidad lo usa para saber qué
  está versionado.
- **gh** ([GitHub CLI](https://cli.github.com/)) o **glab**
  ([GitLab CLI](https://gitlab.com/gitlab-org/cli)) — para lanzar los jobs desde
  la terminal. Opcionales: también se lanzan desde la web.
- **shellcheck** — opcional; si está, el job de calidad revisa los scripts de CI.

## Si vas a usar el CI

Los jobs pesados corren en un runner tuyo, no en los alojados de la forja: hacen
falta la GPU, el warehouse montado y las credenciales del almacén.

- [Runner self-hosted de GitHub](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners)
- [GitLab Runner](https://docs.gitlab.com/runner/install/)

Lo que ese runner tiene que tener en su entorno —variables, montajes y
permisos— está en [CI](ci.md#requisitos-del-runner).

## Comprobación de conjunto

Con todo instalado y el `.env` puesto:

```bash
make infra-up
make infra-check
```

`infra-check` verifica que las bases de datos aceptan tu usuario y contraseña,
que MLflow responde y que el bucket está accesible. Que los contenedores estén
"healthy" no garantiza ninguna de las tres.
