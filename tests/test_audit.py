"""Tests de la auditoría de actas (reglas de diseño 3 y 4), sin APIs ni modelos."""
import pytest
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda

from asistente_rgpd_ia.audit.graph import (
    acuerdos_numerados,
    aplicar_regla,
    cargar_checklist,
    coherencia_ia,
    crear_grafo,
    normalizar_checklist,
)
from asistente_rgpd_ia.audit.report import construir_informe, informe_markdown
from asistente_rgpd_ia.schemas import (
    Acuerdo,
    Cita,
    ComprobacionChecklist,
    EstadoObligacion,
    ListaAcuerdos,
    VeredictoPropuesto,
)

DOCS = [
    Document(page_content="RGPD · Artículo 32 · Apartado 1\n1. El responsable aplicará medidas apropiadas, que "
                          "incluyan, entre otros: a) la seudonimización y el cifrado de datos personales;",
             metadata={"norma": "RGPD", "tipo": "articulado", "articulo": "32", "apartado": "1", "letras": "",
                       "url": "u32"}),
    Document(page_content="RGPD · Considerando 83\n(83) A fin de mantener la seguridad, el responsable debe evaluar "
                          "los riesgos inherentes al tratamiento y aplicar medidas para mitigarlos, como el cifrado.",
             metadata={"norma": "RGPD", "tipo": "considerando", "articulo": "Considerando 83", "apartado": "",
                       "letras": "", "url": ""}),
]
CITA_32 = Cita(fragmento=1, norma="RGPD", articulo="32", apartado="1",
               texto_literal="la seudonimización y el cifrado de datos personales")
CITA_C83 = Cita(fragmento=2, norma="RGPD", articulo="Considerando 83", apartado="",
                texto_literal="aplicar medidas para mitigarlos, como el cifrado")
CITA_INVENTADA = Cita(fragmento=1, norma="RGPD", articulo="32", apartado="1",
                      texto_literal="el cifrado será obligatorio en todo caso")
ACUERDO = Acuerdo(id=1, texto="Implementar cifrado de datos.", responsable=None, plazo=None)


def propuesto(estado="conforme", citas=(CITA_32,), que_falta=(), explicacion="Medida prevista expresamente."):
    return VeredictoPropuesto(estado=estado, explicacion=explicacion, que_falta=list(que_falta), citas=list(citas))


# --- Extracción ------------------------------------------------------------------------------------

def test_acuerdos_numerados_tras_la_cabecera():
    acta = "# Acta\n\nTexto previo.\n\n**Acuerdos y próximos pasos:**\n1. Cifrar.\n2) Firmar contratos.\n\nFin."
    acuerdos = acuerdos_numerados(acta)
    assert [(a.id, a.texto) for a in acuerdos] == [(1, "Cifrar."), (2, "Firmar contratos.")]


def test_sin_lista_numerada_devuelve_none():
    assert acuerdos_numerados("Reunión: se habló de cifrar los portátiles y de los contratos.") is None
    assert acuerdos_numerados("Acuerdos:\n1. Solo uno.") is None  # una sola línea no es una lista


def test_acta_de_ejemplo():
    from asistente_rgpd_ia.config import RAIZ
    acta = (RAIZ / "eval" / "actas" / "acta_01_proveedores.md").read_text(encoding="utf-8")
    acuerdos = acuerdos_numerados(acta)
    assert len(acuerdos) == 7
    assert acuerdos[6].texto == "Asegurarse de evitar errores en el proceso."


# --- Regla de diseño 3 -----------------------------------------------------------------------------

def test_conforme_con_cita_valida():
    v = aplicar_regla(ACUERDO, propuesto(), DOCS)
    assert v.estado == "conforme" and not v.revision_humana
    assert [c.referencia for c in v.citas_validas] == ["art. 32.1 RGPD"]


@pytest.mark.parametrize("estado,citas,que_falta,motivo", [
    ("conforme", [CITA_INVENTADA], [], "ninguna cita"),
    ("conforme", [], [], "ninguna cita"),
    ("incompleto", [CITA_C83], ["x"], "ninguna cita"),         # solo un considerando: no es base legal
    ("incompleto", [CITA_32], [], "sin indicar qué falta"),
    ("incompleto", [CITA_32], ["  "], "sin indicar qué falta"),
])
def test_sin_respaldo_va_a_revision_humana(estado, citas, que_falta, motivo):
    v = aplicar_regla(ACUERDO, propuesto(estado, citas, que_falta), DOCS)
    assert v.revision_humana and v.estado is None
    assert v.estado_propuesto == estado
    assert motivo in v.motivo_revision


def test_incompleto_con_cita_y_que_falta():
    v = aplicar_regla(ACUERDO, propuesto("incompleto", [CITA_32, CITA_INVENTADA], ["Evaluar el riesgo."]), DOCS)
    assert v.estado == "incompleto" and v.que_falta == ["Evaluar el riesgo."]
    assert len(v.citas_descartadas) == 1


def test_no_accionable_sin_cita_pero_con_justificacion():
    v = aplicar_regla(ACUERDO, propuesto("no_accionable", [], explicacion="Demasiado vago."), DOCS)
    assert v.estado == "no_accionable" and not v.revision_humana


def test_no_accionable_sin_justificacion():
    v = aplicar_regla(ACUERDO, propuesto("fuera_de_alcance", [], explicacion=" "), DOCS)
    assert v.revision_humana and "sin justificarlo" in v.motivo_revision


# --- Regla de diseño 4 -----------------------------------------------------------------------------

CHECKLIST = [
    {"id": "seguridad", "descripcion": "Seguridad", "referencias": ["art. 32 RGPD"], "ambito": "rgpd"},
    {"id": "eipd", "descripcion": "EIPD", "referencias": ["art. 35 RGPD"], "ambito": "rgpd"},
    {"id": "registro", "descripcion": "Registro", "referencias": ["art. 30 RGPD"], "ambito": "rgpd"},
    {"id": "transparencia_ia", "descripcion": "Transparencia IA", "referencias": ["art. 50 RIA"], "ambito": "ia"},
]


def entrada(id_, estado, acuerdo_id=None):
    return EstadoObligacion(obligacion_id=id_, estado=estado, acuerdo_id=acuerdo_id, justificacion="j")


def test_normalizar_checklist():
    comprobacion = ComprobacionChecklist(obligaciones=[
        entrada("seguridad", "cubierta", 1),
        entrada("seguridad", "no_cubierta"),          # duplicada: se ignora
        entrada("eipd", "cubierta", 99),              # acuerdo inexistente
        entrada("inventada", "cubierta", 1),          # no está en la lista curada
        entrada("transparencia_ia", "no_aplica"),
        # "registro" no viene: queda no_cubierta
    ])
    resultado = {o["id"]: o for o in normalizar_checklist(comprobacion, CHECKLIST, [ACUERDO])}
    assert list(resultado) == ["seguridad", "eipd", "registro", "transparencia_ia"]
    assert (resultado["seguridad"]["estado"], resultado["seguridad"]["acuerdo_id"]) == ("cubierta", 1)
    assert resultado["eipd"]["estado"] == "no_cubierta" and resultado["eipd"]["acuerdo_id"] is None
    assert resultado["registro"]["estado"] == "no_cubierta"
    assert resultado["transparencia_ia"]["estado"] == "no_aplica"


def test_rgpd_no_puede_ser_no_aplica():
    comprobacion = ComprobacionChecklist(obligaciones=[entrada("eipd", "no_aplica")])
    resultado = {o["id"]: o for o in normalizar_checklist(comprobacion, CHECKLIST, [ACUERDO])}
    assert resultado["eipd"]["estado"] == "no_cubierta"
    assert "siempre aplican" in resultado["eipd"]["justificacion"]


def test_si_el_acta_trata_ia_ninguna_de_ia_es_no_aplica():
    checklist = CHECKLIST + [{"id": "alfabetizacion_ia", "descripcion": "Alfabetización", "referencias": ["art. 4 RIA"],
                              "ambito": "ia"}]
    comprobacion = ComprobacionChecklist(obligaciones=[
        entrada("alfabetizacion_ia", "cubierta", 1),   # el acta trata IA...
        entrada("transparencia_ia", "no_aplica"),      # ...así que esta sí aplica
    ])
    resultado = {o["id"]: o for o in normalizar_checklist(comprobacion, checklist, [ACUERDO])}
    assert resultado["transparencia_ia"]["estado"] == "no_cubierta"
    assert "trata sistemas de IA" in resultado["transparencia_ia"]["justificacion"]


def test_si_el_acta_no_trata_ia_no_aplica_se_mantiene():
    obligaciones = [{"id": "transparencia_ia", "ambito": "ia", "estado": "no_aplica", "justificacion": "j"},
                    {"id": "eipd", "ambito": "rgpd", "estado": "cubierta", "justificacion": "j"}]
    assert coherencia_ia(obligaciones) == obligaciones


def test_checklist_real_tiene_ambitos_validos():
    assert {o["ambito"] for o in cargar_checklist()} == {"rgpd", "ia"}


# --- Informe ---------------------------------------------------------------------------------------

def test_informe():
    acuerdos = [ACUERDO, Acuerdo(id=2, texto="Evitar | errores.", responsable=None, plazo=None)]
    veredictos = [aplicar_regla(acuerdos[0], propuesto(), DOCS),
                  aplicar_regla(acuerdos[1], propuesto("incompleto", [CITA_INVENTADA], ["x"]), DOCS)]
    obligaciones = normalizar_checklist(ComprobacionChecklist(obligaciones=[entrada("seguridad", "cubierta", 1)]),
                                        CHECKLIST, acuerdos)
    informe = construir_informe(acuerdos, veredictos, obligaciones)
    assert informe["resumen"]["conforme"] == 1 and informe["resumen"]["revision_humana"] == 1
    assert informe["resumen"]["obligaciones_no_cubierta"] == 3

    md = informe_markdown(informe)
    assert "| 1 | Implementar cifrado de datos. | ✅ Conforme | art. 32.1 RGPD |" in md
    assert "Evitar \\| errores." in md                       # la barra no rompe la tabla
    assert "👤 Revisión humana (propuesto: incompleto)" in md
    assert "## Requieren revisión humana" in md
    assert "**EIPD** (art. 35 RGPD)" in md
    assert "> la seudonimización y el cifrado de datos personales" in md
    assert "no sustituye al asesoramiento jurídico" in md


# --- Grafo completo con dobles ---------------------------------------------------------------------

class RetrieverFijo(BaseRetriever):
    documentos: list[Document]

    def _get_relevant_documents(self, query, *, run_manager):
        return self.documentos


def revisor_falso(prompt):
    texto = prompt.to_string()
    if "cifrado" in texto.split("FRAGMENTOS NORMATIVOS")[0]:
        return propuesto()
    return propuesto("no_accionable", [], explicacion="Demasiado vago.")


def comprobador_falso(prompt):
    return ComprobacionChecklist(obligaciones=[entrada("seguridad", "cubierta", 2)])


@pytest.fixture
def grafo():
    return crear_grafo(retriever=RetrieverFijo(documentos=DOCS),
                       extractor=RunnableLambda(lambda _: ListaAcuerdos(acuerdos=[
                           Acuerdo(id=7, texto="Evitar errores.", responsable="TI", plazo=None),
                           Acuerdo(id=7, texto="Implementar cifrado de datos.", responsable=None, plazo="enero")])),
                       revisor=RunnableLambda(revisor_falso),
                       comprobador=RunnableLambda(comprobador_falso),
                       checklist=CHECKLIST)


def test_grafo_completo_con_extraccion(grafo):
    resultado = grafo.invoke({"acta": "Reunión sin lista numerada: se acordó cifrar y evitar errores."})
    acuerdos = resultado["informe"]["acuerdos"]
    assert [a["id"] for a in acuerdos] == [1, 2]              # ids renumerados aunque el modelo repita
    assert [a["estado"] for a in acuerdos] == ["no_accionable", "conforme"]
    assert len(resultado["veredictos"]) == 2                  # una revisión por acuerdo (Send)
    cubiertas = [o for o in resultado["obligaciones"] if o["estado"] == "cubierta"]
    assert [(o["id"], o["acuerdo_id"]) for o in cubiertas] == [("seguridad", 2)]
    assert "# Informe de auditoría del acta" in resultado["informe_md"]


def test_grafo_con_lista_numerada_no_llama_al_extractor():
    def no_debe_llamarse(_):
        raise AssertionError("no debe extraer con el modelo si ya hay lista numerada")
    grafo = crear_grafo(retriever=RetrieverFijo(documentos=DOCS), extractor=RunnableLambda(no_debe_llamarse),
                        revisor=RunnableLambda(revisor_falso), comprobador=RunnableLambda(comprobador_falso),
                        checklist=CHECKLIST)
    resultado = grafo.invoke({"acta": "Acuerdos:\n1. Implementar cifrado de datos.\n2. Evitar errores."})
    assert [a["estado"] for a in resultado["informe"]["acuerdos"]] == ["conforme", "no_accionable"]


def test_un_acuerdo_que_falla_va_a_revision_humana():
    def revisor_que_falla(prompt):
        if "errores" in prompt.to_string().split("FRAGMENTOS NORMATIVOS")[0]:
            raise RuntimeError("API caída")
        return propuesto()
    grafo = crear_grafo(retriever=RetrieverFijo(documentos=DOCS), revisor=RunnableLambda(revisor_que_falla),
                        comprobador=RunnableLambda(comprobador_falso), checklist=CHECKLIST)
    resultado = grafo.invoke({"acta": "Acuerdos:\n1. Implementar cifrado de datos.\n2. Evitar errores."})
    segundo = resultado["informe"]["acuerdos"][1]
    assert segundo["revision_humana"] and "API caída" in segundo["motivo_revision"]
    assert resultado["informe"]["acuerdos"][0]["estado"] == "conforme"
