"""Parseo del corpus normativo (HTML de EUR-Lex y XML del BOE) a una estructura común.

Cada parser devuelve una lista de `Articulo`: una unidad que nunca se mezcla con otra al trocear
(un artículo, una disposición, un anexo, un considerando o el preámbulo). Cada `Articulo` tiene sus
apartados, y cada apartado una lista de `Segmento` (párrafos sueltos o elementos de lista "a)", "1)").
El troceado en chunks se hace después, en ingest.py.

Formatos:
- eurlex_consolidado: texto consolidado de EUR-Lex (articulado y anexos, con las correcciones).
  Ids ELI: art_33, cpt_IV, cpt_IV.sct_1, anx_III. El número de apartado va en <span class="no-parag">.
- eurlex_original: texto del Diario Oficial; solo se usan los considerandos (rct_85), que los
  textos consolidados no incluyen.
- boe_xml: API de legislación consolidada del BOE; cada <bloque> trae todas sus <version> y la
  última es la vigente.
"""
import re
import warnings
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

# El XHTML de EUR-Lex se lee con el parser HTML de lxml a propósito: es tolerante y deja buscar por
# clase CSS sin espacios de nombres. BeautifulSoup avisa de que es XML; el aviso no aplica.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


@dataclass
class Segmento:
    texto: str
    etiqueta: str = ""  # "a)", "1)", "ii)"... vacío si es un párrafo sin etiqueta
    nivel: int = 0      # 0 = directamente en el apartado; 1 = dentro de una letra, etc.


@dataclass
class Apartado:
    numero: str  # "1", "1 bis", "" si el artículo no tiene apartados numerados
    segmentos: list[Segmento] = field(default_factory=list)


@dataclass
class Articulo:
    norma: str            # "RGPD" | "LOPDGDD" | "RIA"
    tipo: str             # "articulado" | "considerando" | "preambulo" | "anexo"
    articulo: str         # "33", "4a", "Disposición adicional séptima", "Anexo III", "Considerando 85", "Preámbulo"
    titulo_articulo: str
    capitulo: str
    seccion: str
    url: str
    apartados: list[Apartado] = field(default_factory=list)


# --- Utilidades de texto ---------------------------------------------------------------------------

def limpiar(texto):
    """Normaliza espacios (incluidos los no separables) y quita las marcas de consolidación."""
    texto = texto.replace("\xa0", " ").replace("◄", "")
    return " ".join(texto.split())


def texto_de(el):
    return limpiar(el.get_text(" "))


def es_marca_consolidacion(tag):
    """Enlaces ▼B, ►C1, ▼M1... que EUR-Lex inserta para señalar el origen de cada fragmento."""
    return tag.name == "a" and re.fullmatch(r"[►▼◄][A-Z]*\d*", tag.get_text(strip=True) or "") is not None


def cargar_html(ruta):
    with open(ruta, encoding="utf-8") as f:
        sopa = BeautifulSoup(f, "lxml")
    for tag in sopa.find_all(es_marca_consolidacion):
        tag.decompose()
    for tag in sopa.find_all(class_=["modref", "oj-note-tag"]):
        tag.decompose()
    return sopa


# --- EUR-Lex: segmentos de un elemento -------------------------------------------------------------

ETIQUETAS_BLOQUE = {"p", "div", "table", "tbody", "tr", "td"}

def _es_lista(el):
    """Elemento de lista: <div class="grid-list"> (consolidado) o <table> de dos columnas."""
    if el.name == "div" and "grid-list" in el.get("class", []):
        return True
    return el.name == "table" and len(el.find_all("td")) >= 2


def _partes_lista(el):
    """Devuelve (etiqueta, contenedor del contenido) de un elemento de lista."""
    if el.name == "div":
        col1 = el.find(class_="grid-list-column-1")
        col2 = el.find(class_="grid-list-column-2")
    else:
        celdas = el.find_all("td")
        col1, col2 = celdas[0], celdas[1]
    return texto_de(col1), col2


def segmentos_de(el, nivel=0):
    """Aplana un elemento en segmentos. Las listas anidadas generan segmentos de nivel mayor."""
    if _es_lista(el):
        etiqueta, contenido = _partes_lista(el)
        hijos = segmentos_de(contenido, nivel + 1)
        if not hijos:
            return []
        # El primer párrafo del contenido es el texto de la propia letra.
        primero = hijos[0]
        resultado = [Segmento(f"{etiqueta} {primero.texto}".strip(), etiqueta, nivel)]
        return resultado + hijos[1:]

    es_bloque = lambda h: isinstance(h, Tag) and h.name in ETIQUETAS_BLOQUE
    if not any(es_bloque(h) for h in el.children):
        texto = texto_de(el)
        return [Segmento(texto, "", nivel)] if texto else []

    segmentos = []
    texto_suelto = []  # texto (o etiquetas en línea: <span>, <a>...) fuera de párrafos
    for hijo in el.children:
        if es_bloque(hijo):
            if texto_suelto and limpiar(" ".join(texto_suelto)):
                segmentos.append(Segmento(limpiar(" ".join(texto_suelto)), "", nivel))
            texto_suelto = []
            segmentos += segmentos_de(hijo, nivel)
        elif isinstance(hijo, Tag):
            texto_suelto.append(hijo.get_text(" "))
        else:
            texto_suelto.append(str(hijo))
    if texto_suelto and limpiar(" ".join(texto_suelto)):
        segmentos.append(Segmento(limpiar(" ".join(texto_suelto)), "", nivel))
    return segmentos


PATRON_CABECERA_ANEXO = re.compile(r"^(\d+)\.\s|^Sección\s+(\w+)")


def _apartados_de(contenedor, saltar, es_anexo=False):
    """Agrupa los hijos directos de un artículo (o anexo) en apartados.

    - Artículos: un <div class="norm"> con <span class="no-parag"> abre un apartado numerado.
    - Anexos con cabeceras ("1. Introducción", "Sección A — ..."): cada cabecera abre un apartado.
    - Anexos sin cabeceras: cada elemento de lista de primer nivel ("1. Biometría...") abre uno.
    El resto de hijos (párrafos, listas) se añade al apartado en curso, o a uno sin número.
    """
    cabeceras = contenedor.find_all("p", class_="title-gr-seq-level-1", recursive=False) if es_anexo else []
    listas_como_apartados = es_anexo and not cabeceras
    apartados = []
    actual = None
    for hijo in contenedor.find_all(recursive=False):
        if hijo in saltar or hijo.name == "hr":
            continue
        cabecera = PATRON_CABECERA_ANEXO.match(texto_de(hijo)) if hijo in cabeceras else None
        if cabecera:
            actual = Apartado(cabecera.group(1) or cabecera.group(2), [Segmento(texto_de(hijo))])
            apartados.append(actual)
            continue
        numero = hijo.find("span", class_="no-parag", recursive=False) if hijo.name == "div" else None
        # Un número entre comillas («5.) es un apartado de OTRA norma que este artículo cita al
        # modificarla (arts. 102-110 del Reglamento de IA): es texto del apartado en curso.
        if numero is not None and texto_de(numero).startswith("«"):
            numero = None
        if numero is not None:
            num = re.sub(r"(\d+)\s*([a-z]+)", r"\1 \2", texto_de(numero).rstrip(".").strip())
            numero.decompose()
            actual = Apartado(num)
            apartados.append(actual)
            segs = segmentos_de(hijo)
            if segs:  # el texto del apartado empieza con su número, como en el original
                segs[0].texto = f"{num}. {segs[0].texto}"
            actual.segmentos += segs
            continue
        # Solo los puntos numerados o con letra abren apartado; las viñetas ("—") son texto del punto.
        if listas_como_apartados and _es_lista(hijo) and re.fullmatch(r"\w+[.)]?", _partes_lista(hijo)[0]):
            etiqueta, _ = _partes_lista(hijo)
            actual = Apartado(etiqueta.rstrip(".)").strip())
            apartados.append(actual)
            # Dentro del punto del anexo, sus letras quedan como nivel 0; el primer segmento es el
            # propio punto ("1. Biometría..."), cuya etiqueta ya es el número de apartado.
            segs = [Segmento(s.texto, s.etiqueta, max(s.nivel - 1, 0)) for s in segmentos_de(hijo)]
            if segs:
                segs[0].etiqueta = ""
            actual.segmentos += segs
            continue
        segs = segmentos_de(hijo)
        if not segs:
            continue
        if actual is None:
            actual = Apartado("")
            apartados.append(actual)
        actual.segmentos += segs
    return apartados


def _titulo_division(div):
    """'CAPÍTULO IV — Responsable del tratamiento...' a partir de los títulos de un div de división."""
    partes = [texto_de(p) for p in div.find_all("p", class_=["title-division-1", "title-division-2"], recursive=False)]
    return " — ".join(p for p in partes if p)


# --- EUR-Lex: consolidado (articulado + anexos) ----------------------------------------------------

def parsear_eurlex_consolidado(ruta, norma, url):
    sopa = cargar_html(ruta)
    articulos = []

    for div in sopa.find_all("div", id=re.compile(r"^art_\d+[a-z]*$")):
        numero = div["id"].removeprefix("art_")
        titulo = div.find("p", class_="title-article-norm", recursive=False)
        subtitulo = div.find("div", class_="eli-title", recursive=False)
        capitulo = div.find_parent("div", id=re.compile(r"^cpt_[IVXLC]+$"))
        seccion = div.find_parent("div", id=re.compile(r"\.sct_\d+$"))
        articulos.append(Articulo(
            norma=norma, tipo="articulado", articulo=numero,
            titulo_articulo=texto_de(subtitulo) if subtitulo else "",
            capitulo=_titulo_division(capitulo) if capitulo else "",
            seccion=_titulo_division(seccion) if seccion else "",
            url=f"{url}#{div['id']}",
            apartados=_apartados_de(div, saltar={titulo, subtitulo}),
        ))

    for div in sopa.find_all("div", id=re.compile(r"^anx_[IVXLC]+$")):
        nombre = div.find("p", class_="title-annex-1")
        # El título suele ir en title-annex-2; en algún anexo es un segundo title-annex-1.
        titulo = div.find("p", class_="title-annex-2") or (div.find_all("p", class_="title-annex-1")[1:] or [None])[0]
        saltar = {nombre, titulo} | {p for p in div.find_all("p", recursive=False) if not texto_de(p)}
        articulos.append(Articulo(
            norma=norma, tipo="anexo", articulo="Anexo " + div["id"].removeprefix("anx_"),
            titulo_articulo=texto_de(titulo) if titulo else "", capitulo="", seccion="",
            url=f"{url}#{div['id']}",
            apartados=_apartados_de(div, saltar=saltar, es_anexo=True),
        ))
    return articulos


# --- EUR-Lex: original (solo considerandos) --------------------------------------------------------

def parsear_eurlex_considerandos(ruta, norma, url):
    sopa = cargar_html(ruta)
    articulos = []
    for div in sopa.find_all("div", id=re.compile(r"^rct_\d+$")):
        numero = div["id"].removeprefix("rct_")
        celdas = div.find_all("td")
        texto = texto_de(celdas[1]) if len(celdas) >= 2 else texto_de(div)
        articulos.append(Articulo(
            norma=norma, tipo="considerando", articulo=f"Considerando {numero}", titulo_articulo="",
            capitulo="", seccion="", url=f"{url}#{div['id']}",
            apartados=[Apartado("", [Segmento(f"({numero}) {texto}")])],
        ))
    return articulos


# --- BOE: XML de legislación consolidada -----------------------------------------------------------

PATRON_APARTADO_BOE = re.compile(r"^(\d+(?: (?:bis|ter|quater|quinquies))?)\.\s")
PATRON_LETRA_BOE = re.compile(r"^([a-zñ](?: bis| ter)?)\)\s")
PATRON_ROMANO = re.compile(r"^[IVXLC]+$")
CLASES_APERTURA_BOE = {"parrafo", "parrafo_2"}  # solo estos párrafos abren apartados o letras


def _apartados_boe(parrafos, abre_apartado):
    apartados = []
    actual = None
    for p in parrafos:
        texto = texto_de(p)
        if not texto:
            continue
        clase = p.get("class", "")
        numero = abre_apartado(texto, clase)
        if numero is not None:
            actual = Apartado(numero)
            apartados.append(actual)
            if PATRON_ROMANO.match(texto):  # título de sección del preámbulo: no es contenido
                continue
            actual.segmentos.append(Segmento(texto))
            continue
        if actual is None:
            actual = Apartado("")
            apartados.append(actual)
        letra = PATRON_LETRA_BOE.match(texto) if clase in CLASES_APERTURA_BOE else None
        actual.segmentos.append(Segmento(texto, letra.group(1) + ")" if letra else ""))
    return apartados


def _apartado_articulo(texto, clase):
    m = PATRON_APARTADO_BOE.match(texto) if clase in CLASES_APERTURA_BOE else None
    return m.group(1) if m else None


def _apartado_preambulo(texto, clase):
    return texto if clase == "centro_redonda" and PATRON_ROMANO.match(texto) else None


def parsear_boe(ruta, norma, url):
    with open(ruta, encoding="utf-8") as f:
        sopa = BeautifulSoup(f, "xml")

    articulos = []
    titulo = capitulo = seccion = ""
    for bloque in sopa.find_all("bloque"):
        version = bloque.find_all("version")[-1]  # la última versión es la vigente
        # Notas del BOE ("Se modifica por...", "Téngase en cuenta..."): van en <blockquote>.
        for nota in version.find_all(["blockquote"]) + version.find_all("p", class_="nota_pie"):
            nota.decompose()
        parrafos = version.find_all("p")
        tipo_bloque, nombre = bloque["tipo"], bloque["titulo"]

        if tipo_bloque == "encabezado":
            encabezado = ". ".join(texto_de(p) for p in parrafos if texto_de(p))
            if nombre.startswith("TÍTULO"):
                titulo, capitulo, seccion = encabezado, "", ""
            elif nombre.startswith("CAPÍTULO"):
                capitulo, seccion = encabezado, ""
            else:
                seccion = encabezado
            continue

        if tipo_bloque == "preambulo":
            articulos.append(Articulo(
                norma=norma, tipo="preambulo", articulo="Preámbulo", titulo_articulo="",
                capitulo="", seccion="", url=f"{url}#{bloque['id']}",
                apartados=_apartados_boe(parrafos, _apartado_preambulo),
            ))
            continue

        if tipo_bloque != "precepto":  # firma
            continue

        cabecera = version.find("p", class_="articulo")
        texto_cabecera = texto_de(cabecera) if cabecera else nombre
        titulo_articulo = texto_cabecera.removeprefix(nombre).strip(" .")
        cuerpo = [p for p in parrafos if p is not cabecera]
        es_articulo = nombre.startswith("Artículo ")
        articulos.append(Articulo(
            norma=norma, tipo="articulado",
            articulo=nombre.removeprefix("Artículo ") if es_articulo else nombre,
            titulo_articulo=titulo_articulo,
            # Las disposiciones de la parte final no pertenecen al último título/capítulo.
            capitulo=" > ".join(x for x in (titulo, capitulo) if x) if es_articulo else "",
            seccion=seccion if es_articulo else "",
            url=f"{url}#{bloque['id']}",
            apartados=_apartados_boe(cuerpo, _apartado_articulo),
        ))
    return articulos


PARSERS = {
    "eurlex_consolidado": parsear_eurlex_consolidado,
    "eurlex_original": parsear_eurlex_considerandos,
    "boe_xml": parsear_boe,
}
