"""Texto de un documento subido: Markdown, texto plano o PDF con texto seleccionable.

Un PDF no guarda párrafos, sino líneas cortadas al ancho de la página. Para que la segmentación en
acuerdos y cláusulas (que trabaja por líneas) vea lo mismo que en un .md, aquí se vuelven a unir las
líneas de cada párrafo. Sin Streamlit, para poder probarlo.
"""

import io
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from asistente_rgpd_ia.audit.perfiles import ENCABEZADOS, PATRON_ACUERDO, PATRON_FIRMAS

EXTENSIONES = ("md", "txt", "pdf")
FIN_DE_FRASE = (".", ":", ";", "?", "!", "»", ")")
PATRON_VINETA = re.compile(r"^[-•·*–]\s")


class DocumentoNoLegible(ValueError):
    """El archivo no tiene texto que se pueda leer (p. ej., un PDF escaneado)."""


def _empieza_bloque(linea):
    """Si la línea abre un encabezado, un punto de una lista o las firmas: nunca se une a la anterior."""
    return bool(PATRON_ACUERDO.match(linea) or PATRON_VINETA.match(linea) or PATRON_FIRMAS.match(linea)
                or any(patron.match(linea) for patron in ENCABEZADOS.values()))


def unir_lineas(texto):
    """Une las líneas que el PDF cortó dentro de un párrafo.

    Una línea continúa en la siguiente si no termina en signo de cierre, la siguiente no abre un bloque
    (encabezado, punto de lista, firmas) y, además, la siguiente empieza en minúscula o la línea ocupa
    casi todo el ancho del texto (un título corto como "1. Objeto" no se une con su párrafo). Las
    palabras partidas con guion al final de línea se recomponen.
    """
    lineas = [re.sub(r"[ \t]+", " ", linea).strip() for linea in texto.splitlines()]
    lineas = [linea for linea in lineas if linea]
    if not lineas:
        return ""
    ancho = max(len(linea) for linea in lineas)
    parrafos, ultima = [lineas[0]], lineas[0]  # ultima: la línea física anterior, para medir su ancho
    for linea in lineas[1:]:
        continua = (not ultima.endswith(FIN_DE_FRASE) and not _empieza_bloque(linea)
                    and (linea[0].islower() or ultima.endswith(",") or len(ultima) >= 0.75 * ancho))
        if continua and re.search(r"\w-$", ultima) and linea[0].islower():
            parrafos[-1] = parrafos[-1][:-1] + linea  # palabra partida con guion
        elif continua:
            parrafos[-1] = f"{parrafos[-1]} {linea}"
        else:
            parrafos.append(linea)
        ultima = linea
    return "\n".join(parrafos)


def texto_de_pdf(contenido):
    """Texto de un PDF (bytes), con los párrafos recompuestos. Falla si no tiene texto seleccionable."""
    try:
        paginas = PdfReader(io.BytesIO(contenido)).pages
        texto = "\n".join(pagina.extract_text() or "" for pagina in paginas)
    except PdfReadError as e:
        raise DocumentoNoLegible(f"No se ha podido leer el PDF: {e}") from e
    if not texto.strip():
        raise DocumentoNoLegible("El PDF no contiene texto seleccionable (¿es un documento escaneado?). "
                                 "Usa una versión en texto o Markdown.")
    return unir_lineas(texto)


def texto_de_documento(nombre, contenido):
    """Texto de un archivo subido según su extensión: .pdf se extrae; .md y .txt se decodifican."""
    if nombre.lower().endswith(".pdf"):
        return texto_de_pdf(contenido)
    return contenido.decode("utf-8", errors="ignore")


def leer_documento(ruta):
    """Texto de un fichero en disco (.md, .txt o .pdf), para la línea de comandos."""
    ruta = Path(ruta)
    return texto_de_documento(ruta.name, ruta.read_bytes())
