"""Tests de la cadena de preguntas y respuestas (sin llamadas a APIs).

Fijan la corrección respecto al proyecto base (la recuperación se hace UNA sola vez y los fragmentos
que se validan y se muestran son exactamente los que recibió el modelo) y que la salida estructurada
pasa siempre por la validación de citas.
"""
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda

from asistente_rgpd_ia.chain import consultar, crear_cadena, referencia
from asistente_rgpd_ia.citations import TEXTO_ABSTENCION
from asistente_rgpd_ia.schemas import Cita, Respuesta


class RetrieverContador(BaseRetriever):
    """Retriever falso que devuelve documentos fijos y cuenta cuántas veces se le llama."""

    documentos: list[Document]
    llamadas: int = 0

    def _get_relevant_documents(self, query, *, run_manager):
        self.llamadas += 1
        return self.documentos


DOCS = [
    Document(page_content="RGPD · Artículo 33 · Apartado 1\n1. El responsable notificará la violación sin "
                          "dilación indebida y, de ser posible, a más tardar 72 horas después.",
             metadata={"norma": "RGPD", "tipo": "articulado", "articulo": "33", "apartado": "1",
                       "letras": "", "url": "https://eur-lex.europa.eu/x#art_33"}),
    Document(page_content="RGPD · Considerando 85\n(85) Si no se toman a tiempo medidas adecuadas...",
             metadata={"norma": "RGPD", "tipo": "considerando", "articulo": "Considerando 85",
                       "apartado": "", "letras": "", "url": ""}),
]

CITA_33_1 = Cita(fragmento=1, norma="RGPD", articulo="33", apartado="1",
                 texto_literal="de ser posible, a más tardar 72 horas después")


def crear_generador_espia(prompts_recibidos, respuesta):
    """Generador falso: guarda el prompt que recibe y devuelve siempre la misma Respuesta."""
    def responder(prompt):
        prompts_recibidos.append(prompt.to_string())
        return respuesta
    return RunnableLambda(responder)


def test_una_sola_recuperacion_y_mismos_docs_en_prompt_y_salida():
    retriever = RetrieverContador(documentos=DOCS)
    prompts = []
    generador = crear_generador_espia(prompts, Respuesta(respuesta="En 72 horas.", encontrado=True,
                                                         confianza="alta", citas=[CITA_33_1]))
    resultado = crear_cadena(retriever=retriever, generador=generador).invoke("¿Plazo para notificar una brecha?")

    assert retriever.llamadas == 1
    assert resultado.docs == DOCS
    assert len(prompts) == 1
    for doc in resultado.docs:  # todo lo validado/mostrado estaba en el prompt
        assert doc.page_content in prompts[0]
    assert "[Fragmento 1]" in prompts[0] and "[Fragmento 2]" in prompts[0]


def test_la_cadena_valida_las_citas():
    generador = crear_generador_espia([], Respuesta(respuesta="En 72 horas.", encontrado=True,
                                                    confianza="alta", citas=[CITA_33_1]))
    resultado = consultar(crear_cadena(retriever=RetrieverContador(documentos=DOCS), generador=generador), "q")

    assert not resultado.abstencion
    assert resultado.respuesta == "En 72 horas."
    assert [c.referencia for c in resultado.citas_validas] == ["art. 33.1 RGPD"]


def test_la_cadena_se_abstiene_si_la_cita_es_inventada():
    inventada = Cita(fragmento=1, norma="RGPD", articulo="33", apartado="1",
                     texto_literal="en un plazo máximo de treinta días naturales")
    generador = crear_generador_espia([], Respuesta(respuesta="En 30 días.", encontrado=True,
                                                    confianza="alta", citas=[inventada]))
    resultado = consultar(crear_cadena(retriever=RetrieverContador(documentos=DOCS), generador=generador), "q")

    assert resultado.abstencion
    assert resultado.respuesta == TEXTO_ABSTENCION  # el texto del modelo se descarta
    assert "30 días" not in resultado.respuesta


def test_consultar_devuelve_error_sin_inventar():
    def fallar(_):
        raise RuntimeError("API caída")
    resultado = consultar(crear_cadena(retriever=RetrieverContador(documentos=DOCS),
                                       generador=RunnableLambda(fallar)), "q")
    assert "API caída" in resultado.error
    assert resultado.respuesta == ""


def test_referencias_legibles():
    assert referencia(DOCS[0].metadata) == "art. 33.1 RGPD"
    assert referencia(DOCS[1].metadata) == "considerando 85 RGPD"
    assert referencia({"norma": "RIA", "tipo": "anexo", "articulo": "Anexo III", "apartado": "1"}) == \
        "Anexo III, punto 1 Reglamento de IA"
    assert referencia({"norma": "RGPD", "tipo": "articulado", "articulo": "28", "apartado": "3",
                       "letras": "a-f"}) == "art. 28.3, letras a-f RGPD"
    assert referencia({"norma": "LOPDGDD", "tipo": "articulado",
                       "articulo": "Disposición adicional séptima", "apartado": "1"}) == \
        "Disposición adicional séptima, apdo. 1 LOPDGDD"
