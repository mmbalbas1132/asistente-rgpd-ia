"""Funciones de presentación de resultados, sin dependencia de Streamlit (para poder probarlas).

- resaltar: HTML del cuerpo de un fragmento con los tramos citados marcados con <mark>.
- etiqueta_confianza: texto, color y explicación de cada nivel de confianza.
- motivo_legible: motivos de abstención en lenguaje llano.
- versiones_corpus: versiones del corpus leídas de data/corpus/fuentes.json.
"""
import html
import json

from asistente_rgpd_ia.config import CARPETA_CORPUS

CONFIANZA = {
    "alta": ("Confianza alta", "green", "Los fragmentos responden a la pregunta de forma directa y completa."),
    "media": ("Confianza media", "orange", "Los fragmentos responden en parte, requieren interpretación o se "
                                           "descartó alguna cita."),
    "baja": ("Confianza baja", "red", "El respaldo de la normativa es indirecto o se descartaron citas: "
                                      "contrasta con la fuente oficial."),
}

MOTIVOS = {
    "el modelo indica que los fragmentos no contienen la respuesta":
        "Los artículos recuperados no tratan lo que preguntas.",
    "ninguna cita superó la validación":
        "El modelo propuso una respuesta, pero ninguna de sus citas aparece literalmente en la norma, así "
        "que se ha descartado.",
    "solo hay citas de considerandos o del preámbulo, que no son base legal":
        "Solo se encontró respaldo en considerandos o en el preámbulo, que explican la norma pero no son "
        "base legal.",
}


def unir_tramos(tramos):
    """Ordena y une tramos (inicio, fin) que se solapan o se tocan."""
    unidos = []
    for inicio, fin in sorted(tramos):
        if unidos and inicio <= unidos[-1][1]:
            unidos[-1] = (unidos[-1][0], max(unidos[-1][1], fin))
        else:
            unidos.append((inicio, fin))
    return unidos


def resaltar(texto, tramos):
    """HTML seguro del texto, con los tramos (inicio, fin) marcados y los saltos de línea como <br>."""
    partes, posicion = [], 0
    for inicio, fin in unir_tramos(tramos):
        partes.append(html.escape(texto[posicion:inicio]))
        partes.append(f"<mark>{html.escape(texto[inicio:fin])}</mark>")
        posicion = fin
    partes.append(html.escape(texto[posicion:]))
    return "".join(partes).replace("\n", "<br>")


def etiqueta_confianza(confianza):
    """(texto, color, explicación) para un nivel de confianza."""
    return CONFIANZA[confianza]


def motivo_legible(motivo):
    return MOTIVOS.get(motivo, motivo)


def versiones_corpus(ruta=CARPETA_CORPUS / "fuentes.json"):
    """Lista de (norma, fichero, id de versión, fecha de descarga) del corpus; vacía si no hay registro."""
    try:
        fuentes = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [(f["norma"], f["archivo"], f["id"], f.get("fecha_descarga", "")) for f in fuentes]
