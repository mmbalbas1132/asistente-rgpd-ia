"""Configuración central del asistente (modelos, rutas y parámetros de recuperación).

Origen: curso-langchain/Tema3/Asistente_Legal_RAG/1.1_config_limpio.py
"""
from pathlib import Path

# --- Rutas ---------------------------------------------------------------------------------------
# Raíz del proyecto calculada desde este archivo (asistente_rgpd_ia/ -> raíz): funciona igual
# lo ejecutes desde la terminal, el IDE o Streamlit.
RAIZ = Path(__file__).resolve().parent.parent
CARPETA_DATOS = RAIZ / "data"
CARPETA_CORPUS = CARPETA_DATOS / "corpus"        # textos de RGPD, LOPDGDD y Reglamento de IA
CHROMA_DB_PATH = str(CARPETA_DATOS / "chroma_db")  # base vectorial (no se sube a git)
CHUNKS_JSONL = CARPETA_DATOS / "chunks.jsonl"      # chunks persistidos para BM25 (Fase 2)

# --- Corpus --------------------------------------------------------------------------------------
# Cada fuente es un fichero de data/corpus/ (descargado con scripts/descargar_corpus.py, sin modificar).
# formato: "eurlex_consolidado" (articulado + anexos), "eurlex_original" (solo se usan los
# considerandos, que los textos consolidados no incluyen) o "boe_xml" (API de datos abiertos del BOE).
# Los textos de EUR-Lex se piden a la API REST de la Oficina de Publicaciones (Cellar): la web de
# EUR-Lex tiene un reto anti-bot que impide la descarga automatizada.
CELLAR = "https://publications.europa.eu/resource/celex/"
EURLEX_HTML = "https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:"
FUENTES = [
    {"norma": "RGPD", "formato": "eurlex_consolidado", "archivo": "rgpd_consolidado.html",
     "id": "02016R0679-20160504", "descarga": CELLAR + "02016R0679-20160504",
     "url": EURLEX_HTML + "02016R0679-20160504"},
    {"norma": "RGPD", "formato": "eurlex_original", "archivo": "rgpd_original.html",
     "id": "32016R0679", "descarga": CELLAR + "32016R0679", "url": EURLEX_HTML + "32016R0679"},
    {"norma": "RIA", "formato": "eurlex_consolidado", "archivo": "ria_consolidado.html",
     "id": "02024R1689-20260727", "descarga": CELLAR + "02024R1689-20260727",
     "url": EURLEX_HTML + "02024R1689-20260727"},
    {"norma": "RIA", "formato": "eurlex_original", "archivo": "ria_original.html",
     "id": "32024R1689", "descarga": CELLAR + "32024R1689", "url": EURLEX_HTML + "32024R1689"},
    {"norma": "LOPDGDD", "formato": "boe_xml", "archivo": "lopdgdd.xml", "id": "BOE-A-2018-16673",
     "descarga": "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2018-16673/texto",
     "url": "https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673"},
]

# Nombre legible de cada norma (en los metadatos se usan las claves cortas).
NOMBRES_NORMA = {"RGPD": "RGPD", "LOPDGDD": "LOPDGDD", "RIA": "Reglamento de IA"}

# --- Modelos (OpenAI) ----------------------------------------------------------------------------
EMBEDDING_MODEL = "text-embedding-3-large"
QUERY_MODEL = "gpt-4o-mini"      # reescritura de consultas (MultiQuery) y tareas auxiliares
GENERATION_MODEL = "gpt-4o"      # respuesta final y veredictos de auditoría

# --- Troceado (por artículo y apartado) -----------------------------------------------------------
# Un chunk nunca mezcla artículos. Los apartados más largos que MAX se parten por sus letras (o por
# párrafos); los apartados consecutivos más cortos que MIN se agrupan dentro del mismo artículo.
MAX_CARACTERES_CHUNK = 2000
MIN_CARACTERES_CHUNK = 150

# --- Recuperación (Fase 3) ------------------------------------------------------------------------
# Modo por defecto: "vectorial" | "hibrido" (BM25 + vectorial) | "hibrido_rerank" (+ cross-encoder).
MODO_RECUPERACION = "hibrido_rerank"
CANDIDATOS_POR_RETRIEVER = 20      # k de BM25 y de la búsqueda vectorial
HYBRID_WEIGHTS = [0.5, 0.5]        # pesos del ensemble (RRF): [BM25, vectorial]
ENABLE_MULTI_QUERY = True          # 3 variantes de la pregunta + la original

# Re-ranking con cross-encoder local (en CPU, ~6 s para 20 candidatos). La primera vez descarga el
# modelo (~2,2 GB).
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
RERANKER_MAX_TOKENS = 1024         # los chunks tienen como mucho ~2000 caracteres (~600 tokens)
RERANKER_LOTE = 4                  # pares por lote (en CPU, lotes pequeños evitan relleno)
CANDIDATOS_RERANK = 20             # candidatos (tras fusionar con RRF) que puntúa el cross-encoder
RERANK_TOP_N = 5                   # fragmentos que recibe el modelo (en todos los modos)

# --- Citas y abstención (Fase 4) ------------------------------------------------------------------
CITA_MIN_CARACTERES = 20           # una cita más corta no respalda nada ("el responsable")

# --- Evaluación (Fase 6) --------------------------------------------------------------------------
EVAL_JUEZ_MODEL = "gpt-4o"         # juez de Ragas (el más fiable de los dos con texto jurídico)

# --- Respaldo web (Fase 9) -----------------------------------------------------------------------
ENABLE_WEB_FALLBACK = False       # valor inicial del interruptor de la interfaz
WEB_MAX_RESULTADOS = 5
WEB_PROFUNDIDAD = "advanced"       # profundidad de búsqueda de Tavily
WEB_MAX_EXTRACTO = 500             # caracteres del extracto que se muestra de cada resultado
WEB_FALLBACK_DOMAINS = [
    "eur-lex.europa.eu",
    "aepd.es",
    "edpb.europa.eu",
    "digital-strategy.ec.europa.eu",
]

# --- Auditoría (Fase 7) --------------------------------------------------------------------------
CHECKLIST_PATH = RAIZ / "asistente_rgpd_ia" / "audit" / "checklist.yaml"
CHECKLIST_CONTRATO_PATH = RAIZ / "asistente_rgpd_ia" / "audit" / "checklist_contrato.yaml"
