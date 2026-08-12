---
paths:
  - "docs/**/*.md"
  - "README.md"
  - "*.md"
---

# Documentación

- **`make test` la valida**: enlaces, anclas de sección, ficheros citados,
  órdenes de `make` y variables de entorno. Si añades un documento a `docs/`,
  enlázalo en la tabla del README o el test falla.
- **Explica el porqué, no el qué.** Lo que hace un script se lee en el script;
  lo que no se puede deducir es por qué se hizo así. Ese es el contenido que
  vale la pena escribir.
- **Las decisiones con cicatriz van a `docs/decisiones.md`**, con el síntoma
  primero: quien la lea llegará buscando el síntoma, no la causa.
- **Nada de datos personales** en ejemplos: ni nombres reales, ni empresas, ni
  briefs del corpus. Hay una comprobación anti-secretos, pero no lo pilla todo.
- Referencia las guías oficiales en vez de copiar sus comandos de instalación:
  caducan. Lo que sí conviene escribir es la **orden de verificación**.
- Español, con sus tildes. Los identificadores técnicos, en su idioma original.
