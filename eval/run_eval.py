"""Evaluación del modo preguntas y respuestas con Ragas y métricas propias.

Compara tres configuraciones de recuperación (todas con MultiQuery y 5 fragmentos):
    vectorial | hibrido (BM25 + vectorial) | hibrido_rerank (+ cross-encoder)

Para cada configuración:
1. Ejecuta la cadena completa sobre eval/qa_dataset.jsonl y guarda cada resultado en bruto en
   eval/results/<modo>.jsonl (respuesta, citas, fragmentos con metadatos, latencia).
2. Calcula Ragas (juez: config.EVAL_JUEZ_MODEL) y lo guarda en eval/results/<modo>_ragas.json:
   - faithfulness y answer_relevancy: solo en preguntas con respuesta que no se abstuvieron;
   - context_precision y context_recall (con la respuesta de referencia): en todas las que tienen respuesta.
3. Resume las métricas (asistente_rgpd_ia/evaluacion.py) en eval/results/resumen.json y resumen.md.

Uso (desde la raíz del proyecto):
    python eval/run_eval.py                          # las tres configuraciones, con Ragas
    python eval/run_eval.py --modos hibrido_rerank --limite 3   # prueba rápida
    python eval/run_eval.py --sin-ragas              # solo métricas propias
    python eval/run_eval.py --solo-metricas          # recalcula el resumen con lo ya guardado
    python eval/run_eval.py --completar-ragas        # recalcula solo las métricas de Ragas que fallaron
"""
import argparse
import asyncio
import json
import sys
import time
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))  # permite ejecutar el script desde la raíz sin instalar el paquete

from dotenv import load_dotenv  # noqa: E402

from asistente_rgpd_ia.chain import consultar, crear_cadena  # noqa: E402
from asistente_rgpd_ia.config import (  # noqa: E402
    EMBEDDING_MODEL,
    EVAL_JUEZ_MODEL,
    GENERATION_MODEL,
    RERANK_TOP_N,
)
from asistente_rgpd_ia.evaluacion import resumir  # noqa: E402
from asistente_rgpd_ia.retrieval import MODOS  # noqa: E402

load_dotenv(RAIZ / ".env")

DATASET = RAIZ / "eval" / "qa_dataset.jsonl"
RESULTADOS = RAIZ / "eval" / "results"
METRICAS_RAGAS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
CONCURRENCIA_RAGAS = 5


def cargar_dataset(ruta=DATASET):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


# --- 1. Ejecución de la cadena ---------------------------------------------------------------------

def a_registro(pregunta, resultado, latencia):
    """Convierte un ResultadoConsulta en un dict serializable (con lo necesario para las métricas)."""
    return {
        "id": pregunta["id"],
        "categoria": pregunta["categoria"],
        "pregunta": pregunta["pregunta"],
        "tiene_respuesta": pregunta["tiene_respuesta"],
        "respuesta_referencia": pregunta["respuesta_referencia"],
        "referencias_esperadas": pregunta["referencias_esperadas"],
        "respuesta": resultado.respuesta,
        "abstencion": resultado.abstencion,
        "motivo_abstencion": resultado.motivo_abstencion,
        "confianza": resultado.confianza,
        "error": resultado.error,
        "citas_validas": [{"fragmento": c.cita.fragmento, "referencia": c.referencia, "tipo": c.tipo,
                           "texto_literal": c.cita.texto_literal} for c in resultado.citas_validas],
        "citas_descartadas": [{"fragmento": c.cita.fragmento, "motivo": c.motivo,
                               "texto_literal": c.cita.texto_literal} for c in resultado.citas_descartadas],
        "docs": [{"id": d.id, "texto": d.page_content, "metadata": d.metadata} for d in resultado.docs],
        "latencia": round(latencia, 2),
    }


def ejecutar(modo, preguntas, vectorstore, documentos):
    from asistente_rgpd_ia.retrieval import crear_retriever

    cadena = crear_cadena(retriever=crear_retriever(modo=modo, vectorstore=vectorstore, documentos=documentos))
    registros = []
    for i, pregunta in enumerate(preguntas, 1):
        inicio = time.time()
        resultado = consultar(cadena, pregunta["pregunta"])
        registro = a_registro(pregunta, resultado, time.time() - inicio)
        registros.append(registro)
        estado = "ERROR" if registro["error"] else ("abstención" if registro["abstencion"] else "respuesta")
        print(f"  [{modo}] {i}/{len(preguntas)} {pregunta['id']} -> {estado} ({registro['latencia']:.1f}s)")
    return registros


# --- 2. Ragas --------------------------------------------------------------------------------------

def crear_metricas():
    from openai import AsyncOpenAI
    from ragas.embeddings import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, ContextPrecisionWithReference, ContextRecall, Faithfulness

    cliente = AsyncOpenAI()
    # max_tokens: con el valor por defecto de Ragas (1024) la faithfulness de respuestas largas se corta.
    juez = llm_factory(EVAL_JUEZ_MODEL, client=cliente, max_tokens=4096)
    embeddings = embedding_factory("openai", model=EMBEDDING_MODEL, client=cliente)
    return {
        "faithfulness": Faithfulness(llm=juez),
        "answer_relevancy": AnswerRelevancy(llm=juez, embeddings=embeddings),
        "context_precision": ContextPrecisionWithReference(llm=juez),
        "context_recall": ContextRecall(llm=juez),
    }


async def puntuar(registros, previas=None):
    """{id: {metrica: valor}} para las preguntas con respuesta en el corpus.

    previas: puntuaciones ya calculadas; solo se recalculan las que faltan o fallaron (None).
    """
    previas = previas or {}
    metricas = crear_metricas()
    semaforo = asyncio.Semaphore(CONCURRENCIA_RAGAS)

    async def una(nombre, registro):
        contextos = [d["texto"] for d in registro["docs"]]
        argumentos = {
            "faithfulness": dict(user_input=registro["pregunta"], response=registro["respuesta"],
                                 retrieved_contexts=contextos),
            "answer_relevancy": dict(user_input=registro["pregunta"], response=registro["respuesta"]),
            "context_precision": dict(user_input=registro["pregunta"], reference=registro["respuesta_referencia"],
                                      retrieved_contexts=contextos),
            "context_recall": dict(user_input=registro["pregunta"], retrieved_contexts=contextos,
                                   reference=registro["respuesta_referencia"]),
        }[nombre]
        async with semaforo:
            try:
                return registro["id"], nombre, float((await metricas[nombre].ascore(**argumentos)).value)
            except Exception as e:  # una métrica fallida no invalida el resto
                print(f"  Ragas: {nombre} falló en {registro['id']}: {e}")
                return registro["id"], nombre, None

    tareas = []
    for registro in registros:
        if not registro["tiene_respuesta"] or registro["error"] or not registro["docs"]:
            continue
        nombres = ["context_precision", "context_recall"]
        if not registro["abstencion"]:  # fidelidad y relevancia de una abstención no tienen sentido
            nombres += ["faithfulness", "answer_relevancy"]
        tareas += [una(n, registro) for n in nombres if previas.get(registro["id"], {}).get(n) is None]

    puntuaciones = {id_: dict(valores) for id_, valores in previas.items()}
    for id_, nombre, valor in await asyncio.gather(*tareas):
        puntuaciones.setdefault(id_, {})[nombre] = valor
    return puntuaciones


# --- 3. Resumen ------------------------------------------------------------------------------------

def fmt(valor, porcentaje=False):
    if valor is None:
        return "—"
    return f"{valor:.0%}" if porcentaje else f"{valor:.2f}"


COLUMNAS = [  # (clave, título, porcentaje)
    ("hit@5_articulo", "Hit@5 (artículo)", True),
    ("context_precision", "Context precision", False),
    ("context_recall", "Context recall", False),
    ("faithfulness", "Faithfulness", False),
    ("answer_relevancy", "Answer relevancy", False),
    ("abstencion_correcta", "Abstención correcta", True),
    ("abstencion_indebida", "Abstención indebida", True),
    ("citas_validas", "Citas válidas", True),
    ("acierto_articulo", "Artículo citado correcto", True),
    ("latencia_s", "Latencia (s)", False),
]


def tabla(filas, etiqueta):
    cabecera = f"| {etiqueta} | " + " | ".join(t for _, t, _ in COLUMNAS) + " |"
    separador = "|---" * (len(COLUMNAS) + 1) + "|"
    lineas = [cabecera, separador]
    for nombre, resumen in filas:
        lineas.append(f"| {nombre} | " + " | ".join(fmt(resumen[c], p) for c, _, p in COLUMNAS) + " |")
    return "\n".join(lineas)


def escribir_resumen(por_modo):
    """por_modo: {modo: (registros, ragas)} -> resumen.json y resumen.md."""
    resumen = {modo: resumir(registros, ragas) for modo, (registros, ragas) in por_modo.items()}
    referencia = "hibrido_rerank" if "hibrido_rerank" in por_modo else next(iter(por_modo))
    registros, ragas = por_modo[referencia]
    categorias = sorted({r["categoria"] for r in registros})
    por_categoria = {c: resumir([r for r in registros if r["categoria"] == c], ragas) for c in categorias}

    datos = {"fecha": date.today().isoformat(), "modelo_respuesta": GENERATION_MODEL, "juez": EVAL_JUEZ_MODEL,
             "fragmentos": RERANK_TOP_N, "preguntas": len(registros), "por_modo": resumen,
             f"por_categoria_{referencia}": por_categoria}
    (RESULTADOS / "resumen.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [f"# Evaluación de preguntas y respuestas ({datos['fecha']})", "",
          f"{len(registros)} preguntas ({sum(r['tiene_respuesta'] for r in registros)} con respuesta en el "
          f"corpus y {sum(not r['tiene_respuesta'] for r in registros)} sin ella). Respuestas: "
          f"{GENERATION_MODEL}; juez de Ragas: {EVAL_JUEZ_MODEL}; {RERANK_TOP_N} fragmentos por pregunta.", "",
          "## Por configuración", "", tabla(resumen.items(), "Configuración"), "",
          f"## Por categoría ({referencia})", "", tabla(por_categoria.items(), "Categoría"), ""]
    (RESULTADOS / "resumen.md").write_text("\n".join(md), encoding="utf-8")
    print("\n" + "\n".join(md))


# --- Principal -------------------------------------------------------------------------------------

def guardar_jsonl(ruta, registros):
    with open(ruta, "w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def cargar_jsonl(ruta):
    with open(ruta, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]


def main():
    parser = argparse.ArgumentParser(description="Evalúa el modo preguntas y respuestas.")
    parser.add_argument("--modos", nargs="+", default=list(MODOS), choices=MODOS)
    parser.add_argument("--limite", type=int, help="Evalúa solo las N primeras preguntas de cada tipo")
    parser.add_argument("--sin-ragas", action="store_true", help="No calcula las métricas de Ragas")
    parser.add_argument("--solo-metricas", action="store_true", help="Recalcula el resumen con lo ya guardado")
    parser.add_argument("--completar-ragas", action="store_true",
                        help="Calcula solo las métricas de Ragas que faltan o fallaron, con lo ya guardado")
    args = parser.parse_args()

    RESULTADOS.mkdir(parents=True, exist_ok=True)
    preguntas = cargar_dataset()
    if args.limite:  # N con respuesta + N sin respuesta, para que la prueba rápida mida ambas cosas
        preguntas = ([p for p in preguntas if p["tiene_respuesta"]][:args.limite]
                     + [p for p in preguntas if not p["tiene_respuesta"]][:args.limite])

    por_modo = {}
    if args.solo_metricas or args.completar_ragas:
        for modo in args.modos:
            ruta_ragas = RESULTADOS / f"{modo}_ragas.json"
            ragas = json.loads(ruta_ragas.read_text(encoding="utf-8")) if ruta_ragas.exists() else {}
            registros = cargar_jsonl(RESULTADOS / f"{modo}.jsonl")
            if args.completar_ragas:
                print(f"Completando Ragas de {modo}...")
                ragas = asyncio.run(puntuar(registros, previas=ragas))
                ruta_ragas.write_text(json.dumps(ragas, indent=2) + "\n", encoding="utf-8")
            por_modo[modo] = (registros, ragas)
        escribir_resumen(por_modo)
        return

    from asistente_rgpd_ia.ingest import cargar_chunks
    from asistente_rgpd_ia.retrieval import cargar_vectorstore

    vectorstore, (documentos, _) = cargar_vectorstore(), cargar_chunks()
    for modo in args.modos:
        print(f"\n=== {modo} ({len(preguntas)} preguntas)")
        registros = ejecutar(modo, preguntas, vectorstore, documentos)
        guardar_jsonl(RESULTADOS / f"{modo}.jsonl", registros)
        ragas = {}
        if not args.sin_ragas:
            print(f"  Calculando Ragas con {EVAL_JUEZ_MODEL}...")
            ragas = asyncio.run(puntuar(registros))
            (RESULTADOS / f"{modo}_ragas.json").write_text(json.dumps(ragas, indent=2) + "\n", encoding="utf-8")
        por_modo[modo] = (registros, ragas)
    escribir_resumen(por_modo)


if __name__ == "__main__":
    main()
