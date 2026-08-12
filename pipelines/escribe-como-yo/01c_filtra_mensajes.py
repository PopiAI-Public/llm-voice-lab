#!/usr/bin/env python3
"""Extrae pares (mensaje recibido → respuesta mía) de los DM del export.

Entrada: messages.csv del export de LinkedIn.
Salida: JSONL {"fecha", "brief", "post"} — el turno del interlocutor va en
`brief` y mi respuesta en `post`, que es el mismo esquema que usan los posts:
la loss cae solo sobre lo mío (`--solo-post`) y el mensaje ajeno es contexto.

Por qué esta fuente: si el modelo vive en un chatbot, esta es la distribución
real de esa tarea, y aquí el problema factual se cae solo — los hechos los pone
el interlocutor en su mensaje, así que no hay hueco que rellenar inventando.

Lo que NO entra:
  - respuestas cortas de cortesía, que no son escritura
  - todo mensaje con importes, facturas, IBAN, teléfonos o emails: con un
    corpus pequeño hay memorización literal, y un chatbot que suelta el
    presupuesto de un cliente hace más daño que uno que escribe flojo
  - mensajes de terceros como target: solo son contexto, nunca se entrenan
"""
import argparse
import csv
import json
import os
import re
from collections import defaultdict

MIN_CARACTERES = 80
MAX_CONTEXTO = 600  # los reclutadores mandan parrafadas; el contexto se recorta

SENSIBLE = re.compile(
    r"\b\d{3,}\s*€|\b\d+(?:[.,]\d+)?\s*(?:euros|k€)\b|\bIBAN\b|\bES\d{2}[\s\d]{10,}|"
    r"\b[6-9]\d{8}\b|\b\d{3}[ .-]\d{2}[ .-]\d{2}[ .-]\d{2}\b|"
    r"[\w.+-]+@[\w-]+\.[\w.]+|\bfactura|\bpresupuesto|\bn[oó]mina|\bDNI\b|\bNIF\b|"
    r"\btarifa\b|\bhonorarios\b",
    re.I,
)
URL = re.compile(r"\(?\s*https?://\S+\)?")
CORTESIA = re.compile(
    r"^\s*(?:ok|vale|genial|perfecto|gracias|de nada|hecho|hablamos|un saludo|"
    r"buenas|hola)\W*$",
    re.I,
)

# Entidad que sale en mi respuesta pero no en el mensaje recibido. En un post
# eso es una alucinación; aquí es una fuga — un dato que el modelo solo puede
# haber sacado de memorizar mis conversaciones. Saludar por el nombre de quien
# escribe es seguro (viene en el contexto); nombrar a un cliente que nadie ha
# mencionado, no. El objetivo es que aprenda CÓMO hablo, no QUÉ conté.
ENTIDAD = re.compile(r"\b[A-ZÁÉÍÓÚÑ][\wáéíóúñ]{2,}\b|\b\d+(?:[.,]\d+)?\b")
TRAS_PUNTO = re.compile(r"(?:^|[.!?¡¿:]\s+|\n\s*)")


def entidades_nuevas(respuesta: str, contexto: str) -> list:
    """Entidades de la respuesta que no están en el mensaje recibido."""
    abren_frase = set()
    for m in TRAS_PUNTO.finditer(respuesta):
        sig = ENTIDAD.match(respuesta, m.end())
        if sig:
            abren_frase.add(sig.group(0))
    ctx = contexto.lower()
    return [e for e in ENTIDAD.findall(respuesta)
            if e not in abren_frase and e.lower() not in ctx]


def limpia(texto: str) -> str:
    texto = URL.sub("", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("messages_csv", help="messages.csv del export de LinkedIn")
    ap.add_argument("salida_jsonl", help="JSONL de pares {fecha, brief, post}")
    ap.add_argument("--yo", default=os.environ.get("AUTOR", ""),
                    help="tu nombre exacto tal como aparece en la columna FROM "
                         "del export (o la variable de entorno AUTOR)")
    ap.add_argument("--min-caracteres", type=int, default=MIN_CARACTERES)
    ap.add_argument("--max-nuevas", type=int, default=1,
                    help="entidades que la respuesta puede introducir sin estar en el "
                         "mensaje recibido (0 = ninguna). Es el filtro anti-fuga")
    args = ap.parse_args()

    if not args.yo:
        ap.error("hace falta --yo (o la variable AUTOR): sin saber cuáles son tus "
                 "mensajes no se puede separar tu respuesta del turno ajeno")

    with open(args.messages_csv, newline="", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))

    conversaciones = defaultdict(list)
    for f in filas:
        conversaciones[f["CONVERSATION ID"]].append(f)
    for c in conversaciones.values():
        c.sort(key=lambda f: f.get("DATE", ""))

    pares = []
    total = cortos = cortesia = sensibles = fugas = 0
    for c in conversaciones.values():
        for i, mensaje in enumerate(c):
            if mensaje["FROM"].strip() != args.yo or i == 0:
                continue
            previo = c[i - 1]
            if previo["FROM"].strip() == args.yo:
                continue  # dos míos seguidos: no hay turno al que responder
            respuesta = limpia((mensaje.get("CONTENT") or "").strip())
            contexto = limpia((previo.get("CONTENT") or "").strip())
            if not respuesta or not contexto:
                continue
            total += 1
            if len(respuesta) < args.min_caracteres or CORTESIA.match(respuesta):
                cortos += 1 if len(respuesta) < args.min_caracteres else 0
                cortesia += 1 if CORTESIA.match(respuesta) else 0
                continue
            if SENSIBLE.search(respuesta) or SENSIBLE.search(contexto):
                sensibles += 1
                continue
            nuevas = entidades_nuevas(respuesta, contexto)
            if len(nuevas) > args.max_nuevas:
                fugas += 1
                continue
            pares.append({
                "fecha": (mensaje.get("DATE") or "").strip(),
                "brief": contexto[:MAX_CONTEXTO],
                "post": respuesta,
            })

    with open(args.salida_jsonl, "w", encoding="utf-8") as f:
        for p in pares:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    print(f"{len(conversaciones)} conversaciones, {total} respuestas mías con contexto: "
          f"{cortos} cortas fuera, {cortesia} de cortesía fuera, {sensibles} con datos "
          f"sensibles fuera, {fugas} que introducen datos que no estaban en el mensaje "
          f"-> {len(pares)} pares en {args.salida_jsonl}")
    print("Léelos antes de ingerir: son mensajes privados, no un volcado más.")


if __name__ == "__main__":
    main()
