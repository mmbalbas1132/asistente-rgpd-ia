"""El grafo de auditoría usa lo que dice el perfil (audit/perfiles.py), sin APIs ni modelos."""
from dataclasses import replace

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda

from asistente_rgpd_ia.audit.graph import aplicar_regla, crear_grafo, extraer_acuerdos_de_texto
from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA
from asistente_rgpd_ia.schemas import Acuerdo, ComprobacionChecklist, ListaAcuerdos, VeredictoPropuesto

DOCS = [Document(page_content="RGPD · Artículo 32 · Apartado 1\n1. El responsable aplicará medidas apropiadas.",
                 metadata={"norma": "RGPD", "tipo": "articulado", "articulo": "32", "apartado": "1", "letras": "",
                           "url": "u32"})]
CHECKLIST = [{"id": "seguridad", "descripcion": "Seguridad", "referencias": ["art. 32 RGPD"], "ambito": "rgpd"}]


class RetrieverQueGraba(BaseRetriever):
    consultas: list[str] = []

    def _get_relevant_documents(self, query, *, run_manager):
        self.consultas.append(query)
        return DOCS


def test_el_grafo_usa_segmentacion_consulta_plantillas_y_estados_del_perfil():
    prompts = []

    def revisor(prompt):
        prompts.append(prompt.to_string())
        return VeredictoPropuesto(estado="no_accionable", explicacion="Sin cita.", que_falta=[], citas=[])

    def comprobador(prompt):
        prompts.append(prompt.to_string())
        return ComprobacionChecklist(obligaciones=[])

    perfil = replace(
        PERFIL_ACTA,
        segmentar=lambda texto: [Acuerdo(id=1, texto=texto.upper(), responsable=None, plazo=None)],
        plantilla_veredicto="PUNTO={punto}\n{context}",
        plantilla_checklist="PUNTOS={puntos}\n{obligaciones}",
        consulta="consulta de prueba: {texto}",
        estados_con_cita=("no_accionable",),            # aquí no_accionable exige cita
    )
    retriever = RetrieverQueGraba(consultas=[])
    grafo = crear_grafo(retriever=retriever, revisor=RunnableLambda(revisor),
                        comprobador=RunnableLambda(comprobador), checklist=CHECKLIST, perfil=perfil)
    resultado = grafo.invoke({"acta": "cláusula única"})

    assert retriever.consultas == ["consulta de prueba: CLÁUSULA ÚNICA"]
    assert any(p.startswith("PUNTO=CLÁUSULA ÚNICA") for p in prompts)
    assert any(p.startswith("PUNTOS=1. CLÁUSULA ÚNICA") for p in prompts)
    fila = resultado["informe"]["acuerdos"][0]
    assert fila["revision_humana"] and "ninguna cita" in fila["motivo_revision"]


def test_extraccion_con_plantilla_del_perfil():
    perfil = replace(PERFIL_ACTA, segmentar=lambda texto: None, plantilla_extraccion="DOC={documento}")
    recibidos = []

    def extractor(prompt):
        recibidos.append(prompt.to_string())
        return ListaAcuerdos(acuerdos=[Acuerdo(id=5, texto="Uno.", responsable=None, plazo=None)])

    acuerdos = extraer_acuerdos_de_texto("texto libre", RunnableLambda(extractor), perfil)
    assert recibidos == ["DOC=texto libre"]
    assert [(a.id, a.texto) for a in acuerdos] == [(1, "Uno.")]


def test_aplicar_regla_con_otros_estados_con_cita():
    acuerdo = Acuerdo(id=1, texto="x", responsable=None, plazo=None)
    propuesto = VeredictoPropuesto(estado="fuera_de_alcance", explicacion="No es de datos.", que_falta=[], citas=[])
    assert not aplicar_regla(acuerdo, propuesto, DOCS).revision_humana
    assert aplicar_regla(acuerdo, propuesto, DOCS, estados_con_cita=("fuera_de_alcance",)).revision_humana
