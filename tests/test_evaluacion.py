"""Tests de las métricas propias de evaluación y del conjunto de preguntas (sin APIs)."""
import json

import pytest

from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.evaluacion import acierto_cita, coincide, hit_recuperacion, resumir
from asistente_rgpd_ia.ingest import cargar_articulos, trocear

DATASET = RAIZ / "eval" / "qa_dataset.jsonl"


def meta(norma="RGPD", articulo="33", apartado="1"):
    return {"norma": norma, "articulo": articulo, "apartado": apartado}


REF_33_1 = {"norma": "RGPD", "articulo": "33", "apartado": "1"}


# --- coincidencia de referencias -------------------------------------------------------------------

def test_coincide_por_articulo_y_por_apartado():
    assert coincide(REF_33_1, meta(apartado="2"))  # nivel artículo: basta norma + artículo
    assert not coincide(REF_33_1, meta(apartado="2"), "apartado")
    assert coincide(REF_33_1, meta(apartado="1-2"), "apartado")
    assert coincide({"norma": "RGPD", "articulo": "33", "apartado": ""}, meta(apartado="4"), "apartado")
    assert not coincide(REF_33_1, meta(norma="LOPDGDD"))
    assert not coincide(REF_33_1, meta(articulo="34"))


def registro(tiene_respuesta=True, abstencion=False, docs=None, citas=None, descartadas=0, categoria="c", id_="q"):
    docs = docs if docs is not None else [meta(articulo="34"), meta()]
    return {"id": id_, "categoria": categoria, "tiene_respuesta": tiene_respuesta, "abstencion": abstencion,
            "error": "", "referencias_esperadas": [REF_33_1] if tiene_respuesta else [],
            "docs": [{"metadata": m} for m in docs], "citas_validas": [{"fragmento": f} for f in (citas or [])],
            "citas_descartadas": [{}] * descartadas, "latencia": 2.0}


def test_hit_y_acierto_de_cita():
    r = registro(citas=[2])
    assert hit_recuperacion(r)
    assert acierto_cita(r)
    assert not acierto_cita(registro(citas=[1]))  # cita el art. 34, no el 33
    assert not hit_recuperacion(registro(docs=[meta(articulo="34")]))


def test_resumir():
    registros = [
        registro(citas=[2], id_="a"),                                  # respondida y bien citada
        registro(citas=[1], descartadas=1, id_="b"),                   # respondida, cita otro artículo
        registro(abstencion=True, id_="c"),                            # abstención indebida
        registro(tiene_respuesta=False, abstencion=True, id_="d"),     # abstención correcta
        registro(tiene_respuesta=False, abstencion=False, citas=[1], id_="e"),  # debía abstenerse
    ]
    ragas = {"a": {"faithfulness": 1.0}, "b": {"faithfulness": 0.5}}
    r = resumir(registros, ragas)
    assert r["abstencion_correcta"] == 0.5
    assert r["abstencion_indebida"] == pytest.approx(1 / 3)
    assert r["acierto_articulo"] == 0.5
    assert r["citas_validas"] == 3 / 4
    assert r["hit@5_articulo"] == 1.0
    assert r["faithfulness"] == 0.75
    assert r["context_recall"] is None


def test_resumir_cuenta_errores_aparte():
    con_error = registro() | {"error": "API caída"}
    assert resumir([con_error, registro(citas=[2])])["errores"] == 1


# --- conjunto de preguntas -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def preguntas():
    with open(DATASET, encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def test_tamano_y_composicion(preguntas):
    assert len(preguntas) >= 30
    assert sum(not p["tiene_respuesta"] for p in preguntas) >= 8
    assert len({p["id"] for p in preguntas}) == len(preguntas)
    for p in preguntas:
        assert p["pregunta"] and p["respuesta_referencia"]
        assert bool(p["referencias_esperadas"]) == p["tiene_respuesta"]


def test_referencias_esperadas_existen_en_el_corpus(preguntas):
    metadatos = [d.metadata for d in trocear(cargar_articulos())[0]]
    for p in preguntas:
        for ref in p["referencias_esperadas"]:
            assert any(coincide(ref, m, "apartado") and m["tipo"] in ("articulado", "anexo") for m in metadatos), \
                f"{p['id']}: no existe {ref}"
