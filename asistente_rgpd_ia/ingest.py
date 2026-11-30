"""Ingesta del corpus normativo: parseo, troceado por artículo y apartado, e indexación.

Origen: curso-langchain/Tema3/Asistente_Legal_RAG/1.3_build_vectorstore_limpio.py (reescrito en la
Fase 2: el troceado por caracteres sobre PDF se sustituye por un troceado que respeta la estructura).

Reglas del troceado (límites en config.py):
- Un chunk nunca mezcla artículos (ni considerandos, ni anexos).
- La unidad base es el apartado. Si un apartado supera MAX_CARACTERES_CHUNK, se parte por sus letras
  (o por párrafos) y la frase de entrada ("...estipulará, en particular, que el encargado:") se
  repite en cada trozo para que no pierda el sentido.
- Los apartados consecutivos del mismo artículo se agrupan si alguno no llega a MIN_CARACTERES_CHUNK.
- Cada chunk empieza con una línea de encabezado ("RGPD · Artículo 33. Notificación... · Apartado 1")
  que ayuda a la búsqueda; el texto normativo va a partir de la segunda línea.

Salidas: data/chunks.jsonl (para BM25, sin volver a parsear) y la colección de Chroma.

Uso (desde la raíz del proyecto):
    python -m asistente_rgpd_ia.ingest                  # parsea, trocea, guarda el JSONL e indexa
    python -m asistente_rgpd_ia.ingest --sin-embeddings # solo genera el JSONL (no llama a la API)
"""
import argparse
import json
import re
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain_core.documents import Document

from asistente_rgpd_ia.config import (
    CARPETA_CORPUS,
    CHROMA_DB_PATH,
    CHUNKS_JSONL,
    EMBEDDING_MODEL,
    FUENTES,
    MAX_CARACTERES_CHUNK,
    MIN_CARACTERES_CHUNK,
    NOMBRES_NORMA,
)
from asistente_rgpd_ia.parseo import PARSERS

# Carga OPENAI_API_KEY desde el archivo .env.
load_dotenv()

@dataclass
class Pieza:
    """Trozo de un artículo antes de convertirse en chunk."""
    apartados: list[str]  # números de apartado que contiene ("1", "1 bis"...)
    letras: str           # "a-d" si es un trozo de un apartado partido por letras
    texto: str
    completo: bool        # True si contiene apartados enteros (solo esas piezas se agrupan)


# --- Carga -----------------------------------------------------------------------------------------

def cargar_articulos():
    articulos = []
    for fuente in FUENTES:
        parser = PARSERS[fuente["formato"]]
        articulos += parser(CARPETA_CORPUS / fuente["archivo"], fuente["norma"], fuente["url"])
    return articulos


# --- Troceado --------------------------------------------------------------------------------------

def unir(segmentos):
    return "\n".join(s.texto for s in segmentos)


def partir_texto_largo(texto, maximo):
    """Último recurso para un único párrafo enorme: corta por frases (y, si hace falta, por palabras)."""
    trozos, actual = [], ""
    for frase in re.split(r"(?<=[.;:])\s+", texto):
        while len(frase) > maximo:  # frase sin puntuación más larga que el máximo
            corte = frase.rfind(" ", 0, maximo)
            corte = corte if corte > 0 else maximo
            if actual:
                trozos.append(actual)
                actual = ""
            trozos.append(frase[:corte])
            frase = frase[corte:].strip()
        if actual and len(actual) + 1 + len(frase) > maximo:
            trozos.append(actual)
            actual = frase
        else:
            actual = f"{actual} {frase}".strip()
    if actual:
        trozos.append(actual)
    return trozos


def _rango(etiquetas):
    limpias = [e.strip(".)") for e in etiquetas if e]
    if not limpias:
        return ""
    return limpias[0] if limpias[0] == limpias[-1] else f"{limpias[0]}-{limpias[-1]}"


def partir_apartado(apartado, maximo=MAX_CARACTERES_CHUNK):
    """Devuelve las piezas de un apartado: una sola si cabe; si no, partido por letras o párrafos."""
    texto = unir(apartado.segmentos)
    if len(texto) <= maximo:
        return [Pieza([apartado.numero], "", texto, True)]

    # Entrada = párrafos antes de la primera letra; cada letra arrastra lo que cuelga de ella.
    entrada, bloques = [], []
    for segmento in apartado.segmentos:
        if segmento.etiqueta and segmento.nivel == 0:
            bloques.append([segmento])
        elif bloques:
            bloques[-1].append(segmento)
        else:
            entrada.append(segmento)
    if not bloques:  # sin letras: se parte por párrafos
        bloques, entrada = [[s] for s in entrada], []

    texto_entrada = unir(entrada)
    repetida = texto_entrada if len(texto_entrada) <= maximo // 2 else ""
    piezas = []
    if texto_entrada and not repetida:  # entrada demasiado larga para repetirla: va sola
        piezas += [Pieza([apartado.numero], "", t, False) for t in partir_texto_largo(texto_entrada, maximo)]

    def crear(grupo):
        cuerpo = "\n".join(unir(b) for b in grupo)
        letras = _rango([b[0].etiqueta for b in grupo])
        return Pieza([apartado.numero], letras, f"{repetida}\n{cuerpo}" if repetida else cuerpo, False)

    grupo, tamano = [], len(repetida)
    for bloque in bloques:
        texto_bloque = unir(bloque)
        if len(repetida) + 1 + len(texto_bloque) > maximo:  # una sola letra no cabe
            if grupo:
                piezas.append(crear(grupo))
                grupo, tamano = [], len(repetida)
            letras = _rango([bloque[0].etiqueta])
            for trozo in partir_texto_largo(texto_bloque, maximo - len(repetida) - 1):
                piezas.append(Pieza([apartado.numero], letras, f"{repetida}\n{trozo}" if repetida else trozo, False))
            continue
        if grupo and tamano + 1 + len(texto_bloque) > maximo:
            piezas.append(crear(grupo))
            grupo, tamano = [], len(repetida)
        grupo.append(bloque)
        tamano += 1 + len(texto_bloque)
    if grupo:
        piezas.append(crear(grupo))
    return piezas


def agrupar_cortas(piezas, minimo=MIN_CARACTERES_CHUNK, maximo=MAX_CARACTERES_CHUNK):
    """Une piezas consecutivas (apartados enteros) cuando alguna es más corta que el mínimo."""
    resultado = []
    for pieza in piezas:
        anterior = resultado[-1] if resultado else None
        if (anterior and anterior.completo and pieza.completo
                and (len(anterior.texto) < minimo or len(pieza.texto) < minimo)
                and len(anterior.texto) + 1 + len(pieza.texto) <= maximo):
            resultado[-1] = Pieza(anterior.apartados + pieza.apartados, "",
                                  f"{anterior.texto}\n{pieza.texto}", True)
        else:
            resultado.append(pieza)
    return resultado


def encabezado(articulo, apartado, letras):
    nombre = NOMBRES_NORMA[articulo.norma]
    if articulo.tipo == "articulado" and not articulo.articulo.startswith("Disposición"):
        titulo = f"Artículo {articulo.articulo}"
    else:
        titulo = articulo.articulo
    if articulo.titulo_articulo:
        titulo += f". {articulo.titulo_articulo}"
    partes = [nombre, titulo]
    if apartado:
        tipo_division = {"anexo": "Punto", "preambulo": "Sección"}.get(articulo.tipo, "Apartado")
        plural = "s" if "-" in apartado else ""
        partes.append(f"{tipo_division}{plural} {apartado}")
    if letras:
        partes.append(f"Letra{'s' if '-' in letras else ''} {letras}")
    return " · ".join(partes)


def trocear(articulos):
    """Convierte los artículos parseados en Documents de LangChain con metadatos e id estable."""
    documentos, ids, vistos = [], [], {}
    for articulo in articulos:
        piezas = [p for apartado in articulo.apartados for p in partir_apartado(apartado)]
        for pieza in agrupar_cortas(piezas):
            numeros = [n for n in pieza.apartados if n]
            apartado = _rango(numeros) if len(numeros) > 1 else (numeros[0] if numeros else "")
            metadata = {
                "norma": articulo.norma,
                "tipo": articulo.tipo,
                "capitulo": articulo.capitulo,
                "seccion": articulo.seccion,
                "articulo": articulo.articulo,
                "apartado": apartado,
                "letras": pieza.letras,
                "titulo_articulo": articulo.titulo_articulo,
                "url": articulo.url,
            }
            contenido = encabezado(articulo, apartado, pieza.letras) + "\n" + pieza.texto
            documentos.append(Document(page_content=contenido, metadata=metadata))

            # Id legible y estable ("RGPD|articulado|33|1|"); un contador desambigua los trozos
            # de un apartado partido por párrafos, que comparten apartado y letras.
            base = "|".join([articulo.norma, articulo.tipo, articulo.articulo, apartado, pieza.letras])
            n = vistos.get(base, 0)
            vistos[base] = n + 1
            ids.append(base if n == 0 else f"{base}|{n + 1}")
    return documentos, ids


def texto_normativo(documento):
    """Texto del chunk sin la línea de encabezado (contra él se validarán las citas en la Fase 4)."""
    return documento.page_content.split("\n", 1)[1]


# --- Persistencia ----------------------------------------------------------------------------------

def guardar_chunks(documentos, ids, ruta=CHUNKS_JSONL):
    with open(ruta, "w", encoding="utf-8") as f:
        for id_, doc in zip(ids, documentos, strict=True):
            f.write(json.dumps({"id": id_, "texto": doc.page_content, "metadata": doc.metadata},
                               ensure_ascii=False) + "\n")


def cargar_chunks(ruta=CHUNKS_JSONL):
    """Lee el JSONL y devuelve (documentos, ids). Lo usará BM25 en la Fase 3."""
    documentos, ids = [], []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            registro = json.loads(linea)
            documentos.append(Document(id=registro["id"], page_content=registro["texto"],
                                       metadata=registro["metadata"]))
            ids.append(registro["id"])
    return documentos, ids


# --- Indexación ------------------------------------------------------------------------------------

def indexar(documentos, ids):
    """Recrea la colección de Chroma desde cero.

    Se recrea siempre (en lugar de actualizar) para que no queden vectores huérfanos de chunks que
    han desaparecido al cambiar el corpus o el troceado.
    """
    from langchain_chroma import Chroma
    from langchain_openai import OpenAIEmbeddings

    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    Chroma(embedding_function=embeddings, persist_directory=CHROMA_DB_PATH).delete_collection()
    vectorstore = Chroma.from_documents(documentos, embedding=embeddings, ids=ids,
                                        persist_directory=CHROMA_DB_PATH)
    return len(vectorstore.get()["ids"])


def construir(sin_embeddings=False):
    articulos = cargar_articulos()
    print(f"Se parsearon {len(articulos)} unidades (artículos, disposiciones, anexos, considerandos).")

    documentos, ids = trocear(articulos)
    guardar_chunks(documentos, ids)
    print(f"Se crearon {len(documentos)} chunks -> {CHUNKS_JSONL}")

    if sin_embeddings:
        return
    total = indexar(documentos, ids)
    print(f"La base contiene {total} vectores en {CHROMA_DB_PATH}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parsea, trocea e indexa el corpus normativo.")
    parser.add_argument("--sin-embeddings", action="store_true",
                        help="Solo genera data/chunks.jsonl, sin llamar a la API de OpenAI")
    args = parser.parse_args()
    construir(args.sin_embeddings)
