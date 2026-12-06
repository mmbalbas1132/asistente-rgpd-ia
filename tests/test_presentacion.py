"""Tests de las funciones de presentación (sin Streamlit ni APIs)."""
from asistente_rgpd_ia.presentacion import (
    etiqueta_confianza,
    motivo_legible,
    resaltar,
    unir_tramos,
    versiones_corpus,
)


def test_resaltar_marca_el_tramo():
    assert resaltar("plazo de 72 horas", [(9, 17)]) == "plazo de <mark>72 horas</mark>"


def test_resaltar_escapa_html():
    # Un fragmento con < o & no puede inyectar HTML en la página.
    assert resaltar("a < b & <script>", [(0, 1)]) == "<mark>a</mark> &lt; b &amp; &lt;script&gt;"


def test_resaltar_varios_tramos_y_saltos_de_linea():
    assert resaltar("uno dos\ntres", [(8, 12), (0, 3)]) == "<mark>uno</mark> dos<br><mark>tres</mark>"


def test_unir_tramos_solapados_y_contiguos():
    assert unir_tramos([(5, 10), (0, 3), (8, 12), (12, 14)]) == [(0, 3), (5, 14)]


def test_etiqueta_confianza():
    texto, color, explicacion = etiqueta_confianza("alta")
    assert (texto, color) == ("Confianza alta", "green")
    assert etiqueta_confianza("baja")[1] == "red"


def test_motivos_legibles():
    assert "no tratan" in motivo_legible("el modelo indica que los fragmentos no contienen la respuesta")
    assert motivo_legible("otro motivo") == "otro motivo"


def test_versiones_corpus():
    versiones = versiones_corpus()
    assert ("RIA", "ria_consolidado.html", "02024R1689-20260727") in [v[:3] for v in versiones]


def test_versiones_corpus_sin_registro(tmp_path):
    assert versiones_corpus(tmp_path / "no_existe.json") == []
