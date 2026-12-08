"""Recuperación híbrida (BM25 + vectorial) con re-ranking por cross-encoder.

Composición (modo "hibrido_rerank", el de por defecto):

    pregunta ─► [MultiQuery: pregunta + 3 variantes]
                    └─► cada una: BM25 (k=20) + vectorial (k=20) ─► EnsembleRetriever (RRF ponderado)
             ─► fusión RRF de las listas de las variantes ─► 20 primeros candidatos
             ─► cross-encoder con la pregunta ORIGINAL ─► 5 mejores

Modos (para comparar en la Fase 6): "vectorial", "hibrido", "hibrido_rerank". Los dos primeros se
quedan con los RERANK_TOP_N primeros candidatos, para que el modelo reciba siempre el mismo número de
fragmentos y la comparación sea justa.

BM25 y el re-ranker son propios (unas pocas líneas sobre rank-bm25 y sentence-transformers) en lugar
de BM25Retriever y HuggingFaceCrossEncoder, que viven en langchain-community (en retirada). Además,
el tokenizador propio permite que "art. 28.3" encuentre el chunk del artículo 28, apartado 3.
"""
import re
import unicodedata
from functools import cache
from typing import Any

from langchain_classic.retrievers import ContextualCompressionRetriever, EnsembleRetriever
from langchain_classic.retrievers.multi_query import MultiQueryRetriever
from langchain_core.documents import BaseDocumentCompressor, Document
from langchain_core.prompts import PromptTemplate
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict
from rank_bm25 import BM25Okapi

from asistente_rgpd_ia.cola import TURNO_RERANKER
from asistente_rgpd_ia.config import (
    CANDIDATOS_POR_RETRIEVER,
    CANDIDATOS_RERANK,
    CHROMA_DB_PATH,
    EMBEDDING_MODEL,
    ENABLE_MULTI_QUERY,
    HYBRID_WEIGHTS,
    MODO_RECUPERACION,
    QUERY_MODEL,
    RERANK_TOP_N,
    RERANKER_LOTE,
    RERANKER_MAX_TOKENS,
    RERANKER_MODEL,
)
from asistente_rgpd_ia.prompts import MULTI_QUERY_PROMPT

MODOS = ("vectorial", "hibrido", "hibrido_rerank")

# --- Tokenizador para BM25 -------------------------------------------------------------------------

# Palabras vacías del español (lista corta y propia) + términos que aparecen en casi todos los chunks.
PALABRAS_VACIAS = set("""
a al algo ante antes como con contra cual cuando de del desde donde durante e el ella ellas ellos en
entre era es esa ese eso esta este esto estos estas fue ha han hasta la las le les lo los mas me mi
muy ni no nos o otra otro para pero por que quien se sea segun ser si sin sobre su sus tambien tan
te tiene toda todo todos tu un una uno unos unas y ya
articulo articulos art arts apartado apartados apdo letra letras
""".split())

# Números con puntos ("28.3", "5.1.e"), números de artículo con letra ("4a") y palabras.
PATRON_TOKEN = re.compile(r"\d+(?:\.\d+)+(?:\.[a-z](?![a-z]))?|\d+[a-z]?(?![a-z])|[a-z]+")


def normalizar(texto):
    """Minúsculas y sin tildes (la ñ pasa a n, igual en la consulta que en los chunks)."""
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def tokenizar(texto):
    return [t for t in PATRON_TOKEN.findall(normalizar(texto)) if t not in PALABRAS_VACIAS]


# Cómo se nombra cada norma en una consulta -> clave de la norma en los metadatos.
PATRONES_NORMA = {
    "rgpd": re.compile(r"\b(rgpd|reglamento general de proteccion de datos|2016/679)\b"),
    "lopdgdd": re.compile(r"\b(lopdgdd|lopd|ley organica 3/2018)\b"),
    "ria": re.compile(r"\b(ria|reglamento de (ia|inteligencia artificial)|ai act|2024/1689)\b"),
}
PATRON_REFERENCIA = re.compile(r"^\d+[a-z]?(\.\d+[a-z]?)*(\.[a-z])?$")


def tokenizar_consulta(texto):
    """Como tokenizar(), y si la consulta nombra una norma añade "rgpd:28.3" por cada referencia.

    Así "art. 28.3 RGPD" prefiere el art. 28.3 del RGPD al del Reglamento de IA.
    """
    tokens = tokenizar(texto)
    normas = [n for n, patron in PATRONES_NORMA.items() if patron.search(normalizar(texto))]
    referencias = [t for t in tokens if PATRON_REFERENCIA.match(t)]
    return tokens + [f"{n}:{r}" for n in normas for r in referencias]


def _expandir(rango):
    """'1-3' -> ['1', '2', '3']; '1 bis' -> ['1bis']; '' -> []."""
    if not rango:
        return []
    inicio, _, fin = rango.partition("-")
    inicio, fin = inicio.replace(" ", ""), fin.replace(" ", "")
    if fin and inicio.isdigit() and fin.isdigit():
        return [str(n) for n in range(int(inicio), int(fin) + 1)]
    return [inicio] + ([fin] if fin else [])


def tokens_referencia(metadata, texto):
    """Tokens con la referencia del chunk, solos y con la norma: "28", "28.3", "28.3.a", "rgpd:28.3"...

    Las letras se sacan del propio texto (líneas que empiezan por "a)", "b)"...), de modo que un
    apartado entero con sus letras también responde a "art. 5.1.e".
    """
    norma = metadata.get("norma", "").lower()
    articulo = metadata.get("articulo", "")
    if metadata.get("tipo") != "articulado" or not re.fullmatch(r"\d+[a-z]?", articulo):
        return [norma]
    referencias = [articulo]
    apartados = _expandir(metadata.get("apartado", ""))
    letras = re.findall(r"^([a-z])\)", normalizar(texto), re.M)
    for apartado in apartados:
        referencias.append(f"{articulo}.{apartado}")
        if len(apartados) == 1:  # con varios apartados agrupados no se sabe de cuál es cada letra
            referencias += [f"{articulo}.{apartado}.{letra}" for letra in letras]
    return [norma] + referencias + [f"{norma}:{r}" for r in referencias]


class BM25(BaseRetriever):
    """Búsqueda por palabras clave (BM25 Okapi) sobre los chunks de data/chunks.jsonl."""

    model_config = ConfigDict(arbitrary_types_allowed=True)
    documentos: list[Document]
    indice: Any
    k: int = CANDIDATOS_POR_RETRIEVER

    @classmethod
    def desde_documentos(cls, documentos, k=CANDIDATOS_POR_RETRIEVER):
        corpus = [tokenizar(d.page_content) + tokens_referencia(d.metadata, d.page_content) for d in documentos]
        return cls(documentos=documentos, indice=BM25Okapi(corpus), k=k)

    def _get_relevant_documents(self, query, *, run_manager):
        puntuaciones = self.indice.get_scores(tokenizar_consulta(query))
        mejores = sorted(range(len(puntuaciones)), key=lambda i: puntuaciones[i], reverse=True)[:self.k]
        return [self.documentos[i] for i in mejores if puntuaciones[i] > 0]


# --- Fusión de varias listas (MultiQuery) ----------------------------------------------------------

def sin_duplicados(documentos):
    """Elimina fragmentos repetidos (mismo texto), conservando el primero."""
    vistos = set()
    return [d for d in documentos if not (d.page_content in vistos or vistos.add(d.page_content))]


def fusion_rrf(listas, c=60):
    """Reciprocal Rank Fusion: cada documento suma 1 / (c + posición) en cada lista en que aparece."""
    puntuacion, primero = {}, {}
    for lista in listas:
        for posicion, documento in enumerate(sin_duplicados(lista), 1):
            clave = documento.page_content
            puntuacion[clave] = puntuacion.get(clave, 0) + 1 / (c + posicion)
            primero.setdefault(clave, documento)
    return [primero[clave] for clave in sorted(puntuacion, key=puntuacion.get, reverse=True)]


class MultiQueryRRF(MultiQueryRetriever):
    """MultiQuery que fusiona con RRF las listas de cada variante en lugar de unirlas sin orden.

    Así los candidatos que aparecen arriba en varias variantes quedan primero, y tiene sentido
    quedarse con los N primeros antes del re-ranking.
    """

    def _get_relevant_documents(self, query, *, run_manager):
        consultas = self.generate_queries(query, run_manager)
        if self.include_original:
            consultas.append(query)
        listas = [self.retriever.invoke(q, config={"callbacks": run_manager.get_child()}) for q in consultas]
        return fusion_rrf(listas)


# --- Re-ranking ------------------------------------------------------------------------------------

class RerankerCrossEncoder(BaseDocumentCompressor):
    """Puntúa cada par (pregunta, fragmento) con un cross-encoder y se queda con los top_n mejores.

    `modelo` es cualquier objeto con predict(pares) -> puntuaciones (en los tests, uno falso).
    La puntuación se guarda en metadata["puntuacion_rerank"]. `prioritario`: pasa delante de los que no
    lo son (las preguntas, delante de los documentos; ver cola.py).
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)
    modelo: Any
    top_n: int = RERANK_TOP_N
    prioritario: bool = True
    max_candidatos: int = CANDIDATOS_RERANK  # el coste en CPU crece con cada par puntuado

    def compress_documents(self, documents, query, callbacks=None):
        documents = sin_duplicados(documents)[:self.max_candidatos]
        if not documents:
            return []
        # Lotes pequeños: con lotes grandes cada par se rellena hasta la longitud del más largo y en
        # CPU tarda el doble (medido: ~6 s frente a ~10 s para 20 pares).
        # El turno evita que varias consultas en paralelo (auditoría) se repartan los núcleos de la
        # CPU a la vez: en serie tardan menos en total.
        with TURNO_RERANKER.turno(self.prioritario):
            puntuaciones = self.modelo.predict([(query, d.page_content) for d in documents], batch_size=RERANKER_LOTE)
        ordenados = sorted(zip(puntuaciones, documents, strict=True), key=lambda par: par[0], reverse=True)
        return [Document(id=d.id, page_content=d.page_content, metadata={**d.metadata, "puntuacion_rerank": float(p)})
                for p, d in ordenados[:self.top_n]]


class Recortar(BaseDocumentCompressor):
    """Se queda con los top_n primeros candidatos, en su orden (modos sin re-ranking)."""

    top_n: int = RERANK_TOP_N

    def compress_documents(self, documents, query, callbacks=None):
        return sin_duplicados(documents)[:self.top_n]


@cache
def cargar_cross_encoder():
    """Carga el cross-encoder una sola vez (en CPU; la primera vez descarga ~2,2 GB)."""
    from sentence_transformers import CrossEncoder

    try:  # si ya está en la caché local, sin consultar a Hugging Face
        return CrossEncoder(RERANKER_MODEL, max_length=RERANKER_MAX_TOKENS, device="cpu", local_files_only=True)
    except OSError:
        return CrossEncoder(RERANKER_MODEL, max_length=RERANKER_MAX_TOKENS, device="cpu")


# --- Composición -----------------------------------------------------------------------------------

def cargar_vectorstore():
    from langchain_chroma import Chroma
    from langchain_openai import OpenAIEmbeddings

    return Chroma(embedding_function=OpenAIEmbeddings(model=EMBEDDING_MODEL), persist_directory=CHROMA_DB_PATH)


def crear_retriever(modo=None, vectorstore=None, documentos=None, modelo_reranker=None, multi_query=None,
                    prioritario=True):
    """Devuelve el retriever del modo indicado (por defecto, config.MODO_RECUPERACION).

    vectorstore, documentos (chunks para BM25) y modelo_reranker se pueden inyectar en los tests.
    prioritario=False cede el re-ranker a las preguntas (revisión de documentos).
    """
    modo = modo or MODO_RECUPERACION
    if modo not in MODOS:
        raise ValueError(f"Modo de recuperación desconocido: {modo!r} (opciones: {', '.join(MODOS)})")
    multi_query = ENABLE_MULTI_QUERY if multi_query is None else multi_query

    vectorstore = vectorstore or cargar_vectorstore()
    base = vectorstore.as_retriever(search_type="similarity", search_kwargs={"k": CANDIDATOS_POR_RETRIEVER})

    if modo != "vectorial":
        if documentos is None:
            from asistente_rgpd_ia.ingest import cargar_chunks
            documentos, _ = cargar_chunks()
        bm25 = BM25.desde_documentos(documentos)
        base = EnsembleRetriever(retrievers=[bm25, base], weights=HYBRID_WEIGHTS)

    if multi_query:
        from langchain_openai import ChatOpenAI

        # MultiQuery: el LLM genera 3 variantes; se busca con ellas y con la pregunta original, y las
        # listas se fusionan con RRF.
        base = MultiQueryRRF.from_llm(
            retriever=base,
            llm=ChatOpenAI(model=QUERY_MODEL, temperature=0),
            prompt=PromptTemplate.from_template(MULTI_QUERY_PROMPT),
            include_original=True,
        )

    if modo == "hibrido_rerank":
        # El compresor recibe la pregunta original, no las variantes de MultiQuery.
        compresor = RerankerCrossEncoder(modelo=modelo_reranker or cargar_cross_encoder(), prioritario=prioritario)
    else:
        compresor = Recortar()
    return ContextualCompressionRetriever(base_compressor=compresor, base_retriever=base)


def describir_configuracion(modo=None):
    """Texto breve de la configuración de recuperación (para la interfaz)."""
    modo = modo or MODO_RECUPERACION
    partes = {"vectorial": ["Vectorial"], "hibrido": ["BM25 + vectorial"],
              "hibrido_rerank": ["BM25 + vectorial", f"re-ranking ({RERANKER_MODEL.split('/')[-1]})"]}[modo]
    if ENABLE_MULTI_QUERY:
        partes.insert(0, "MultiQuery")
    return " → ".join(partes) + f" → {RERANK_TOP_N} fragmentos"
