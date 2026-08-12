@AGENTS.md

# Claude Code

Las instrucciones del proyecto están en `AGENTS.md`, importado arriba, para que
las lean también otros agentes. Aquí solo va lo específico de Claude Code.

## Reglas por ruta

En `.claude/rules/` hay tres reglas que se cargan solo cuando trabajas con los
ficheros que les tocan: los scripts de Python, el CI y la documentación. No
hace falta que las busques; se activan solas al leer un fichero que coincida.

## Cómo trabajar aquí

- **Plan mode antes de tocar `pipelines/escribe-como-yo/04_entrena.py`,
  `06_exporta.py` o `06b_exporta_adaptador.py`.** Son los tres donde un cambio
  aparentemente inocuo se manifiesta horas después, en forma de un adaptador
  malo o un modelo servido que ignora el system prompt.
- **Lee `docs/decisiones.md` antes de "arreglar" algo que parezca raro.** Buena
  parte de lo que parece un descuido es una cicatriz documentada.
- **`make calidad` antes de terminar.** Incluye tests que validan la propia
  documentación: si renombras un fichero o una sección, te avisa.
- Los permisos de `.claude/settings.json` dejan pasar sin preguntar lo que solo
  lee o verifica, y piden confirmación para lo que cuesta GPU, dinero o datos.
