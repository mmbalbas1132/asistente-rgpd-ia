"""Cadena RAG del modo preguntas y respuestas: recuperación, salida estructurada y validación.

Origen: curso-langchain/Tema3/Asistente_Legal_RAG/1.4_rag_system_limpio.py (parte de la cadena).

Flujo:  pregunta ─► retriever (una sola vez) ─► {docs, question}
                ─► prompt ─► LLM con salida estructurada (schemas.Respuesta)
                ─► citations.validar_respuesta(respuesta, docs) ─► schemas.ResultadoConsulta

Los fragmentos que se validan y se muestran son exactamente los que recibió el modelo (en el proyecto
base se hacía una segunda recuperación con otro retriever).
"""
import logging

from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnableLambda, RunnableParallel, RunnablePassthrough

from asistente_rgpd_ia.citations import referencia, validar_respuesta  # noqa: F401 (se reexporta referencia)
from asistente_rgpd_ia.config import GENERATION_MODEL
from asistente_rgpd_ia.prompts import RAG_TEMPLATE
from asistente_rgpd_ia.schemas import Respuesta, ResultadoConsulta

load_dotenv()
logger = logging.getLogger(__name__)


def formatear_docs(docs):
    """Convierte los documentos recuperados en el bloque de contexto del prompt.

    Cada chunk ya empieza con su encabezado (norma, artículo, apartado), así que basta con numerarlos.
    """
    return "\n\n".join(f"[Fragmento {i}]\n{doc.page_content.strip()}" for i, doc in enumerate(docs, 1))


def crear_generador(llm=None):
    """LLM con salida estructurada (JSON Schema estricto de OpenAI): devuelve un objeto Respuesta."""
    if llm is None:
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model=GENERATION_MODEL, temperature=0)
    return llm.with_structured_output(Respuesta)


def crear_cadena(retriever=None, generador=None):
    """Cadena: pregunta -> {docs, question} -> ResultadoConsulta.

    retriever y generador (cualquier Runnable que devuelva un Respuesta) se pueden inyectar en los tests.
    """
    if retriever is None:
        from asistente_rgpd_ia.retrieval import crear_retriever

        retriever = crear_retriever()
    generador = generador or crear_generador()
    prompt = PromptTemplate.from_template(RAG_TEMPLATE)

    generar = (
        {"context": lambda x: formatear_docs(x["docs"]), "question": lambda x: x["question"]}
        | prompt
        | generador
    )
    validar = RunnableLambda(lambda x: validar_respuesta(x["respuesta"], x["docs"]))

    return RunnableParallel(docs=retriever, question=RunnablePassthrough()).assign(respuesta=generar) | validar


def consultar(cadena, pregunta):
    """Ejecuta la cadena. Si algo falla, devuelve un resultado con el error (nunca una respuesta inventada)."""
    try:
        return cadena.invoke(pregunta)
    except Exception as e:  # se muestra el error en la interfaz en lugar de romper la app
        logger.exception("Error al procesar la consulta")
        return ResultadoConsulta(respuesta="", abstencion=False, confianza=None,
                                 error=f"Error al procesar la consulta: {e}")
