"""Tests del parseo con el corpus real de data/corpus/ (sin red ni APIs).

Comprueban la estructura (artículos, apartados, letras, considerandos, anexos) y que se usa la
versión correcta de cada texto: el RGPD con sus correcciones de errores, el Reglamento de IA
consolidado tras su modificación y la última versión de cada artículo de la LOPDGDD.
"""
import pytest

from asistente_rgpd_ia.ingest import cargar_articulos


@pytest.fixture(scope="module")
def articulos():
    return cargar_articulos()


def buscar(articulos, norma, articulo, tipo="articulado"):
    return next(a for a in articulos if a.norma == norma and a.articulo == articulo and a.tipo == tipo)


def contar(articulos, norma, tipo):
    return sum(1 for a in articulos if a.norma == norma and a.tipo == tipo)


def test_recuentos(articulos):
    assert contar(articulos, "RGPD", "articulado") == 99
    assert contar(articulos, "RGPD", "considerando") == 173
    assert contar(articulos, "RIA", "considerando") == 180
    assert contar(articulos, "RIA", "anexo") == 14
    assert sum(1 for a in articulos if a.norma == "LOPDGDD" and a.tipo == "articulado"
               and not a.articulo.startswith("Disposición")) == 98
    assert contar(articulos, "LOPDGDD", "preambulo") == 1


def test_rgpd_art_33_en_apartados_1_a_5(articulos):
    art = buscar(articulos, "RGPD", "33")
    assert [ap.numero for ap in art.apartados] == ["1", "2", "3", "4", "5"]
    assert "72 horas" in art.apartados[0].segmentos[0].texto
    assert art.titulo_articulo.startswith("Notificación de una violación de la seguridad")
    assert art.capitulo.startswith("CAPÍTULO IV")
    assert art.seccion.startswith("Sección 2")
    assert art.url.endswith("#art_33")


def test_rgpd_art_28_3_conserva_sus_letras(articulos):
    apartado_3 = buscar(articulos, "RGPD", "28").apartados[2]
    letras = [s.etiqueta for s in apartado_3.segmentos if s.etiqueta]
    assert letras == ["a)", "b)", "c)", "d)", "e)", "f)", "g)", "h)"]
    assert apartado_3.segmentos[0].texto.endswith("que el encargado:")


def test_rgpd_version_corregida(articulos):
    # El texto original del DO decía "residan"; la corrección de errores lo cambió.
    texto = buscar(articulos, "RGPD", "3").apartados[1].segmentos[0].texto
    assert "interesados que se encuentren en la Unión" in texto
    assert "residan" not in texto


def test_sin_marcas_de_consolidacion(articulos):
    for art in articulos:
        for ap in art.apartados:
            for s in ap.segmentos:
                assert not any(c in s.texto for c in "►▼◄"), (art.norma, art.articulo)


def test_considerandos_aparte(articulos):
    c85 = buscar(articulos, "RGPD", "Considerando 85", tipo="considerando")
    assert c85.apartados[0].segmentos[0].texto.startswith("(85) Si no se toman a tiempo")
    assert c85.url.endswith("#rct_85")


def test_ria_consolidado_con_la_modificacion(articulos):
    art_4a = buscar(articulos, "RIA", "4a")  # insertado por el Reglamento (UE) 2026/1744
    assert "sesgos" in art_4a.titulo_articulo
    numeros = [ap.numero for ap in buscar(articulos, "RIA", "6").apartados]
    assert numeros[:4] == ["1", "1 bis", "1 ter", "1 quater"]


def test_ria_anexo_iii_en_sus_puntos(articulos):
    anexo = buscar(articulos, "RIA", "Anexo III", tipo="anexo")
    assert [ap.numero for ap in anexo.apartados] == ["", "1", "2", "3", "4", "5", "6", "7", "8"]
    assert anexo.apartados[1].segmentos[0].texto.startswith("1. Biometría")


def test_lopdgdd_art_34_dpd(articulos):
    art = buscar(articulos, "LOPDGDD", "34")
    assert art.titulo_articulo == "Designación de un delegado de protección de datos"
    assert [ap.numero for ap in art.apartados] == ["1", "2", "3", "4", "5"]
    letras = [s.etiqueta for s in art.apartados[0].segmentos if s.etiqueta]
    assert letras[:3] == ["a)", "b)", "c)"]
    assert art.capitulo.startswith("TÍTULO V")


def test_lopdgdd_ultima_version_vigente(articulos):
    # El art. 23 fue modificado por la Ley 10/2025 (vigente desde el 28-12-2025).
    texto = " ".join(s.texto for ap in buscar(articulos, "LOPDGDD", "23").apartados for s in ap.segmentos)
    assert "artículo 40 del Reglamento (UE) 2016/679" in texto
    assert "Se modifica" not in texto  # las notas del BOE no forman parte del texto


def test_lopdgdd_disposiciones_y_preambulo(articulos):
    disposicion = buscar(articulos, "LOPDGDD", "Disposición adicional primera")
    assert disposicion.capitulo == ""
    preambulo = buscar(articulos, "LOPDGDD", "Preámbulo", tipo="preambulo")
    assert [ap.numero for ap in preambulo.apartados][1:4] == ["I", "II", "III"]


def test_numeros_de_apartado_limpios(articulos):
    """Ningún apartado lleva comillas o viñetas: ni los citados al modificar otra norma ni los guiones."""
    for art in articulos:
        for ap in art.apartados:
            assert not ap.numero or ap.numero.replace(" ", "").isalnum(), (art.norma, art.articulo, ap.numero)


def test_ria_art_105_cita_otra_norma_sin_crear_apartados(articulos):
    art = buscar(articulos, "RIA", "105")
    assert [ap.numero for ap in art.apartados] == [""]
    assert any(s.texto.startswith("«5.") for s in art.apartados[0].segmentos)


def test_ria_anexo_ii_lista_con_guiones(articulos):
    anexo = buscar(articulos, "RIA", "Anexo II", tipo="anexo")
    assert all(ap.numero != "—" for ap in anexo.apartados)
