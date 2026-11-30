"""Validación de citas literales y decisión de abstención (reglas de diseño 1 y 2).

Una cita es válida solo si:
1. el fragmento que dice citar existe entre los recuperados;
2. su texto_literal aparece en el CUERPO de ese fragmento (sin la línea de encabezado), comparando
   sin distinguir espacios, mayúsculas ni comillas;
3. la norma y el artículo coinciden con los metadatos del fragmento (así se detecta texto real
   atribuido a otro artículo);
4. el apartado coincide con el del fragmento (o con uno del rango, si agrupa varios);
5. tiene al menos CITA_MIN_CARACTERES y no usa puntos suspensivos (no vale recortar el texto).

Las citas que no pasan se descartan y se registran. Si no queda ninguna cita válida de articulado o
anexo, o el modelo dice que no encontró la respuesta, la respuesta es la abstención: el texto del
modelo se descarta y nunca se rellena con conocimiento propio.
"""
import logging
import re
import unicodedata

from asistente_rgpd_ia.config import CITA_MIN_CARACTERES, NOMBRES_NORMA
from asistente_rgpd_ia.ingest import texto_normativo
from asistente_rgpd_ia.schemas import CitaDescartada, CitaValidada, ResultadoConsulta

logger = logging.getLogger(__name__)

TEXTO_ABSTENCION = "No consta en la normativa consultada."
TIPOS_BASE_LEGAL = {"articulado", "anexo"}  # considerandos y preámbulo solo complementan
COMILLAS = set("\"'«»“”„‘’‚‹›`´")


# --- Referencias legibles --------------------------------------------------------------------------

def referencia(metadata):
    """Referencia legible de un chunk: "art. 33.1 RGPD", "considerando 85 RGPD", "Anexo III, punto 1"."""
    norma = NOMBRES_NORMA.get(metadata.get("norma", ""), metadata.get("norma", ""))
    articulo, apartado = metadata.get("articulo", ""), metadata.get("apartado", "")
    letras = metadata.get("letras", "")
    tipo = metadata.get("tipo", "")
    if tipo == "considerando":
        texto = articulo.lower()
    elif tipo == "preambulo":
        texto = f"Preámbulo, sección {apartado}" if apartado else "Preámbulo"
    elif tipo == "anexo":
        texto = f"{articulo}, punto {apartado}" if apartado else articulo
    elif articulo.startswith("Disposición"):
        texto = f"{articulo}, apdo. {apartado}" if apartado else articulo
    else:
        texto = f"art. {articulo}.{apartado}" if apartado else f"art. {articulo}"
    if letras:
        texto += f", letra{'s' if '-' in letras else ''} {letras}"
    return f"{texto} {norma}".strip()


# --- Normalización ---------------------------------------------------------------------------------

def normalizar_con_posiciones(texto):
    """Normaliza el texto y devuelve, para cada carácter resultante, su posición en el original.

    NFKC + minúsculas, sin comillas y con los espacios colapsados en uno.
    """
    salida, posiciones = [], []
    for i, caracter in enumerate(texto):
        for c in unicodedata.normalize("NFKC", caracter).lower():
            if c in COMILLAS:
                continue
            if c.isspace():
                if not salida or salida[-1] == " ":
                    continue
                c = " "
            salida.append(c)
            posiciones.append(i)
    return "".join(salida), posiciones


def normalizar(texto):
    return normalizar_con_posiciones(texto)[0].strip(" .,;:")


# --- Comprobaciones de metadatos -------------------------------------------------------------------

def _simplificar(texto):
    texto = normalizar(texto)
    texto = re.sub(r"^(artículo|articulo|art\.|apartado|apdo\.|punto)\s*", "", texto)
    return texto.replace(" ", "")


def articulo_coincide(cita_articulo, metadata):
    """"33" = "33"; "85" o "Considerando 85" = "Considerando 85"; "III" o "Anexo III" = "Anexo III"."""
    cita, real = _simplificar(cita_articulo), _simplificar(metadata.get("articulo", ""))
    return bool(cita) and (cita == real or real.endswith(cita) and real[:-len(cita)] in {"considerando", "anexo"})


def apartados_de(metadata):
    """Apartados que cubre un chunk: "1-3" -> {"1", "2", "3"}; "1 bis" -> {"1bis"}; "" -> set()."""
    apartado = _simplificar(metadata.get("apartado", ""))
    if not apartado:
        return set()
    inicio, _, fin = apartado.partition("-")
    if fin and inicio.isdigit() and fin.isdigit():
        return {str(n) for n in range(int(inicio), int(fin) + 1)}
    return {inicio} | ({fin} if fin else set())


def apartado_coincide(cita_apartado, metadata):
    """El apartado citado ("1", "1.e", "1 bis", "3 a)") debe estar entre los del chunk.

    Si el chunk no tiene apartados, o la cita no indica ninguno, no hay nada que contradecir.
    """
    cita = re.split(r"[.(]", _simplificar(cita_apartado))[0]
    cita = re.sub(r"(?<=\d)[a-zñ]\)?$", "", cita) if not cita.endswith(("bis", "ter")) else cita
    cubiertos = apartados_de(metadata)
    return not cita or not cubiertos or cita in cubiertos


# --- Validación ------------------------------------------------------------------------------------

def validar_cita(cita, docs):
    """Devuelve (CitaValidada, None) si la cita pasa todas las comprobaciones, o (None, motivo)."""
    if not 1 <= cita.fragmento <= len(docs):
        return None, f"el fragmento {cita.fragmento} no existe (hay {len(docs)})"
    doc = docs[cita.fragmento - 1]
    metadata = doc.metadata

    if "..." in cita.texto_literal or "…" in cita.texto_literal:
        return None, "usa puntos suspensivos (debe ser un trozo continuo del texto)"
    buscado = normalizar(cita.texto_literal)
    if len(buscado) < CITA_MIN_CARACTERES:
        return None, f"texto demasiado corto ({len(buscado)} caracteres; mínimo {CITA_MIN_CARACTERES})"

    cuerpo = texto_normativo(doc)
    cuerpo_normalizado, posiciones = normalizar_con_posiciones(cuerpo)
    inicio = cuerpo_normalizado.find(buscado)
    if inicio < 0:
        return None, f"el texto no aparece en el fragmento {cita.fragmento} ({referencia(metadata)})"

    if cita.norma != metadata.get("norma"):
        return None, f"norma {cita.norma}, pero el fragmento es de {metadata.get('norma')}"
    if not articulo_coincide(cita.articulo, metadata):
        return None, f"artículo {cita.articulo!r}, pero el fragmento es {referencia(metadata)}"
    if not apartado_coincide(cita.apartado, metadata):
        return None, f"apartado {cita.apartado!r}, pero el fragmento es {referencia(metadata)}"

    fin = posiciones[inicio + len(buscado) - 1] + 1
    return CitaValidada(cita=cita, referencia=referencia(metadata), tipo=metadata.get("tipo", ""),
                        url=metadata.get("url", ""), inicio=posiciones[inicio], fin=fin, metadata=dict(metadata)), None


def validar_citas(citas, docs):
    validas, descartadas = [], []
    for cita in citas:
        validada, motivo = validar_cita(cita, docs)
        if validada:
            validas.append(validada)
        else:
            descartadas.append(CitaDescartada(cita=cita, motivo=motivo))
            logger.warning("Cita descartada (%s %s.%s, fragmento %s): %s",
                           cita.norma, cita.articulo, cita.apartado, cita.fragmento, motivo)
    return validas, descartadas


# --- Abstención y confianza ------------------------------------------------------------------------

def bajar_confianza(confianza):
    return {"alta": "media", "media": "baja", "baja": "baja"}[confianza]


def validar_respuesta(respuesta, docs):
    """Aplica las reglas de diseño 1 y 2 a la respuesta del modelo y devuelve un ResultadoConsulta."""
    validas, descartadas = validar_citas(respuesta.citas, docs)

    motivo = ""
    if not respuesta.encontrado:
        motivo = "el modelo indica que los fragmentos no contienen la respuesta"
    elif not validas:
        motivo = "ninguna cita superó la validación"
    elif not any(c.tipo in TIPOS_BASE_LEGAL for c in validas):
        motivo = "solo hay citas de considerandos o del preámbulo, que no son base legal"

    if motivo:
        logger.info("Abstención: %s", motivo)
        return ResultadoConsulta(respuesta=TEXTO_ABSTENCION, abstencion=True, confianza=None,
                                 citas_validas=validas, citas_descartadas=descartadas, docs=list(docs),
                                 motivo_abstencion=motivo)

    # Si se descartó alguna cita, parte de lo afirmado ya no tiene respaldo: baja la confianza.
    confianza = bajar_confianza(respuesta.confianza) if descartadas else respuesta.confianza
    return ResultadoConsulta(respuesta=respuesta.respuesta, abstencion=False, confianza=confianza,
                             citas_validas=validas, citas_descartadas=descartadas, docs=list(docs))
