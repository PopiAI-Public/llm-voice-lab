---
paths:
  - "ci/**"
  - ".github/workflows/**"
  - ".gitlab-ci.yml"
---

# CI

- **La lógica vive en `ci/*.sh`.** Los YAML de las dos forjas solo traducen sus
  inputs a variables de entorno y llaman al script. Si te encuentras escribiendo
  un `run:` de más de tres líneas, va al script.
- **Un job son tres ficheros**: `ci/<nombre>.sh`, `.github/workflows/<nombre>.yml`
  y una entrada en `.gitlab-ci.yml`. Hay un test que comprueba la paridad.
- **Los inputs se pasan por `env:`, nunca interpolados dentro del `run:`**, y el
  script los valida con `valida`/`valida_run`/`valida_clave_s3` antes de usarlos.
- **Cada job comprueba sus requisitos al empezar** (`exige_gpu`, `exige_mlflow`,
  `exige_lakehouse_escritura`…). Falla pronto y con el nombre de lo que falta:
  descubrirlo veinte minutos después, instalando torch, es tiempo tirado.
- **Las credenciales viven en el entorno del runner**, no como secrets de la
  forja: dan acceso al corpus.
- **Nada del corpus puede acabar en los logs.** El dato viaja por el bucket, no
  por la salida de un job.
- Los jobs con GPU comparten cola (`concurrency` / `resource_group`): dos a la
  vez se matan entre ellos.
- Prueba un job ejecutando su script directamente con las variables puestas; no
  hace falta lanzarlo en la forja.
