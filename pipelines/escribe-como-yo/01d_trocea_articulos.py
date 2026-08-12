#!/usr/bin/env python3
"""Trocea los artículos del export en pasajes de la longitud de un post.

Entrada: el directorio Articles/ del export (HTML).
Salida: JSONL {"fecha", "post"} — mismo formato que 01, para que 02 le genere
el brief inverso y la ingesta no distinga.

Un artículo entero no sirve como ejemplo: son 2.000 palabras y el objetivo son
posts de 200. Pero trocearlo sí, y el target sigue siendo texto propio palabra
por palabra — la regla de siempre, la entrada es sintética y la salida no.

Fuera: los bloques de código y los pasajes que no se sostienen solos (listas
sueltas, transiciones de una línea). Se agrupan párrafos consecutivos hasta
alcanzar la longitud de un post, sin partir ninguno por la mitad.
"""
import argparse
import html
import json
import re
import zipfile
from html.parser import HTMLParser

MIN_PALABRAS = 120
MAX_PALABRAS = 280

CODIGO = re.compile(
    r"^\s*(?:[$#>]|def |class |import |from |function |const |let |var |npm |pnpm |"
    r"yarn |docker |kubectl |git |curl |\{|\}|</?\w+>|[\w./-]+\.(?:py|ts|tsx|js|json|ya?ml)\b)"
)
SOLO_SIMBOLOS = re.compile(r"^[\W\d_]+$")
# Registro de tutorial: imperativo y primera del plural instructiva. Es voz suya
# igualmente, pero es otro género, y ya vimos que mezclar géneros hace que el
# gradiente promedie hacia el que el modelo base ya sabe escribir.
TUTORIAL = re.compile(
    r"\b(?:vamos a (?:ver|empezar|crear|hacer|configurar)|ejecutamos|abrimos|"
    r"instalamos|a[ñn]adimos|creamos el|nos pedir[áa]|haz clic|ejecuta |instala |"
    r"copia |pega |en el siguiente paso|como podemos ver|a continuaci[óo]n)\b",
    re.I,
)


class Texto(HTMLParser):
    SALTO = {"p", "div", "br", "h1", "h2", "h3", "h4", "li", "blockquote", "tr"}

    def __init__(self):
        super().__init__()
        self.out, self.saltar, self.en_title, self.title = [], False, False, ""

    def handle_starttag(self, t, a):
        if t in ("script", "style", "pre", "code"):
            self.saltar = True          # el código no es prosa suya
        elif t == "title":
            self.en_title = True
        elif t in self.SALTO:
            self.out.append("\n")

    def handle_endtag(self, t):
        if t in ("script", "style", "pre", "code"):
            self.saltar = False
        elif t == "title":
            self.en_title = False
        elif t in self.SALTO:
            self.out.append("\n")

    def handle_data(self, d):
        if self.en_title:
            self.title += d
        elif not self.saltar:
            self.out.append(d)

    def parrafos(self):
        t = html.unescape("".join(self.out))
        t = re.sub(r"[ \t]+", " ", t)
        fuera = re.compile(r"^(Created on|Published on|Last updated)\b")
        return [p.strip() for p in t.split("\n")
                if p.strip() and not fuera.match(p.strip())
                and not CODIGO.match(p.strip()) and not SOLO_SIMBOLOS.match(p.strip())]


def normaliza_titulo(texto: str) -> str:
    return re.sub(r"\W+", "", re.sub(r"^Copy of ", "", texto)).lower()


def es_titulo(parrafo: str, titulo: str) -> bool:
    return bool(titulo) and normaliza_titulo(parrafo) == normaliza_titulo(titulo)


def pasajes(parrafos):
    """Agrupa párrafos consecutivos hasta la longitud de un post."""
    salida, actual, n = [], [], 0
    for p in parrafos:
        palabras = len(p.split())
        if palabras > MAX_PALABRAS:          # párrafo monstruo: va solo
            if actual:
                salida.append("\n\n".join(actual))
                actual, n = [], 0
            salida.append(p)
            continue
        actual.append(p)
        n += palabras
        if n >= MIN_PALABRAS:
            salida.append("\n\n".join(actual))
            actual, n = [], 0
    if actual and n >= MIN_PALABRAS:
        salida.append("\n\n".join(actual))
    return [s for s in salida if MIN_PALABRAS <= len(s.split()) <= MAX_PALABRAS * 2]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("export_zip", help="zip del export de LinkedIn")
    ap.add_argument("salida_jsonl", help="JSONL de pasajes {fecha, post}")
    ap.add_argument("--con-tutorial", action="store_true",
                    help="conservar los pasajes en registro de tutorial paso a paso")
    args = ap.parse_args()

    z = zipfile.ZipFile(args.export_zip)
    nombres = sorted(x for x in z.namelist()
                     if x.startswith("Articles/") and x.endswith(".html"))

    vistos, filas = {}, []
    for n in nombres:
        p = Texto()
        p.feed(z.read(n).decode("utf-8", "replace"))
        pars = p.parrafos()
        if not pars:
            continue
        # el borrador ("Copy of …") y el publicado son el mismo artículo: se
        # comparan por el final, que es idéntico, y gana el más completo
        huella = re.sub(r"\W+", "", " ".join(pars))[-300:].lower()
        fecha = (re.match(r"Articles/Articles/(\d{4}-\d\d-\d\d)", n) or [None, ""])[1]
        if huella in vistos and len(pars) <= len(vistos[huella]["pars"]):
            continue
        vistos[huella] = {"pars": pars, "fecha": fecha, "titulo": html.unescape(p.title).strip()}

    tutoriales = 0
    for v in vistos.values():
        # fuera el título: se cuela como primer párrafo y acaba dentro del
        # primer pasaje, con el "Copy of" del borrador incluido
        pars = [x for x in v["pars"] if not es_titulo(x, v["titulo"])]
        for texto in pasajes(pars):
            if not args.con_tutorial and len(TUTORIAL.findall(texto)) >= 2:
                tutoriales += 1
                continue
            filas.append({"fecha": v["fecha"], "post": texto})

    with open(args.salida_jsonl, "w", encoding="utf-8") as f:
        for r in filas:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"{len(vistos)} artículos únicos de {len(nombres)} ficheros, "
          f"{tutoriales} pasajes de tutorial fuera -> "
          f"{len(filas)} pasajes en {args.salida_jsonl}")
    print("Revísalos: un pasaje de artículo no siempre se sostiene como post.")


if __name__ == "__main__":
    main()
