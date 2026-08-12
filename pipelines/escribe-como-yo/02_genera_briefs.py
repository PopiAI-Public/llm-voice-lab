#!/usr/bin/env python3
"""Genera el brief inverso de cada post con el modelo local.

Para cada post pide la consigna de 1–3 líneas de la que podría haber salido
(tema, ángulo, intención — sin copiar frases). Reanudable: si el fichero de
salida ya existe, continúa donde se quedó.

Habla la API OpenAI (/v1/chat/completions), que sirven tanto Ollama como
LiteLLM: en el server el 11434 es LiteLLM con Ollama detrás; en el portátil
es Ollama directo. Host en LLM_HOST (por defecto http://localhost:11434);
API key opcional en LLM_API_KEY.
"""
import argparse
import json
import os
import re
import urllib.request

PROMPT = (
    "Este post de LinkedIn ya está publicado:\n\n---\n{post}\n---\n\n"
    "Escribe la consigna breve de la que podría haber salido, tal como el autor "
    "se la apuntaría a sí mismo antes de escribir.\n"
    "Formato exacto: \"Post sobre <tema>. Ángulo: <ángulo>.\" y, solo si aporta, "
    "una tercera frase corta con la intención o el tono.\n"
    "Máximo 40 palabras. No copies frases del post. Prohibido empezar por "
    "\"Genera\", \"Crea\", \"Redacta\" o \"Escribe\", y prohibida la palabra \"contenido\".\n"
    "Ejemplo del estilo esperado: \"Post sobre los backups que nadie prueba. "
    "Ángulo: la restauración es el backup de verdad. Tono de experiencia propia.\"\n"
    "Responde únicamente con la consigna, sin comillas ni preámbulo."
)

# Un comentario responde a algo que no está en el corpus: el brief tiene que
# sostener ese contexto, porque en inferencia es lo único que el modelo recibe.
# Es el género del brief 19 de briefs_eval.txt.
PROMPT_COMENTARIO = (
    "Este es un comentario que el autor escribió respondiendo a la publicación "
    "de otra persona:\n\n---\n{post}\n---\n\n"
    "Escribe la consigna breve de la que podría haber salido, tal como el autor "
    "se la apuntaría antes de responder. La consigna debe decir a qué responde, "
    "porque quien la lea no habrá visto la publicación original.\n"
    "Formato exacto: \"Post sobre <a qué responde>. Ángulo: <lo que él aporta>.\" "
    "y, solo si aporta, una tercera frase corta con la intención o el tono.\n"
    "Máximo 40 palabras. No copies frases del comentario. No inventes nombres de "
    "personas ni de empresas que no aparezcan. Prohibido empezar por \"Genera\", "
    "\"Crea\", \"Redacta\" o \"Escribe\", y prohibida la palabra \"contenido\".\n"
    "Ejemplo del estilo esperado: \"Post apoyando un artículo sobre agentes que "
    "impresionan en demo y no aguantan en producción. Ángulo: coincido y añado lo "
    "mío, sin evaluación en el bucle la demo no llega a ningún sitio.\"\n"
    "Responde únicamente con la consigna, sin comillas ni preámbulo."
)

MAX_CARACTERES_BRIEF = 300

# El generador repite siempre los mismos defectos: pega el recuento de palabras,
# escribe mal "Ángulo" y remata con una coletilla de plantilla ("Tono: …") que
# no aparece ni una vez en briefs_eval.txt — los que se escriben a mano y son la
# distribución real de inferencia. Se limpian aquí y no en un script aparte,
# que ya van tres veces.
RECUENTO = re.compile(r'\s*[("]*\(?\d+\s*palabras\)?[")]*\s*$', re.I)
ANGULO_MAL = re.compile(r"\b[AÁ]\s?n[a-záéíóú]{1,5}o\b(?=\s*:)", re.I)
COLETILLA = re.compile(
    r"\s*(?:Tonos?|Intención|Intento|Enfoque|Objetivo|Propósito|Impresión)\b[^.]*\.?\s*$",
    re.I | re.M,
)


def sanea(brief: str) -> str:
    limpio = RECUENTO.sub("", brief.strip()).rstrip('" ').strip()
    limpio = ANGULO_MAL.sub("Ángulo", limpio)
    limpio = COLETILLA.sub("", limpio).strip()
    return limpio or brief.strip()


def pide_brief(host: str, api_key: str, modelo: str, post: str, tipo: str = "post") -> str:
    plantilla = PROMPT_COMENTARIO if tipo == "comentario" else PROMPT
    cuerpo = json.dumps(
        {
            "model": modelo,
            "messages": [{"role": "user", "content": plantilla.format(post=post)}],
            # el brief no necesita razonamiento, y con él activado los qwen3.x
            # queman miles de tokens pensando y agotan el timeout
            "reasoning_effort": "none",
        }
    ).encode("utf-8")
    cabeceras = {"Content-Type": "application/json"}
    if api_key:
        cabeceras["Authorization"] = f"Bearer {api_key}"
    # Reintentar si llega vacío (modelos con razonamiento) o demasiado largo;
    # tras 3 intentos, quedarse con el candidato más corto.
    candidatos = []
    for _ in range(3):
        peticion = urllib.request.Request(
            f"{host}/v1/chat/completions", data=cuerpo, headers=cabeceras
        )
        with urllib.request.urlopen(peticion, timeout=300) as resp:
            contenido = json.load(resp)["choices"][0]["message"]["content"].strip()
        # el modelo a veces envuelve la consigna en comillas pese al prompt
        contenido = sanea(contenido.strip('"“”').strip())
        if contenido and len(contenido) <= MAX_CARACTERES_BRIEF:
            return contenido
        if contenido:
            candidatos.append(contenido)
    if candidatos:
        return min(candidatos, key=len)
    raise RuntimeError(f"content vacío tras 3 intentos para el post: {post[:80]}…")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("posts_jsonl", help="salida de 01_filtra_posts.py")
    ap.add_argument("salida_jsonl", help="JSONL de pares {fecha, post, brief}")
    ap.add_argument("--modelo", default=os.environ.get("MODELO_BRIEFS", "qwen3.5:4b"),
                    help="modelo que escribe el brief inverso (env MODELO_BRIEFS)")
    ap.add_argument("--limite", type=int, help="procesar solo los N primeros (para probar)")
    ap.add_argument("--tipo", choices=["post", "comentario"], default="post",
                    help="comentario usa la plantilla que explica a qué se responde")
    args = ap.parse_args()

    host = os.environ.get("LLM_HOST", "http://localhost:11434").rstrip("/")
    api_key = os.environ.get("LLM_API_KEY", "")

    with open(args.posts_jsonl, encoding="utf-8") as f:
        posts = [json.loads(linea) for linea in f]
    if args.limite:
        posts = posts[: args.limite]

    hechos = 0
    if os.path.exists(args.salida_jsonl):
        with open(args.salida_jsonl, encoding="utf-8") as f:
            hechos = sum(1 for _ in f)
        if hechos:
            print(f"{args.salida_jsonl} ya tiene {hechos} briefs, continúo desde ahí")

    with open(args.salida_jsonl, "a", encoding="utf-8") as f:
        for i, p in enumerate(posts[hechos:], start=hechos + 1):
            p["brief"] = pide_brief(host, api_key, args.modelo, p["post"], args.tipo)
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i}/{len(posts)}] {p['brief'].splitlines()[0][:80]}", flush=True)

    print(f"listo: {args.salida_jsonl}")


if __name__ == "__main__":
    main()
