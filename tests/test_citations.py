"""Tests de la validación de citas y de la abstención (reglas de diseño 1 y 2), sin APIs."""
import pytest
from langchain_core.documents import Document

from asistente_rgpd_ia.citations import (
    TEXTO_ABSTENCION,
    apartado_coincide,
    articulo_coincide,
    normalizar,
    validar_cita,
    validar_respuesta,
)
from asistente_rgpd_ia.ingest import cargar_articulos, texto_normativo, trocear
from asistente_rgpd_ia.schemas import Cita, Respuesta


def chunk(texto, norma="RGPD", articulo="33", apartado="1", tipo="articulado"):
    encabezado = f"{norma} · Artículo {articulo} · Apartado {apartado}"
    return Document(page_content=f"{encabezado}\n{texto}", metadata={
        "norma": norma, "tipo": tipo, "articulo": articulo, "apartado": apartado, "letras": "", "url": "u"})


TEXTO_33_1 = ("1. En caso de violación de la seguridad de los datos personales, el responsable del "
              "tratamiento la notificará a la autoridad de control competente sin dilación indebida y, de "
              "ser posible, a más tardar 72 horas después de que haya tenido constancia de ella.")
DOCS = [
    chunk(TEXTO_33_1),
    chunk("2. El encargado del tratamiento notificará sin dilación indebida al responsable del "
          "tratamiento las violaciones de la seguridad.", apartado="2"),
    chunk("(85) Si no se toman a tiempo medidas adecuadas, las violaciones de la seguridad pueden "
          "entrañar daños.", articulo="Considerando 85", apartado="", tipo="considerando"),
]


def cita(texto, fragmento=1, norma="RGPD", articulo="33", apartado="1"):
    return Cita(fragmento=fragmento, norma=norma, articulo=articulo, apartado=apartado, texto_literal=texto)


# --- Normalización ---------------------------------------------------------------------------------

def test_normalizar_espacios_mayusculas_y_comillas():
    assert normalizar("  «A más   TARDAR\n72 horas»  ") == "a más tardar 72 horas"
    assert normalizar("“sin dilación indebida”.") == "sin dilación indebida"


# --- Citas válidas ---------------------------------------------------------------------------------

def test_cita_literal_valida_con_posiciones():
    validada, motivo = validar_cita(cita("a más tardar 72 horas después de que haya tenido constancia"), DOCS)
    assert motivo is None
    cuerpo = texto_normativo(DOCS[0])
    assert cuerpo[validada.inicio:validada.fin] == "a más tardar 72 horas después de que haya tenido constancia"
    assert validada.referencia == "art. 33.1 RGPD"


def test_cita_valida_aunque_cambien_espacios_mayusculas_y_comillas():
    validada, motivo = validar_cita(cita("«A MÁS TARDAR  72 horas después\nde que haya tenido constancia»"), DOCS)
    assert motivo is None


@pytest.mark.parametrize("apartado", ["1", "1.e", "1 a)", ""])
def test_formas_de_indicar_el_apartado(apartado):
    assert apartado_coincide(apartado, {"apartado": "1"})


def test_rango_de_apartados_y_chunk_sin_apartados():
    assert apartado_coincide("2", {"apartado": "1-3"})
    assert not apartado_coincide("4", {"apartado": "1-3"})
    assert apartado_coincide("7", {"apartado": ""})
    assert apartado_coincide("1 bis", {"apartado": "1 bis"})


def test_formas_de_indicar_el_articulo():
    assert articulo_coincide("Artículo 33", {"articulo": "33"})
    assert articulo_coincide("85", {"articulo": "Considerando 85"})
    assert articulo_coincide("III", {"articulo": "Anexo III"})
    assert not articulo_coincide("3", {"articulo": "33"})


# --- Citas descartadas -----------------------------------------------------------------------------

@pytest.mark.parametrize("c,motivo", [
    (cita("a más tardar 72 horas después", fragmento=9), "no existe"),
    (cita("a más tardar 48 horas después de que haya tenido constancia"), "no aparece"),
    (cita("a más tardar 72 horas después de que haya tenido constancia", articulo="34"), "artículo"),
    (cita("a más tardar 72 horas después de que haya tenido constancia", apartado="3"), "apartado"),
    (cita("a más tardar 72 horas después de que haya tenido constancia", norma="LOPDGDD"), "norma"),
    (cita("72 horas"), "corto"),
    (cita("el responsable ... la notificará a la autoridad de control"), "suspensivos"),
    (cita("RGPD · Artículo 33 · Apartado 1"), "no aparece"),  # el encabezado no cuenta
])
def test_citas_descartadas(c, motivo):
    validada, error = validar_cita(c, DOCS)
    assert validada is None
    assert motivo in error


def test_texto_real_atribuido_a_otro_fragmento():
    # El texto existe, pero en el fragmento 1, no en el 2.
    validada, error = validar_cita(cita("a más tardar 72 horas después de que haya tenido constancia",
                                        fragmento=2, apartado="2"), DOCS)
    assert validada is None and "no aparece" in error


# --- Abstención y confianza ------------------------------------------------------------------------

def respuesta(citas, encontrado=True, confianza="alta"):
    return Respuesta(respuesta="En 72 horas.", encontrado=encontrado, confianza=confianza, citas=citas)


CITA_BUENA = cita("a más tardar 72 horas después de que haya tenido constancia")
CITA_MALA = cita("a más tardar 48 horas después de que haya tenido constancia")
CITA_CONSIDERANDO = cita("Si no se toman a tiempo medidas adecuadas", fragmento=3,
                         articulo="Considerando 85", apartado="")


def test_respuesta_con_citas_validas():
    resultado = validar_respuesta(respuesta([CITA_BUENA]), DOCS)
    assert not resultado.abstencion
    assert resultado.respuesta == "En 72 horas."
    assert resultado.confianza == "alta"
    assert len(resultado.citas_validas) == 1 and not resultado.citas_descartadas


def test_abstencion_si_el_modelo_no_encuentra():
    resultado = validar_respuesta(respuesta([CITA_BUENA], encontrado=False), DOCS)
    assert resultado.abstencion and resultado.respuesta == TEXTO_ABSTENCION
    assert resultado.confianza is None


def test_abstencion_si_ninguna_cita_es_valida():
    resultado = validar_respuesta(respuesta([CITA_MALA]), DOCS)
    assert resultado.abstencion and resultado.respuesta == TEXTO_ABSTENCION
    assert "ninguna cita" in resultado.motivo_abstencion
    assert len(resultado.citas_descartadas) == 1


def test_abstencion_si_solo_hay_considerandos():
    resultado = validar_respuesta(respuesta([CITA_CONSIDERANDO]), DOCS)
    assert resultado.abstencion
    assert "considerandos" in resultado.motivo_abstencion


def test_considerando_como_complemento_no_abstiene():
    resultado = validar_respuesta(respuesta([CITA_BUENA, CITA_CONSIDERANDO]), DOCS)
    assert not resultado.abstencion
    assert [c.tipo for c in resultado.citas_validas] == ["articulado", "considerando"]


@pytest.mark.parametrize("inicial,final", [("alta", "media"), ("media", "baja"), ("baja", "baja")])
def test_confianza_baja_si_se_descarta_alguna_cita(inicial, final):
    resultado = validar_respuesta(respuesta([CITA_BUENA, CITA_MALA], confianza=inicial), DOCS)
    assert not resultado.abstencion
    assert resultado.confianza == final


def test_cita_descartada_se_registra(caplog):
    validar_respuesta(respuesta([CITA_BUENA, CITA_MALA]), DOCS)
    assert "Cita descartada" in caplog.text


# --- Con chunks reales -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def reales():
    documentos, ids = trocear(cargar_articulos())
    return dict(zip(ids, documentos, strict=True))


def test_chunks_reales_atribucion_correcta_e_incorrecta(reales):
    docs = [reales["RGPD|articulado|33|1|"], reales["RGPD|articulado|34|1|"]]
    texto = "a más tardar 72 horas después de que haya tenido constancia de ella"
    assert validar_cita(cita(texto, fragmento=1), docs)[1] is None
    # El mismo texto atribuido al art. 34 (fragmento 2) se descarta.
    assert validar_cita(cita(texto, fragmento=2, articulo="34"), docs)[0] is None


def test_chunk_real_con_letras(reales):
    docs = [reales["RGPD|articulado|5|1|"]]
    texto = "mantenidos de forma que se permita la identificación de los interesados"
    assert validar_cita(cita(texto, articulo="5", apartado="1.e"), docs)[1] is None
