"""Las funciones puras del filtrado, que son las que arruinan un corpus en silencio.

Un fallo aquí no rompe nada: produce ejemplos de entrenamiento sutilmente mal
formados que solo se ven leyendo el JSONL a mano, tres horas de GPU después.
"""
from conftest import PIPELINE, carga

filtra_posts = carga(PIPELINE / "01_filtra_posts.py", "filtra_posts")
filtra_comentarios = carga(PIPELINE / "01b_filtra_comentarios.py", "filtra_comentarios")
filtra_mensajes = carga(PIPELINE / "01c_filtra_mensajes.py", "filtra_mensajes")
genera_briefs = carga(PIPELINE / "02_genera_briefs.py", "genera_briefs")


class TestLimpiaPosts:
    def test_deshace_el_encomillado_por_linea_del_export(self):
        crudo = '"Primera línea"\n""\n"Segunda línea"'
        assert filtra_posts.limpia(crudo) == "Primera línea\n\nSegunda línea"

    def test_conserva_las_comillas_legitimas_del_texto(self):
        crudo = '"Me dijo ""esto no escala"" y tenía razón"'
        assert filtra_posts.limpia(crudo) == 'Me dijo ""esto no escala"" y tenía razón'

    def test_normaliza_para_deduplicar(self):
        a = filtra_posts.normaliza("  Un   Post\ncon saltos ")
        b = filtra_posts.normaliza("un post con saltos")
        assert a == b


class TestLimpiaComentarios:
    def test_quita_la_mencion_inicial_y_recupera_la_mayuscula(self):
        limpio = filtra_comentarios.limpia("Nombre Apellido totalmente de acuerdo con esto")
        assert limpio.startswith("Totalmente de acuerdo")

    def test_quita_enlaces(self):
        assert "http" not in filtra_comentarios.limpia("Mira esto https://ejemplo.com/x y opina")

    def test_quita_la_comilla_huerfana(self):
        # el export pierde la de apertura y deja la de cierre suelta; un texto
        # con una comilla impar parece corrupto, y eso también se aprende
        assert '"' not in filtra_comentarios.limpia('esto es de alta complejidad" y se nota')


class TestFugaEnMensajes:
    def test_detecta_entidades_que_solo_estan_en_la_respuesta(self):
        nuevas = filtra_mensajes.entidades_nuevas(
            "Lo hablo con Acme y te digo", "Buenas, ¿te encaja el proyecto?"
        )
        assert "Acme" in nuevas

    def test_no_cuenta_lo_que_ya_venia_en_el_mensaje(self):
        nuevas = filtra_mensajes.entidades_nuevas(
            "Sí, con Acme ya trabajé", "Te escribo de Acme, ¿te encaja?"
        )
        assert "Acme" not in nuevas

    def test_no_cuenta_la_palabra_que_abre_frase(self):
        # abrir en mayúscula no es nombrar una entidad
        assert filtra_mensajes.entidades_nuevas("Perfecto, lo vemos", "¿lo vemos?") == []


class TestSaneaBriefs:
    def test_quita_el_recuento_de_palabras_pegado(self):
        assert genera_briefs.sanea("Post sobre backups. Ángulo: probar. (38 palabras)") == (
            "Post sobre backups. Ángulo: probar."
        )

    def test_corrige_angulo_mal_escrito(self):
        assert "Ángulo:" in genera_briefs.sanea("Post sobre X. Anulo: Y.")

    def test_quita_la_coletilla_de_plantilla(self):
        limpio = genera_briefs.sanea("Post sobre X. Ángulo: Y. Tono: cercano y directo.")
        assert limpio == "Post sobre X. Ángulo: Y."

    def test_nunca_devuelve_vacio(self):
        # si los saneos se comen el brief entero, vale más el original sucio
        assert genera_briefs.sanea("Tono: cercano.")
