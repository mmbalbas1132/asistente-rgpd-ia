"""Respaldo web con Tavily limitado a dominios oficiales (regla de diseño 5).

Solo en el modo preguntas y solo en dos casos (necesita_respaldo):
- abstención: el corpus no contiene la respuesta;
- la pregunta trata de fechas de aplicación o del estado actual de la norma: el corpus es una versión
  con fecha (ver data/README.md) y la norma puede haber cambiado después. La respuesta del corpus se
  mantiene; la web va además.

Lo que llega de la web nunca entra en el prompt ni se mezcla con las citas: se devuelve en un bloque
aparte (schemas.RespaldoWeb), sin texto generado, con el título, el extracto y la URL de cada
resultado. Además de pedir a Tavily solo los dominios oficiales (include_domains), se descarta en
código cualquier resultado de otro dominio.
"""
import logging
import re
from urllib.parse import urlparse

from asistente_rgpd_ia.chain import consultar
from asistente_rgpd_ia.config import WEB_FALLBACK_DOMAINS, WEB_MAX_EXTRACTO, WEB_MAX_RESULTADOS, WEB_PROFUNDIDAD
from asistente_rgpd_ia.retrieval import normalizar
from asistente_rgpd_ia.schemas import RespaldoWeb, ResultadoWeb

logger = logging.getLogger(__name__)

MOTIVO_ABSTENCION = "No consta en el corpus: se muestran resultados de fuentes oficiales."
MOTIVO_FECHAS = ("La pregunta trata de fechas de aplicación o del estado de la norma, que pueden haber cambiado "
                 "después de la versión del corpus.")

# Preguntas sobre fechas de aplicación o sobre el estado actual de la norma (texto sin tildes).
PATRONES_FECHAS = [re.compile(p) for p in (
    r"\b(desde|a partir de) cuando\b",
    # "cuándo se aplica" solo cuenta referido a la norma o a sus obligaciones, no a un derecho concreto
    # ("¿cuándo se aplica el derecho de supresión?" pregunta por condiciones, no por fechas).
    r"\bcuando\b.*\b(aplica|aplican|aplicara|aplicaran|aplicable|aplicables|aplicarse|empieza|empiezan|"
    r"comienza|comienzan)\b.*\b(reglamento|ley|rgpd|lopdgdd|ria|norma|obligaciones|prohibiciones|disposiciones|capitulo)\b",
    r"\ben vigor\b",
    r"\bfechas? de (aplicacion|entrada)\b",
    r"\bcalendario\b",
    r"\baplaza",
    r"\bomnibus\b",
    r"\b(se ha|ha sido|han sido|se han) modificad",
    r"\bmodificacion (del|de la|de los) (reglamento|ley|rgpd|lopdgdd|ria)\b",
    r"\bpropuesta de (modificacion|reglamento)\b",
    r"\b(sigue|esta|siguen|estan) (vigente|en vigor)",
    r"\bvigencia\b",
    r"\bestado actual\b",
    r"\bultima version\b",
    r"\bderogad",
)]


def trata_de_fechas(pregunta):
    texto = normalizar(pregunta)
    return any(p.search(texto) for p in PATRONES_FECHAS)


def necesita_respaldo(pregunta, resultado):
    """(bool, motivo): si hay que buscar en la web para esta pregunta y este resultado."""
    if resultado.error:
        return False, ""
    if resultado.abstencion:
        return True, MOTIVO_ABSTENCION
    if trata_de_fechas(pregunta):
        return True, MOTIVO_FECHAS
    return False, ""


def dominio_permitido(url, dominios=WEB_FALLBACK_DOMAINS):
    """El host es uno de los dominios oficiales o un subdominio suyo (no vale aepd.es.ejemplo.com)."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in dominios)


def recortar(texto, maximo=WEB_MAX_EXTRACTO):
    texto = " ".join((texto or "").split())
    return texto if len(texto) <= maximo else texto[:maximo].rsplit(" ", 1)[0] + "…"


def convertir(respuesta, dominios=WEB_FALLBACK_DOMAINS):
    """Resultados de Tavily -> [ResultadoWeb], descartando los de dominios no oficiales."""
    resultados = []
    for r in respuesta.get("results", []) if isinstance(respuesta, dict) else []:
        url = r.get("url", "")
        if not dominio_permitido(url, dominios):
            logger.warning("Resultado web descartado por dominio no oficial: %s", url)
            continue
        resultados.append(ResultadoWeb(titulo=r.get("title") or url, url=url,
                                       dominio=urlparse(url).hostname or "", extracto=recortar(r.get("content", ""))))
    return resultados


def crear_buscador():
    from langchain_tavily import TavilySearch

    return TavilySearch(max_results=WEB_MAX_RESULTADOS, include_domains=WEB_FALLBACK_DOMAINS,
                        search_depth=WEB_PROFUNDIDAD)


def buscar_web(pregunta, motivo, buscador=None):
    """Busca la pregunta en los dominios oficiales. Si falla (sin clave, sin red...), devuelve el error."""
    try:
        buscador = buscador or crear_buscador()
        return RespaldoWeb(motivo=motivo, resultados=convertir(buscador.invoke({"query": pregunta})))
    except Exception as e:  # el respaldo web es opcional: nunca rompe la respuesta del corpus
        logger.warning("Respaldo web no disponible: %s", e)
        return RespaldoWeb(motivo=motivo, error=f"Respaldo web no disponible: {e}")


def consultar_con_respaldo(cadena, pregunta, usar_web, buscador=None):
    """Consulta el corpus y, si procede y está activado, añade el bloque web aparte."""
    resultado = consultar(cadena, pregunta)
    if usar_web:
        necesita, motivo = necesita_respaldo(pregunta, resultado)
        if necesita:
            resultado.web = buscar_web(pregunta, motivo, buscador)
    return resultado
