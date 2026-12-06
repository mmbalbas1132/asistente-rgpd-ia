"""Tests del troceado en chunks y de su persistencia en JSONL (sin APIs)."""
import re

import pytest

from asistente_rgpd_ia.config import MAX_CARACTERES_CHUNK
from asistente_rgpd_ia.ingest import (
    cargar_articulos,
    cargar_chunks,
    guardar_chunks,
    partir_apartado,
    texto_normativo,
    trocear,
)
from asistente_rgpd_ia.parseo import Apartado, Segmento


@pytest.fixture(scope="module")
def chunks():
    documentos, ids = trocear(cargar_articulos())
    return dict(zip(ids, documentos, strict=True))


def test_ids_unicos_y_estables(chunks):
    documentos, ids = trocear(cargar_articulos())
    assert ids == list(chunks)
    assert len(set(ids)) == len(ids)


def test_tamano_maximo(chunks):
    assert all(len(texto_normativo(d)) <= MAX_CARACTERES_CHUNK for d in chunks.values())


def test_un_chunk_no_mezcla_articulos(chunks):
    for doc in chunks.values():
        if doc.metadata["norma"] == "RGPD" and doc.metadata["tipo"] == "articulado":
            # Ninguna línea del cuerpo puede ser la cabecera de otro artículo.
            assert not re.search(r"^Artículo \d+", texto_normativo(doc), re.M)


def test_rgpd_art_33_un_chunk_por_apartado(chunks):
    ids = [i for i in chunks if i.startswith("RGPD|articulado|33|")]
    assert ids == [f"RGPD|articulado|33|{n}|" for n in "12345"]
    doc = chunks["RGPD|articulado|33|1|"]
    assert doc.page_content.startswith("RGPD · Artículo 33. Notificación")
    assert "72 horas" in texto_normativo(doc)
    assert doc.metadata | {"titulo_articulo": "", "capitulo": "", "seccion": "", "url": ""} == {
        "norma": "RGPD", "tipo": "articulado", "articulo": "33", "apartado": "1", "letras": "",
        "titulo_articulo": "", "capitulo": "", "seccion": "", "url": ""}


def test_apartado_largo_partido_por_letras_repite_la_entrada(chunks):
    trozos = [d for i, d in chunks.items() if i.startswith("RGPD|articulado|28|3|")]
    assert len(trozos) >= 2
    assert [d.metadata["letras"] for d in trozos][0].startswith("a-")
    assert [d.metadata["letras"] for d in trozos][-1].endswith("h")
    for d in trozos:
        assert "que el encargado:" in texto_normativo(d)


def test_considerandos_y_anexos_con_su_tipo(chunks):
    assert chunks["RGPD|considerando|Considerando 85||"].metadata["tipo"] == "considerando"
    anexo = chunks["RIA|anexo|Anexo III|3|"]
    assert anexo.metadata["tipo"] == "anexo"
    assert "Punto 3" in anexo.page_content.split("\n")[0]


def test_partir_apartado_agrupa_letras_sin_superar_el_maximo():
    letras = [Segmento(f"{letra}) " + "x" * 90, f"{letra})") for letra in "abcdef"]
    apartado = Apartado("2", [Segmento("2. Entrada:")] + letras)
    piezas = partir_apartado(apartado, maximo=250)
    assert [p.letras for p in piezas] == ["a-b", "c-d", "e-f"]
    assert all(p.texto.startswith("2. Entrada:") and len(p.texto) <= 250 for p in piezas)


def test_jsonl_ida_y_vuelta(tmp_path, chunks):
    ruta = tmp_path / "chunks.jsonl"
    ids, documentos = list(chunks)[:20], list(chunks.values())[:20]
    guardar_chunks(documentos, ids, ruta)
    leidos, ids_leidos = cargar_chunks(ruta)
    assert ids_leidos == ids
    assert [d.page_content for d in leidos] == [d.page_content for d in documentos]
    assert [d.metadata for d in leidos] == [d.metadata for d in documentos]
