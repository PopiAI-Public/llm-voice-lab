# escribe-como-yo

Fine-tuning con QLoRA para escribir con tu voz a partir de un brief. Un script
por paso, en orden de ejecución.

La documentación completa está en [`docs/`](../../docs/): aquí solo va la
referencia rápida de cada script.

| Script | Qué hace |
|---|---|
| `00_prepara_export.py` | Sube el zip a la capa bruto y encadena 01 y 02 |
| `01_filtra_posts.py` | Filtra y deduplica las publicaciones del export |
| `01b_filtra_comentarios.py` | Comentarios que son escritura, no cortesía |
| `01c_filtra_mensajes.py` | Pares (mensaje recibido → respuesta tuya) de los DM |
| `01d_trocea_articulos.py` | Trocea los artículos en pasajes del tamaño de un post |
| `02_genera_briefs.py` | Brief inverso de cada texto con el modelo local |
| `03_monta_dataset.py` | `train.jsonl` / `val.jsonl` / `version.json` desde un snapshot |
| `04_entrena.py` | El QLoRA, con el run completo en MLflow |
| `05_evalua.py` | Eval a ciegas: base contra afinado, mismos briefs |
| `06_exporta.py` | GGUF fusionado + Modelfile |
| `06b_exporta_adaptador.py` | GGUF del adaptador solo, o fusión con mmap |
| `07_lote.py` | Una tanda de runs en secuencia |
| `diag_adaptador.py` | Diagnóstico del adaptador por la vía vainilla |
| `almacen_s3.py` | Cliente S3 (SigV4 sobre stdlib) que usan el 00 y el CI |

Todos aceptan `--help` y el docstring de cabecera explica el porqué de lo que
hacen.

## Ficheros de configuración

| Fichero | Qué es |
|---|---|
| `system_prompt.txt` | **Plantilla con huecos.** Rellénala antes del primer entrenamiento real |
| `briefs_eval.txt` | Set de evaluación. Sustitúyelo por los tuyos, escritos a mano |
| `briefs_medicion_*.txt` | Sets para medir conductas concretas: anclaje a datos, rechazo, chat |
| `experimentos/*.txt` | Recetas de tanda, un run por línea |
| `requirements-entreno.lock` | El entorno de entrenamiento, congelado |

El system prompt entra en cada ejemplo de entrenamiento y tiene que ser el mismo
que se sirva en producción. Ver [Despliegue](../../docs/despliegue.md).

## Los dos entornos

```bash
make venv-lakehouse   # para el 03 y todo lo que toca la tabla
make venv-entreno     # para el 04, 05, 06 y 07 — necesita GPU
```

Los scripts 00, 01x y 02 van con la librería estándar: no necesitan entorno.
