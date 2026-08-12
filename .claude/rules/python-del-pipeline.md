---
paths:
  - "pipelines/**/*.py"
  - "lakehouse/**/*.py"
  - "ci/py/**/*.py"
  - "infra/*.py"
---

# Scripts de Python

- **La fase de dataset corre con el `python3` del sistema**: `00_prepara_export.py`,
  `01*`, `02_genera_briefs.py` y `almacen_s3.py` tienen que funcionar en
  **Python 3.9** y solo con la librería estándar. Nada de dependencias nuevas ahí,
  y nada de sintaxis o alias posteriores a 3.9 (`datetime.UTC`, `tomllib`,
  `itertools.batched`…). Hay tests que lo vigilan.
- **Los imports pesados van dentro de `main()`**, después de validar los
  argumentos: importar unsloth tarda casi un minuto. Por eso `E402` está
  desactivado en ruff — no es un descuido.
- **En `04_entrena.py`, `unsloth` se importa antes que transformers y trl.**
  Los parchea al importarse, y alfabéticamente va el último: el bloque lleva
  `noqa: I001` para que ningún ordenador de imports lo mueva. Si lo tocas,
  comprueba que sigue delante.
- **`ruff --fix` en estos ficheros: revisa el diff antes de aceptarlo.** Ya ha
  roto el orden de ese import y ha "modernizado" código a una versión de Python
  que aquí no existe.
- **Todo lo configurable, por variable de entorno con default sensato**, y
  declarado en `.env.example`: hosts, rutas, nombres de modelo. Nada incrustado.
- Los scripts numerados son pasos de un pipeline manual: cada uno hace una cosa,
  imprime qué ha hecho y termina. No añadas orquestación entre ellos.
- El docstring de cabecera explica **por qué** el script hace lo que hace, y es
  parte de la documentación: si cambias el comportamiento, actualízalo.
