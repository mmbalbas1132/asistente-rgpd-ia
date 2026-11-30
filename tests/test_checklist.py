"""Cada referencia de las listas curadas (audit/checklist.yaml y checklist_contrato.yaml) debe existir en el corpus.

Evita que la lista curada apunte a artículos, apartados o letras que no existen (o que dejen de
existir al actualizar el corpus).
"""
import re

import pytest
import yaml

from asistente_rgpd_ia.config import CHECKLIST_CONTRATO_PATH, CHECKLIST_PATH
from asistente_rgpd_ia.ingest import cargar_articulos

PATRON = re.compile(r"^(arts?\.|anexo) ([\w.]+?)(?:-(\d+))? (RGPD|LOPDGDD|RIA)$")


@pytest.fixture(scope="module")
def articulos():
    return {(a.norma, a.articulo): a for a in cargar_articulos() if a.tipo in ("articulado", "anexo")}


def referencias():
    return [(f"{ruta.stem}:{o['id']}", ref)
            for ruta in (CHECKLIST_PATH, CHECKLIST_CONTRATO_PATH)
            for o in yaml.safe_load(ruta.read_text(encoding="utf-8"))["obligaciones"] for ref in o["referencias"]]


@pytest.mark.parametrize("obligacion,ref", referencias())
def test_referencia_existe(articulos, obligacion, ref):
    m = PATRON.match(ref)
    assert m, f"{obligacion}: formato de referencia no reconocido: {ref}"
    tipo, numero, hasta, norma = m.groups()
    if tipo == "anexo":
        assert (norma, f"Anexo {numero}") in articulos
        return
    articulo, *resto = numero.split(".")
    for n in range(int(articulo), int(hasta or articulo) + 1):
        assert (norma, str(n)) in articulos, f"{obligacion}: no existe el art. {n} {norma}"
    if resto:
        apartado = next((a for a in articulos[(norma, articulo)].apartados if a.numero == resto[0]), None)
        assert apartado, f"{obligacion}: no existe el apartado {ref}"
        if len(resto) > 1:
            assert any(s.etiqueta == f"{resto[1]})" for s in apartado.segmentos), \
                f"{obligacion}: no existe la letra {ref}"
