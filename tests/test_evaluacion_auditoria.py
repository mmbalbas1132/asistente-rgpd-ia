"""Tests de las métricas de evaluación de la auditoría y de los ficheros esperados (sin APIs)."""
import json

import pytest

from asistente_rgpd_ia.audit.graph import acuerdos_numerados, cargar_checklist
from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.evaluacion import (
    ESTADOS,
    alinear,
    coincide,
    comparar_obligaciones,
    estabilidad,
    matriz_confusion,
    metricas_por_estado,
    resumir_auditoria,
)
from asistente_rgpd_ia.ingest import cargar_articulos, trocear

ACTAS = RAIZ / "eval" / "actas"


def fila(texto, estado, revision=False, citas=()):
    return {"texto": texto, "estado": None if revision else estado, "revision_humana": revision, "citas": list(citas)}


CITA_32 = {"norma": "RGPD", "articulo": "32", "apartado": "1", "tipo": "articulado"}
ESPERADO = {
    "acuerdos": [
        {"id": 1, "texto": "Cifrar los datos.", "estado": "conforme",
         "articulos_clave": [{"norma": "RGPD", "articulo": "32", "apartado": "1"}]},
        {"id": 2, "texto": "Evitar errores.", "estado": "no_accionable", "articulos_clave": []},
        {"id": 3, "texto": "Notificar brechas.", "estado": "incompleto",
         "articulos_clave": [{"norma": "RGPD", "articulo": "33", "apartado": "1"}]},
    ],
    "obligaciones": {"cubiertas": {"seguridad": 1}, "no_cubiertas": ["eipd", "registro_actividades"],
                     "no_aplica": ["transparencia_ia"], "dudosas": ["dpd"]},
}
INFORME = {
    "acuerdos": [fila("Cifrar los datos.", "conforme", citas=[CITA_32]), fila("Evitar errores.", "no_accionable"),
                 fila("Notificar brechas.", "incompleto", revision=True)],
    "obligaciones": [{"id": "seguridad", "estado": "cubierta"}, {"id": "eipd", "estado": "no_cubierta"},
                     {"id": "registro_actividades", "estado": "cubierta"},
                     {"id": "transparencia_ia", "estado": "no_aplica"},
                     {"id": "dpd", "estado": "no_cubierta"}],
}


def test_alinear_por_orden_y_por_similitud():
    pares, libres = alinear(ESPERADO["acuerdos"], INFORME["acuerdos"])
    assert [o["texto"] for _, o in pares] == ["Cifrar los datos.", "Evitar errores.", "Notificar brechas."]
    # Con distinto número: por similitud de texto; el que no encaja queda sin pareja.
    obtenidos = [fila("Notificar las brechas.", "incompleto"), fila("Cifrar todos los datos.", "conforme")]
    pares, libres = alinear(ESPERADO["acuerdos"], obtenidos)
    assert [o and o["texto"] for _, o in pares] == ["Cifrar todos los datos.", None, "Notificar las brechas."]
    assert libres == []


def test_matriz_y_metricas_por_estado():
    pares, _ = alinear(ESPERADO["acuerdos"], INFORME["acuerdos"])
    matriz = matriz_confusion(pares)
    assert matriz["conforme"]["conforme"] == 1
    assert matriz["incompleto"]["revision_humana"] == 1
    por_estado = metricas_por_estado(matriz)
    assert por_estado["conforme"] == {"precision": 1.0, "recall": 1.0, "f1": 1.0, "n": 1}
    assert por_estado["incompleto"]["recall"] == 0.0 and por_estado["incompleto"]["precision"] is None
    assert por_estado["fuera_de_alcance"]["n"] == 0


def test_comparar_obligaciones_ignora_las_dudosas():
    pares = comparar_obligaciones(ESPERADO["obligaciones"], INFORME["obligaciones"])
    assert sorted(pares) == sorted([("cubierta", "cubierta"), ("no_cubierta", "no_cubierta"),
                                    ("no_cubierta", "cubierta"), ("no_aplica", "no_aplica")])


def test_resumir_auditoria():
    r = resumir_auditoria([(ESPERADO, INFORME)])
    assert r["exactitud"] == pytest.approx(2 / 3)
    assert r["revision_humana"] == pytest.approx(1 / 3)
    assert r["veredictos_con_cita_valida"] == 1.0
    assert r["acierto_articulo"] == 0.5            # el 32 se cita; el acuerdo 3 no tiene citas
    assert r["omisiones_precision"] == 1.0         # lo que marcó no cubierto lo era (dpd es dudosa)
    assert r["omisiones_recall"] == 0.5            # se le escapó el registro de actividades
    assert r["no_aplica_exactitud"] == 1.0


def test_estabilidad():
    otro = json.loads(json.dumps(INFORME))
    otro["acuerdos"][1]["estado"] = "fuera_de_alcance"
    assert estabilidad(INFORME, otro) == {"acuerdos": pytest.approx(2 / 3), "obligaciones": 1.0}


# --- Coherencia de las actas y sus esperados -------------------------------------------------------

NOMBRES = sorted(p.name.removesuffix(".esperado.json") for p in ACTAS.glob("*.esperado.json"))


@pytest.fixture(scope="module")
def metadatos():
    return [d.metadata for d in trocear(cargar_articulos())[0]]


@pytest.mark.parametrize("nombre", NOMBRES)
def test_esperado_coherente(nombre, metadatos):
    esperado = json.loads((ACTAS / f"{nombre}.esperado.json").read_text(encoding="utf-8"))
    acta = (ACTAS / f"{nombre}.md").read_text(encoding="utf-8")
    ids_checklist = {o["id"] for o in cargar_checklist()}

    acuerdos = esperado["acuerdos"]
    assert [a["id"] for a in acuerdos] == list(range(1, len(acuerdos) + 1))
    assert all(a["estado"] in ESTADOS for a in acuerdos)
    numerados = acuerdos_numerados(acta)
    if numerados is not None:  # en las actas con lista, los textos coinciden uno a uno
        assert [a.texto for a in numerados] == [a["texto"] for a in acuerdos]
    for a in acuerdos:
        assert bool(a["articulos_clave"]) == (a["estado"] in ("conforme", "incompleto")), a["id"]
        for ref in a["articulos_clave"]:
            assert any(coincide(ref, m, "apartado") for m in metadatos), f"{nombre} #{a['id']}: no existe {ref}"

    o = esperado["obligaciones"]
    grupos = [set(o["cubiertas"]), set(o["no_cubiertas"]), set(o["no_aplica"]), set(o["dudosas"])]
    assert set().union(*grupos) == ids_checklist                       # las 21, cada una en un grupo
    assert sum(len(g) for g in grupos) == len(ids_checklist)
    assert all(i in {a["id"] for a in acuerdos} for i in o["cubiertas"].values())


def test_reparto_de_estados():
    estados = [a["estado"] for n in NOMBRES
               for a in json.loads((ACTAS / f"{n}.esperado.json").read_text(encoding="utf-8"))["acuerdos"]]
    assert len(NOMBRES) == 6 and len(estados) >= 35
    assert all(estados.count(e) >= 5 for e in ESTADOS)
