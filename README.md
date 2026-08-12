# llm-voice-lab

Laboratorio para afinar un modelo de lenguaje **con tu propia voz** a partir de
tu material escrito, en tu hardware, con trazabilidad completa.

Le das un brief de una a tres líneas y te devuelve un borrador que suena a ti.
El pipeline completo —desde el export en bruto hasta el modelo servido— cabe en
una máquina con una GPU de 12 GB.

```
brief ──► modelo afinado ──► borrador con tu voz
          (Qwen3 8B + LoRA entrenado con tus textos)
```

## Qué hay aquí, exactamente

- Un **pipeline de datos** que convierte un export de LinkedIn en un corpus de
  pares `brief → texto`, con el brief generado por un modelo local (brief
  inverso) y el texto siempre tuyo.
- Un **lakehouse mínimo** (Iceberg sobre disco, sin Spark) donde el corpus vive
  versionado: cada operación de cura deja un snapshot, y se entrena desde un
  snapshot concreto.
- Un **entrenamiento QLoRA** con registro completo en MLflow: hiperparámetros,
  versión del dataset, métricas por época y el adaptador como artefacto.
- Una **evaluación a ciegas** que compara base contra afinado con los mismos
  briefs, para que el veredicto lo dé un humano leyendo y no una métrica.
- Un **despliegue** a GGUF + Ollama, y publicación del adaptador en Hugging Face.
- La **infraestructura** en un `docker compose` y los **dos CI** (GitHub Actions
  y GitLab) ejecutando exactamente los mismos scripts.

Lo que **no** hay: datos. El repo trae un export sintético para ensayar el
pipeline entero sin tocar nada tuyo.

## Arranque rápido

```bash
cp .env.example .env      # y rellena lo tuyo: ver docs/puesta-en-marcha.md
make infra-init           # directorios de los volúmenes
make infra-up             # Postgres + MLflow + RustFS
make bucket               # crea el bucket y le activa el versionado
make infra-check          # comprueba que todo está usable, no solo levantado

# ensayo sin tocar tus datos: el fixture sintético llega hasta posts filtrados
make dataset-fixture
```

Para el ciclo completo (briefs, entrenamiento, eval, despliegue) hacen falta GPU
y modelos locales: `make infra-up-gpu` y [docs/puesta-en-marcha.md](docs/puesta-en-marcha.md).

## La documentación

| Documento | Para qué |
|---|---|
| [Requisitos](docs/requisitos.md) | Qué instalar antes de empezar, y cómo comprobarlo |
| [Arquitectura](docs/arquitectura.md) | Cómo encajan las piezas y por qué están así |
| [Puesta en marcha](docs/puesta-en-marcha.md) | De repo clonado a primer entrenamiento |
| [Flujo de trabajo](docs/flujo-de-trabajo.md) | Cómo se usa el repo día a día, y cómo se le añaden cosas |
| [Infraestructura](docs/infraestructura.md) | Los servicios del compose, puertos, volúmenes, red |
| [Dataset](docs/dataset.md) | Del export al corpus: filtrado, briefs, cura y ampliación |
| [Entrenamiento](docs/entrenamiento.md) | Receta, hiperparámetros, MLflow y tandas de experimentos |
| [Evaluación](docs/evaluacion.md) | Eval a ciegas, qué medir y cómo decidir |
| [Despliegue](docs/despliegue.md) | GGUF, Modelfile, Ollama y Hugging Face |
| [CI](docs/ci.md) | Los jobs, los requisitos del runner y cómo lanzarlos |
| [Convenciones](docs/convenciones.md) | Las reglas del repo, y por qué existen |
| [Decisiones](docs/decisiones.md) | Las trampas que ya costaron una tarde |

Si vas a tocar el código, empieza por [Convenciones](docs/convenciones.md) y
[Decisiones](docs/decisiones.md): son las dos que evitan repetir errores.

Si trabajas con un agente de codificación, las reglas duras están en
[AGENTS.md](AGENTS.md) — Claude Code lo carga a través de `CLAUDE.md`, y en
`.claude/` hay reglas por ruta y permisos ya configurados.

## Estructura

```
pipelines/escribe-como-yo/   el pipeline, un script por paso (00 → 07)
lakehouse/                   la tabla Iceberg del corpus y sus herramientas
ci/                          la lógica de los jobs — GitHub y GitLab solo la llaman
infra/                       docker compose y configuración de los servicios
docs/                        la documentación de arriba
data/fixtures/               export sintético para ensayar (lo único versionado de data/)
tests/                       funciones puras del filtrado, firma S3 y contratos del repo
core/                        vacío a propósito: ver Convenciones
```

## Requisitos

- **Fase de dataset**: Python 3.9 o superior y nada más. Los scripts de
  filtrado, los briefs y el cliente S3 van con la librería estándar, y están
  escritos para correr con el `python3` que traiga la máquina.
- **Briefs**: un modelo servido con API OpenAI-compatible (Ollama, LiteLLM).
- **Entrenamiento**: GPU NVIDIA. Con 12 GB entra un modelo de 8B en 4 bits y
  secuencia de 2k, que es la receta por defecto.
- **Infraestructura**: Docker con el plugin de compose. Para el perfil `gpu`,
  además el driver de NVIDIA y su container toolkit.

Qué instalar, con el enlace de cada guía oficial y la orden para comprobar que
ha quedado bien: [Requisitos](docs/requisitos.md). Aviso por delante: Docker
Desktop en macOS y Windows no da acceso a la GPU, así que entrenar es cosa de
una máquina Linux.

## Aviso sobre tus datos

Este pipeline procesa material personal: tus publicaciones, tus comentarios y,
si lo activas, tus mensajes privados. Antes de usarlo con datos reales, lee
[Convenciones](docs/convenciones.md#datos): explica qué se commitea, qué no y
qué filtros existen para que un dato sensible no acabe memorizado en un modelo.

## Autoría y licencia

Escrito por [Luis Miguel Gil Olivert](https://github.com/luismigo91), a partir
del laboratorio de IA local con el que lo usa a diario.

Apache License 2.0 — ver [LICENSE](LICENSE) y [NOTICE](NOTICE). Úsalo, cámbialo
y publica lo que salga; el corpus y la voz que entrenes con él son tuyos, no
míos.
