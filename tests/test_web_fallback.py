"""Tests del respaldo web (regla de diseño 5), sin llamar a Tavily ni a OpenAI."""
import pytest
from langchain_core.runnables import RunnableLambda

from asistente_rgpd_ia.citations import TEXTO_ABSTENCION
from asistente_rgpd_ia.schemas import ResultadoConsulta
from asistente_rgpd_ia.web_fallback import (
    MOTIVO_ABSTENCION,
    MOTIVO_FECHAS,
    buscar_web,
    consultar_con_respaldo,
    convertir,
    dominio_permitido,
    necesita_respaldo,
    trata_de_fechas,
)


@pytest.mark.parametrize("pregunta", [
    "¿Desde cuándo se aplican las obligaciones de los sistemas de alto riesgo?",
    "¿Cuándo empiezan a aplicarse las obligaciones del Reglamento de IA?",
    "¿Cuándo entra en vigor el ómnibus digital?",
    "¿Sigue vigente la LOPDGDD?",
    "¿Se ha modificado el Reglamento de IA?",
    "¿Cuál es el calendario de aplicación del RIA?",
])
def test_preguntas_de_fechas(pregunta):
    assert trata_de_fechas(pregunta)


@pytest.mark.parametrize("pregunta", [
    "¿Cuándo es obligatorio designar un delegado de protección de datos?",
    "¿Cuándo se aplica el derecho de supresión?",
    "¿Cuándo hay que comunicar una brecha a los interesados?",
    "¿Qué debe hacer el encargado si modifica los datos?",
])
def test_preguntas_que_no_son_de_fechas(pregunta):
    assert not trata_de_fechas(pregunta)


def resultado(abstencion=False, error=""):
    return ResultadoConsulta(respuesta=TEXTO_ABSTENCION if abstencion else "En 72 horas.",
                             abstencion=abstencion, confianza=None if abstencion else "alta", error=error)


def test_necesita_respaldo():
    assert necesita_respaldo("¿Qué dice NIS2?", resultado(abstencion=True)) == (True, MOTIVO_ABSTENCION)
    assert necesita_respaldo("¿Sigue vigente la LOPDGDD?", resultado()) == (True, MOTIVO_FECHAS)
    assert necesita_respaldo("¿Plazo de la brecha?", resultado()) == (False, "")
    assert necesita_respaldo("¿Qué dice NIS2?", resultado(abstencion=True, error="API caída"))[0] is False


@pytest.mark.parametrize("url,permitido", [
    ("https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX:32024R1689", True),
    ("https://www.aepd.es/guias", True),
    ("https://aepd.es/", True),
    ("https://aepd.es.ejemplo.com/falsa", False),
    ("https://ejemplo-aepd.es/", False),
    ("https://www.blog-juridico.com/rgpd", False),
    ("no es una url", False),
])
def test_dominio_permitido(url, permitido):
    assert dominio_permitido(url) == permitido


RESPUESTA_TAVILY = {"query": "q", "results": [
    {"title": "Reglamento de IA", "url": "https://eur-lex.europa.eu/eli/reg/2024/1689", "content": "Texto " * 200},
    {"title": "Blog", "url": "https://blog.ejemplo.com/ria", "content": "Opinión"},
    {"title": "", "url": "https://www.aepd.es/guia", "content": "Guía de la AEPD"},
]}


def test_convertir_filtra_dominios_y_recorta():
    resultados = convertir(RESPUESTA_TAVILY)
    assert [r.dominio for r in resultados] == ["eur-lex.europa.eu", "www.aepd.es"]
    assert len(resultados[0].extracto) <= 501 and resultados[0].extracto.endswith("…")
    assert resultados[1].titulo == "https://www.aepd.es/guia"  # sin título: se usa la URL


def test_buscar_web_con_buscador_falso():
    web = buscar_web("¿NIS2?", MOTIVO_ABSTENCION, buscador=RunnableLambda(lambda _: RESPUESTA_TAVILY))
    assert not web.error and len(web.resultados) == 2


def test_buscar_web_si_falla_devuelve_error():
    def fallar(_):
        raise RuntimeError("sin TAVILY_API_KEY")
    web = buscar_web("¿NIS2?", MOTIVO_ABSTENCION, buscador=RunnableLambda(fallar))
    assert web.resultados == [] and "sin TAVILY_API_KEY" in web.error


def test_consultar_con_respaldo_no_toca_la_respuesta_del_corpus():
    cadena = RunnableLambda(lambda _: resultado())
    llamadas = []
    buscador = RunnableLambda(lambda q: llamadas.append(q) or RESPUESTA_TAVILY)

    r = consultar_con_respaldo(cadena, "¿Sigue vigente la LOPDGDD?", usar_web=True, buscador=buscador)
    assert r.respuesta == "En 72 horas." and r.citas_validas == []   # el corpus no cambia
    assert r.web.motivo == MOTIVO_FECHAS and len(r.web.resultados) == 2

    assert consultar_con_respaldo(cadena, "¿Sigue vigente la LOPDGDD?", usar_web=False, buscador=buscador).web is None
    assert consultar_con_respaldo(cadena, "¿Plazo de la brecha?", usar_web=True, buscador=buscador).web is None
    assert len(llamadas) == 1   # solo se buscó cuando procedía
