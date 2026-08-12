#!/usr/bin/env python3
"""Genera el fixture sintético data/fixtures/Shares.csv.

Imita un export real de LinkedIn: 101 posts largos únicos (los que deben
sobrevivir al filtro), más posts cortos y duplicados para que 01_filtra_posts.py
tenga algo que filtrar. Determinista: misma semilla, mismo fichero.
"""
import csv
import os
import random

N_POSTS = 101
SEMILLA = 20260731

TEMAS = [
    "el mantenimiento de sistemas que nadie quiere pagar",
    "montar un lakehouse en un server doméstico",
    "el fine-tuning de modelos pequeños en una GPU de consumo",
    "los presupuestos cerrados en proyectos que no lo están",
    "la deuda técnica que se acepta a sabiendas",
    "los backups que nadie prueba hasta que toca",
    "trabajar con clientes que ya vienen quemados de otra consultora",
    "la documentación como parte del entregable",
    "los agentes de IA corriendo en local",
    "el RAG sobre las notas personales",
    "migrar sin parar la producción",
    "cobrar por valor y no por horas",
    "la observabilidad en proyectos pequeños",
    "decir que no a un proyecto",
    "los pipelines de datos que se rompen en silencio",
    "automatizar la parte aburrida del trabajo técnico",
]

APERTURAS = [
    "Tres años dándole vueltas a {tema} y la conclusión es siempre la misma.",
    "Esta semana un cliente me ha vuelto a preguntar por {tema}.",
    "Hay una conversación incómoda que casi nadie tiene sobre {tema}.",
    "Me he pasado el fin de semana con {tema} y tengo conclusiones.",
    "Lo que nadie te cuenta de {tema} cuando trabajas por tu cuenta.",
    "Llevo un tiempo probando cosas con {tema} y esto es lo que me llevo.",
    "Ayer cerré una etapa con {tema} y quiero dejar por escrito lo aprendido.",
    "De {tema} se habla mucho y se practica poco.",
]

PUNTOS = [
    "Lo primero: lo barato al principio sale caro al final, y en esto se cumple siempre.",
    "El error típico es empezar por la herramienta en vez de por el problema que duele de verdad.",
    "La mitad del valor está en escribir lo que se decidió y por qué, aunque nadie lo pida.",
    "Si no se puede medir, no se puede defender delante de nadie: ni ante el cliente ni ante ti mismo.",
    "Un sistema pequeño y aburrido en producción vale más que uno brillante en una rama sin mergear.",
    "Al final el cuello de botella nunca es la técnica: es decidir qué no se va a hacer.",
    "Lo probé primero en pequeño, con datos de mentira, y esa prueba me ahorró semanas.",
    "La versión sencilla lleva dos años funcionando sin que nadie la toque, y eso también es ingeniería.",
    "Cada vez que salté este paso por prisa, lo acabé pagando con intereses.",
    "El cliente no compra tecnología: compra que el lunes por la mañana todo siga funcionando.",
]

CIERRES = [
    "¿A alguien más le pasa o soy yo el raro?",
    "Si estás en esa misma pelea, te leo en comentarios.",
    "La próxima semana cuento cómo lo aterricé en un caso real.",
    "No es un consejo: es la factura de haberlo hecho mal antes.",
    "Moraleja: menos épica y más constancia.",
    "Y sí, lo aprendí por las malas.",
]

CORTOS = [
    "¡Gracias a todos por las felicitaciones!",
    "Totalmente de acuerdo. 👏",
    "Muy interesante este artículo, lo comparto.",
    "Feliz verano a todos, nos vemos en septiembre.",
    "Gran evento el de ayer, gracias por la organización.",
    "Enhorabuena por el lanzamiento, equipo.",
    "Esto. Tal cual. 💯",
    "Nos vemos mañana en el meetup.",
]


def main():
    azar = random.Random(SEMILLA)
    posts, vistos = [], set()
    while len(posts) < N_POSTS:
        tema = azar.choice(TEMAS)
        cuerpo = "\n\n".join(
            [azar.choice(APERTURAS).format(tema=tema)]
            + azar.sample(PUNTOS, azar.randint(2, 3))
            + [azar.choice(CIERRES)]
        )
        if cuerpo in vistos or len(cuerpo) < 180:
            continue
        vistos.add(cuerpo)
        posts.append(cuerpo)

    filas = [(p, "MEMBER_NETWORK") for p in posts]
    filas += [(c, "MEMBER_NETWORK") for c in CORTOS]
    filas += [(p, "MEMBER_NETWORK") for p in azar.sample(posts, 3)]  # duplicados
    azar.shuffle(filas)

    destino = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Shares.csv")
    with open(destino, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "ShareLink", "ShareCommentary", "SharedUrl", "MediaUrl", "Visibility"])
        for i, (texto, visibilidad) in enumerate(filas):
            fecha = f"{azar.randint(2023, 2026)}-{azar.randint(1, 12):02d}-{azar.randint(1, 28):02d} {azar.randint(7, 21):02d}:{azar.randint(0, 59):02d}:00"
            w.writerow([fecha, f"https://www.linkedin.com/feed/update/urn:li:share:{7000000000000000000 + i}", texto, "", "", visibilidad])

    print(f"{len(filas)} filas en {destino} ({N_POSTS} largos únicos, {len(CORTOS)} cortos, 3 duplicados)")


if __name__ == "__main__":
    main()
