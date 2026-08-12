#!/usr/bin/env python3
"""Filtra los comentarios del export de LinkedIn como material de entrenamiento.

Entrada: Comments.csv (columna Message).
Salida: JSONL con {"fecha", "post"}, un comentario por línea — mismo formato que
01_filtra_posts.py, para que 02 y la ingesta no distingan.

Un comentario largo tuyo es texto propio, y de eso va el corpus: el post es lo
único que se entrena. Pero la mayoría de comentarios no son escritura, son
cortesía — y esos enseñan justo la voz reactiva que se cura fuera del corpus de
posts. Fuera, por tanto: los cortos (<MIN_CARACTERES) y los que empiezan por
agradecimiento o felicitación sin decir nada propio.

El género es el del brief 19 de briefs_eval.txt ("post apoyando un artículo…
coincido y añado lo mío"), así que 02 debe generar sus briefs con --tipo
comentario. Como todo lo demás, pasa por cura antes de entrenar.
"""
import argparse
import csv
import json
import re

MIN_CARACTERES = 250
MIN_PALABRAS = 45  # ya limpio de menciones y enlaces

# Cortesía: agradece o felicita en la apertura. Solo descarta si además no
# sostiene nada propio (TESIS), porque muchos comentarios buenos abren dando
# las gracias y siguen con el argumento.
CORTESIA = re.compile(
    r"(?:mil\s+)?(?:gracias|enhorabuena|felicidades|felicitaciones|"
    r"gran\s+(?:post|artículo)|buen[ií]simo|crack|top|brutal|"
    r"me\s+encanta|qué\s+bueno|genial|un\s+abrazo)\b",
    re.I,
)
# Marcas de que hay algo suyo dentro: opinión en primera persona o estructura
TESIS = re.compile(
    r"\b(?:creo|pienso|en\s+mi\s+experiencia|bajo\s+mi\s+experiencia|yo\s+"
    r"(?:diría|creo|haría|uso|prefiero)|nosotros|el\s+problema|la\s+clave|"
    r"depende|matiz|sin\s+embargo|aunque|resumen)\b",
    re.I,
)
# LinkedIn deja la mención como texto al principio: "Nombre Apellido +1000 a esto"
MENCION_INICIAL = re.compile(
    r"^\s*(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ.]*\s+){1,3}[A-ZÁÉÍÓÚÑ][\wáéíóúñ.]*\s*[,:!]?\s+"
)
# Nombre y apellido en mitad del texto: el modelo ya alucina atribuciones cuando
# el brief no las da, y estos ejemplos enseñan exactamente eso.
NOMBRE_PROPIO = re.compile(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\b")
URL = re.compile(r"\(?\s*https?://[^\s)]+\)?")
EMOJI = re.compile(
    "[" "\U0001F300-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF"
    "\U0000FE0F" "\U00002B00-\U00002BFF" "]"
)


def limpia(texto: str) -> str:
    """Deja el comentario como el resto del corpus: sin menciones ni enlaces.

    En inferencia no hay nadie a quien mencionar ni enlace que pegar — el brief
    es lo único que entra. Un comentario que arranca nombrando a alguien enseña
    a abrir por un nombre que el modelo tendrá que inventarse.
    """
    # el export escapa las comillas del texto; la barra suelta parte palabras
    # ("\turnos" -> " urnos") si se trata como tabulador
    texto = texto.replace('\\"', '"').replace("\\", "")
    texto = URL.sub("", texto)
    texto = MENCION_INICIAL.sub("", texto, count=1)
    texto = EMOJI.sub("", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    texto = texto.strip()
    # el export pierde alguna comilla de apertura y deja la de cierre suelta
    # ("alta complejidad"); un texto sin comillas es coherente, uno con una
    # comilla huérfana parece corrupto y eso sí se aprende
    if texto.count('"') % 2:
        texto = texto.replace('"', "")
    # quitar la mención deja el comentario abriendo en minúscula, y un post no
    # empieza así: se recupera la mayúscula inicial, sin tocar nada más
    if texto and texto[0].islower():
        texto = texto[0].upper() + texto[1:]
    return texto


def normaliza(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().lower()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("comments_csv", help="Comments.csv del export de LinkedIn")
    ap.add_argument("salida_jsonl", help="JSONL de comentarios filtrados")
    ap.add_argument("--min-caracteres", type=int, default=MIN_CARACTERES)
    ap.add_argument("--con-nombres", action="store_true",
                    help="conservar los comentarios que citan a una persona por nombre")
    args = ap.parse_args()

    comentarios = []
    vistos = set()
    total = cortos = cortesia = nombres = duplicados = 0
    with open(args.comments_csv, newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            crudo = (fila.get("Message") or "").strip()
            if not crudo:
                continue
            total += 1
            if len(crudo) < args.min_caracteres:
                cortos += 1
                continue
            texto = limpia(crudo)
            # tras quitar mención y enlaces, lo que quede tiene que ser escritura
            if len(texto.split()) < MIN_PALABRAS:
                cortos += 1
                continue
            if CORTESIA.search(texto[:90]) and not TESIS.search(texto):
                cortesia += 1
                continue
            if not args.con_nombres and NOMBRE_PROPIO.search(texto):
                nombres += 1
                continue
            clave = normaliza(texto)
            if clave in vistos:
                duplicados += 1
                continue
            vistos.add(clave)
            comentarios.append({"fecha": (fila.get("Date") or "").strip(), "post": texto})

    with open(args.salida_jsonl, "w", encoding="utf-8") as f:
        for c in comentarios:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(
        f"{total} comentarios con texto: {cortos} cortos fuera, {cortesia} de cortesía fuera, "
        f"{nombres} con nombres propios fuera, {duplicados} duplicados fuera "
        f"-> {len(comentarios)} guardados en {args.salida_jsonl}"
    )
    print("Revísalos antes de ingerir: son material de entrenamiento, no un volcado.")


if __name__ == "__main__":
    main()
