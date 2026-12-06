"""Tests de la recuperación (sin APIs ni descarga del modelo de re-ranking).

BM25 se prueba con los chunks reales; el ensemble, el re-ranker y la composición, con dobles.
"""
import pytest
from langchain_classic.retrievers import ContextualCompressionRetriever, EnsembleRetriever
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from asistente_rgpd_ia.ingest import cargar_articulos, trocear
from asistente_rgpd_ia.retrieval import (
    BM25,
    Recortar,
    RerankerCrossEncoder,
    crear_retriever,
    fusion_rrf,
    tokenizar,
    tokenizar_consulta,
    tokens_referencia,
)

# --- Tokenizador -----------------------------------------------------------------------------------

def test_formas_de_citar_un_apartado_dan_el_mismo_token():
    for consulta in ["art. 28.3", "artículo 28.3", "Artículo 28.3.", "28.3"]:
        assert tokenizar(consulta) == ["28.3"]


def test_tokenizar_ignora_tildes_mayusculas_y_palabras_vacias():
    assert tokenizar("¿Qué NOTIFICACIÓN de la brecha?") == ["notificacion", "brecha"]
    assert tokenizar("art. 5.1.e) y artículo 4a") == ["5.1.e", "4a"]


def test_consulta_con_norma_genera_tokens_combinados():
    assert "rgpd:28.3" in tokenizar_consulta("¿Qué dice el art. 28.3 del RGPD?")
    assert "ria:6" in tokenizar_consulta("artículo 6 del Reglamento de IA")
    assert not any(":" in t for t in tokenizar_consulta("artículo 28.3"))


def test_tokens_referencia_incluyen_letras_del_texto():
    metadata = {"norma": "RGPD", "tipo": "articulado", "articulo": "5", "apartado": "1"}
    tokens = tokens_referencia(metadata, "RGPD · Artículo 5\n1. Los datos serán:\na) tratados...\ne) mantenidos...")
    assert {"5", "5.1", "5.1.a", "5.1.e", "rgpd:5.1.e"} <= set(tokens)


def test_tokens_referencia_de_considerando_solo_norma():
    assert tokens_referencia({"norma": "RGPD", "tipo": "considerando", "articulo": "Considerando 85"}, "") == ["rgpd"]


# --- BM25 con el corpus real -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def bm25():
    documentos, ids = trocear(cargar_articulos())
    retriever = BM25.desde_documentos(documentos, k=5)
    id_de = {id(d): i for d, i in zip(documentos, ids, strict=True)}
    return lambda consulta: [id_de[id(d)] for d in retriever.invoke(consulta)]


def test_bm25_encuentra_articulo_28_3(bm25):
    assert bm25("art. 28.3 RGPD")[0].startswith("RGPD|articulado|28|3|")
    assert any(i.startswith("RGPD|articulado|28|3|") for i in bm25("artículo 28.3"))


def test_bm25_encuentra_72_horas(bm25):
    assert bm25("72 horas")[0] == "RGPD|articulado|33|1|"


def test_bm25_encuentra_letra_dentro_de_un_apartado(bm25):
    assert bm25("art. 5.1.e RGPD")[0] == "RGPD|articulado|5|1|"


def test_bm25_distingue_la_norma(bm25):
    assert bm25("artículo 34 LOPDGDD")[0].startswith("LOPDGDD|articulado|34|")
    assert bm25("art. 28.3 del Reglamento de IA")[0] == "RIA|articulado|28|3|"


# --- Ensemble, re-ranking y composición (con dobles) -----------------------------------------------

class RetrieverFijo(BaseRetriever):
    documentos: list[Document]

    def _get_relevant_documents(self, query, *, run_manager):
        return self.documentos


class CrossEncoderFalso:
    """Puntúa por longitud del fragmento (cuanto más largo, mejor) y guarda los pares recibidos."""

    def __init__(self):
        self.pares = []

    def predict(self, pares, **kwargs):
        self.pares += pares
        return [len(texto) for _, texto in pares]


def doc(texto):
    return Document(page_content=texto, metadata={})


def test_ensemble_fusiona_y_elimina_duplicados():
    a, b, c = doc("a"), doc("bb"), doc("ccc")
    ensemble = EnsembleRetriever(retrievers=[RetrieverFijo(documentos=[a, b]), RetrieverFijo(documentos=[b, c])],
                                 weights=[0.5, 0.5])
    resultado = [d.page_content for d in ensemble.invoke("x")]
    assert resultado[0] == "bb"  # está en las dos listas: suma puntuación RRF
    assert sorted(resultado) == ["a", "bb", "ccc"]


def test_reranker_ordena_por_puntuacion_y_se_queda_con_top_n():
    modelo = CrossEncoderFalso()
    reranker = RerankerCrossEncoder(modelo=modelo, top_n=2)
    candidatos = [doc("a"), Document(id="id-ccc", page_content="ccc"), doc("bb")]
    resultado = reranker.compress_documents(candidatos, "pregunta")
    assert [d.page_content for d in resultado] == ["ccc", "bb"]
    assert resultado[0].metadata["puntuacion_rerank"] == 3
    assert resultado[0].id == "id-ccc"  # conserva el id del chunk
    assert {q for q, _ in modelo.pares} == {"pregunta"}


def test_reranker_limita_candidatos_y_quita_duplicados():
    modelo = CrossEncoderFalso()
    reranker = RerankerCrossEncoder(modelo=modelo, top_n=5, max_candidatos=3)
    entrada = [doc("a"), doc("a"), doc("bb"), doc("ccc"), doc("dddd")]
    resultado = reranker.compress_documents(entrada, "q")
    assert len(modelo.pares) == 3  # solo puntúa los 3 primeros candidatos distintos
    assert [d.page_content for d in resultado] == ["ccc", "bb", "a"]


def test_fusion_rrf_premia_lo_que_aparece_en_varias_listas():
    a, b, c, d = doc("a"), doc("b"), doc("c"), doc("d")
    fusionados = fusion_rrf([[a, b, c], [d, b], [b, a]])
    assert [x.page_content for x in fusionados][:2] == ["b", "a"]
    assert len(fusionados) == 4


def test_recortar_mantiene_el_orden():
    recortados = Recortar(top_n=2).compress_documents([doc("a"), doc("b"), doc("c")], "q")
    assert [d.page_content for d in recortados] == ["a", "b"]


class VectorstoreFalso:
    def __init__(self, documentos):
        self.documentos = documentos

    def as_retriever(self, **kwargs):
        return RetrieverFijo(documentos=self.documentos)


@pytest.mark.parametrize("modo,compresor,ensemble", [
    ("vectorial", Recortar, False),
    ("hibrido", Recortar, True),
    ("hibrido_rerank", RerankerCrossEncoder, True),
])
def test_crear_retriever_compone_cada_modo(modo, compresor, ensemble):
    documentos = [doc(f"fragmento {i}" + "x" * i) for i in range(8)]
    retriever = crear_retriever(modo=modo, vectorstore=VectorstoreFalso(documentos), documentos=documentos,
                                modelo_reranker=CrossEncoderFalso(), multi_query=False)
    assert isinstance(retriever, ContextualCompressionRetriever)
    assert isinstance(retriever.base_compressor, compresor)
    assert isinstance(retriever.base_retriever, EnsembleRetriever) == ensemble
    assert len(retriever.invoke("fragmento")) == 5


def test_rerank_recibe_la_pregunta_original():
    documentos = [doc(f"texto {i}") for i in range(3)]
    modelo = CrossEncoderFalso()
    retriever = crear_retriever(modo="hibrido_rerank", vectorstore=VectorstoreFalso(documentos),
                                documentos=documentos, modelo_reranker=modelo, multi_query=False)
    retriever.invoke("pregunta original")
    assert {q for q, _ in modelo.pares} == {"pregunta original"}


def test_modo_desconocido():
    with pytest.raises(ValueError):
        crear_retriever(modo="otro", vectorstore=VectorstoreFalso([]))
