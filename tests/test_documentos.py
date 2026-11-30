"""Lectura de documentos subidos (.md, .txt y .pdf) sin APIs.

Los PDF de tests/fixtures se generaron imprimiendo con Chrome un contrato y un acta sintéticos de
eval/ (empresas ficticias). Se comprueba que se segmentan igual que su .md.
"""
import io
import re
import subprocess
import sys

import pytest
from pypdf import PdfWriter

from asistente_rgpd_ia.audit.perfiles import acuerdos_numerados, clausulas_numeradas
from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.documentos import (
    DocumentoNoLegible,
    leer_documento,
    texto_de_documento,
    texto_de_pdf,
    unir_lineas,
)

FIXTURES = RAIZ / "tests" / "fixtures"


def normalizado(texto):
    return re.sub(r"\s+", " ", texto.replace("**", "")).strip()


def pdf_en_blanco():
    escritor, salida = PdfWriter(), io.BytesIO()
    escritor.add_blank_page(width=595, height=842)
    escritor.write(salida)
    return salida.getvalue()


@pytest.mark.parametrize(("nombre", "segmentar"), [
    ("contratos_control/contrato_09_reservas_hotel", clausulas_numeradas),
    ("actas/acta_01_proveedores", acuerdos_numerados),
])
def test_un_pdf_se_segmenta_igual_que_su_markdown(nombre, segmentar):
    base = nombre.split("/")[1]
    desde_pdf = segmentar(texto_de_pdf((FIXTURES / f"{base}.pdf").read_bytes()))
    desde_md = segmentar((RAIZ / "eval" / f"{nombre}.md").read_text(encoding="utf-8"))
    assert len(desde_pdf) == len(desde_md) >= 7
    assert [normalizado(p.texto) for p in desde_pdf] == [normalizado(p.texto) for p in desde_md]


def test_une_las_lineas_de_un_parrafo_y_respeta_titulos_y_listas():
    texto = "\n".join([
        "PRIMERA.- Objeto.",
        "El encargado tratará los datos de los huéspedes con la única finalidad de tramitar sus",
        "reservas, y no los usará para otros fines.",
        "1. Objeto",
        "El encargado guardará la confi-",
        "dencialidad.",
        "Acuerdos:",
        "1. Firmar el contrato de encargo con el proveedor de nóminas antes de que empiece a",
        "tratar datos.",
        "2. Revisar el registro.",
        "- Una viñeta",
    ])
    assert unir_lineas(texto).splitlines() == [
        "PRIMERA.- Objeto.",
        "El encargado tratará los datos de los huéspedes con la única finalidad de tramitar sus reservas, "
        "y no los usará para otros fines.",
        "1. Objeto",                                             # título corto: no se une con el párrafo
        "El encargado guardará la confidencialidad.",           # palabra partida con guion
        "Acuerdos:",
        "1. Firmar el contrato de encargo con el proveedor de nóminas antes de que empiece a tratar datos.",
        "2. Revisar el registro.",
        "- Una viñeta",
    ]


def test_pdf_sin_texto_o_danado():
    with pytest.raises(DocumentoNoLegible, match="no contiene texto seleccionable"):
        texto_de_pdf(pdf_en_blanco())
    with pytest.raises(DocumentoNoLegible, match="No se ha podido leer"):
        texto_de_pdf(b"esto no es un PDF")


def test_texto_de_documento_segun_la_extension():
    assert texto_de_documento("acta.md", b"# Acta\nAcuerdos:") == "# Acta\nAcuerdos:"
    assert texto_de_documento("ACTA.TXT", "año".encode()) == "año"
    contrato = texto_de_documento("Contrato.PDF", (FIXTURES / "contrato_09_reservas_hotel.pdf").read_bytes())
    assert "PRIMERA.- Objeto." in contrato.splitlines()


def test_leer_documento_de_disco(tmp_path):
    acta = tmp_path / "acta.md"
    acta.write_text("Acuerdos:\n1. Uno.\n2. Dos.", encoding="utf-8")
    assert leer_documento(acta) == "Acuerdos:\n1. Uno.\n2. Dos."
    pdf = leer_documento(FIXTURES / "acta_01_proveedores.pdf")
    assert len(acuerdos_numerados(pdf)) == 7


def test_la_linea_de_comandos_rechaza_un_pdf_sin_texto(tmp_path):
    """El error sale antes de crear el grafo: no hace falta ninguna clave ni llamada a la API."""
    escaneado = tmp_path / "escaneado.pdf"
    escaneado.write_bytes(pdf_en_blanco())
    proceso = subprocess.run([sys.executable, "-m", "asistente_rgpd_ia.audit.graph", str(escaneado)],
                             cwd=RAIZ, capture_output=True, text=True, timeout=120)
    assert proceso.returncode == 2
    assert "no contiene texto seleccionable" in proceso.stderr
