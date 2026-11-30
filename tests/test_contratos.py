"""Perfil contrato (revisión de contratos de encargo, art. 28 RGPD), sin APIs ni modelos."""
import json
import typing

import pytest
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda

from asistente_rgpd_ia.audit.graph import (
    aplicar_regla,
    cargar_checklist,
    crear_grafo,
    indice_documento,
    normalizar_checklist,
)
from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA, PERFIL_CONTRATO, clausulas_numeradas
from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.schemas import (
    Cita,
    Clausula,
    ComprobacionChecklistContrato,
    EstadoObligacionContrato,
    ListaClausulas,
    VeredictoClausulaPropuesto,
)

DOCS = [
    Document(page_content="RGPD · Artículo 28 · Apartado 2\n2. El encargado del tratamiento no recurrirá a otro "
                          "encargado sin la autorización previa por escrito, específica o general, del responsable.",
             metadata={"norma": "RGPD", "tipo": "articulado", "articulo": "28", "apartado": "2", "letras": "",
                       "url": "u28"}),
    Document(page_content="RGPD · Considerando 81\n(81) Para garantizar el cumplimiento de las disposiciones del "
                          "presente Reglamento, el responsable debe recurrir a encargados que ofrezcan garantías.",
             metadata={"norma": "RGPD", "tipo": "considerando", "articulo": "Considerando 81", "apartado": "",
                       "letras": "", "url": ""}),
]
CITA_28_2 = Cita(fragmento=1, norma="RGPD", articulo="28", apartado="2",
                 texto_literal="no recurrirá a otro encargado sin la autorización previa por escrito")
CITA_C81 = Cita(fragmento=2, norma="RGPD", articulo="Considerando 81", apartado="",
                texto_literal="el responsable debe recurrir a encargados que ofrezcan garantías")
CLAUSULA = Clausula(id=1, titulo="TERCERA.- Subencargados",
                    texto="TERCERA.- Subencargados\nEl proveedor podrá subcontratar libremente sin autorización.")


def propuesto(estado="contrario", citas=(CITA_28_2,), que_falta=(), que_contradice="Exige autorización previa.",
              explicacion="Permite subcontratar sin autorización."):
    return VeredictoClausulaPropuesto(estado=estado, explicacion=explicacion, que_falta=list(que_falta),
                                      que_contradice=que_contradice, citas=list(citas))


# --- Segmentación (D6) -----------------------------------------------------------------------------

CONTRATO = """# CONTRATO DE ENCARGO DEL TRATAMIENTO

REUNIDOS
De una parte, Responsable Ficticio, S.L.

EXPONEN
PRIMERO.- Que el responsable presta servicios.
SEGUNDO.- Que el encargado ofrece alojamiento.

CLÁUSULAS

**PRIMERA.- Objeto.** El encargado tratará los datos para alojar la web.

## SEGUNDA. Obligaciones del encargado
El encargado se obliga a:
1. Tratar los datos según instrucciones.
2. Mantener la confidencialidad.

TERCERA.- Subencargados
3.1 Podrá subcontratar con autorización general.
3.2 Informará de los cambios.

ANEXO I. Medidas de seguridad
Cifrado en reposo.

Y en prueba de conformidad, firman.
Fdo.: las partes
"""


@pytest.fixture(scope="module")
def clausulas():
    return clausulas_numeradas(CONTRATO)


def test_segmenta_por_encabezados_e_ignora_preambulo_y_firmas(clausulas):
    assert [c.id for c in clausulas] == [1, 2, 3, 4, 5]
    assert clausulas[0].texto == "PRIMERA.- Objeto. El encargado tratará los datos para alojar la web."  # sin **
    assert not any("Que el responsable" in c.texto for c in clausulas)  # expositivo en masculino: no es cláusula
    assert not any("prueba de conformidad" in c.texto or "Fdo." in c.texto for c in clausulas)


def test_lista_numerada_dentro_de_una_clausula_no_se_separa(clausulas):
    assert clausulas[1].titulo == "SEGUNDA. Obligaciones del encargado"
    assert clausulas[1].texto.endswith("1. Tratar los datos según instrucciones.\n2. Mantener la confidencialidad.")


def test_subapartados_con_el_encabezado_de_la_madre(clausulas):
    assert [(c.titulo, c.texto) for c in clausulas[2:4]] == [
        ("TERCERA.- Subencargados (3.1)", "TERCERA.- Subencargados\n3.1 Podrá subcontratar con autorización general."),
        ("TERCERA.- Subencargados (3.2)", "TERCERA.- Subencargados\n3.2 Informará de los cambios."),
    ]  # la madre solo tiene encabezado: no se evalúa aparte


def test_anexo_es_una_clausula(clausulas):
    assert clausulas[4].texto == "ANEXO I. Medidas de seguridad\nCifrado en reposo."


def test_madre_con_texto_propio_si_se_evalua():
    contrato = "1. Objeto\nEl encargado alojará la web.\n2. Seguridad\n2.1 Cifrará los datos.\n2.2 Hará copias."
    clausulas = clausulas_numeradas(contrato)
    assert [c.titulo for c in clausulas] == ["1. Objeto", "2. Seguridad (2.1)", "2. Seguridad (2.2)"]


@pytest.mark.parametrize("contrato,titulos", [
    ("Cláusula 1. Objeto\nTexto.\nCláusula 2. Duración\nTexto.", ["Cláusula 1. Objeto", "Cláusula 2. Duración"]),
    ("## 1. Objeto\nTexto.\n## 2. Duración\nTexto.", ["1. Objeto", "2. Duración"]),
    ("DÉCIMA.- Foro\nTexto.\nUNDÉCIMA: Ley\nTexto.\nDécima segunda. Notificaciones",
     ["DÉCIMA.- Foro", "UNDÉCIMA: Ley", "Décima segunda. Notificaciones"]),
])
def test_estilos_de_encabezado(contrato, titulos):
    assert [c.titulo for c in clausulas_numeradas(contrato)] == titulos


def test_titulo_anexo_y_otra_formula_de_firmas():
    contrato = ("# Anexo de tratamiento de datos\nPreámbulo.\nCláusula 1. Objeto.\nTexto.\nCláusula 2. Precio.\n"
                "Texto.\nANEXO I. Medidas.\nCifrado.\nY para que así conste, firman.")
    assert [c.titulo for c in clausulas_numeradas(contrato)] == ["Cláusula 1. Objeto.", "Cláusula 2. Precio.",
                                                                  "ANEXO I. Medidas."]
    assert clausulas_numeradas(contrato)[-1].texto == "ANEXO I. Medidas.\nCifrado."


def test_sin_clausulas_devuelve_none():
    assert clausulas_numeradas("El proveedor alojará la web y cifrará los datos.") is None
    assert clausulas_numeradas("PRIMERA.- Única cláusula.") is None   # una sola no es una lista


def test_sin_encabezados_extrae_con_el_modelo():
    grafo = crear_grafo(retriever=RetrieverFijo(documentos=DOCS),
                        extractor=RunnableLambda(lambda _: ListaClausulas(clausulas=[
                            Clausula(id=9, titulo="", texto="Subcontratará libremente."),
                            Clausula(id=9, titulo="", texto="Precio: 100 euros.")])),
                        revisor=RunnableLambda(revisor_falso), comprobador=RunnableLambda(comprobador_falso),
                        checklist=CHECKLIST, perfil=PERFIL_CONTRATO)
    resultado = grafo.invoke({"acta": "Contrato sin encabezados."})
    assert [c["id"] for c in resultado["informe"]["clausulas"]] == [1, 2]


# --- Regla de contrario (D1) -----------------------------------------------------------------------

def test_contrario_con_cita_y_que_contradice():
    v = aplicar_regla(CLAUSULA, propuesto(), DOCS, PERFIL_CONTRATO.estados_con_cita)
    assert v.estado == "contrario" and not v.revision_humana
    assert v.que_contradice == "Exige autorización previa."
    assert [c.referencia for c in v.citas_validas] == ["art. 28.2 RGPD"]


@pytest.mark.parametrize("citas,que_contradice,motivo", [
    ([], "Exige autorización.", "ninguna cita"),
    ([CITA_C81], "Exige autorización.", "ninguna cita"),   # solo un considerando: no es base legal
    ([CITA_28_2], "  ", "sin indicar qué contradice"),
])
def test_contrario_sin_respaldo_va_a_revision_humana(citas, que_contradice, motivo):
    v = aplicar_regla(CLAUSULA, propuesto(citas=citas, que_contradice=que_contradice), DOCS,
                      PERFIL_CONTRATO.estados_con_cita)
    assert v.revision_humana and v.estado is None and v.estado_propuesto == "contrario"
    assert motivo in v.motivo_revision


def test_que_contradice_solo_en_contrario():
    v = aplicar_regla(CLAUSULA, propuesto("conforme", que_contradice="sobra"), DOCS, PERFIL_CONTRATO.estados_con_cita)
    assert v.estado == "conforme" and v.que_contradice == ""


# --- Perfil y checklist ----------------------------------------------------------------------------

@pytest.mark.parametrize("perfil", [PERFIL_ACTA, PERFIL_CONTRATO], ids=["acta", "contrato"])
def test_estados_del_perfil_coinciden_con_el_esquema(perfil):
    literal = perfil.esquema_veredicto.model_fields["estado"].annotation
    assert perfil.estados == typing.get_args(literal)
    assert set(perfil.estados_con_cita) <= set(perfil.estados)


def test_campo_id():
    assert (PERFIL_ACTA.campo_id, PERFIL_CONTRATO.campo_id) == ("acuerdo_id", "clausula_id")


def test_checklist_del_contrato():
    checklist = cargar_checklist(PERFIL_CONTRATO.ruta_checklist)
    assert [o["id"] for o in checklist] == [
        "objeto_duracion", "datos_interesados", "obligaciones_responsable", "instrucciones_documentadas",
        "confidencialidad", "seguridad", "subencargados", "asistencia_derechos", "asistencia_32_36",
        "notificacion_brechas", "supresion_devolucion", "auditorias", "aviso_instrucciones"]
    assert {o["ambito"] for o in checklist} == {"contrato"}


CHECKLIST = [
    {"id": "subencargados", "descripcion": "Subencargados", "referencias": ["art. 28.2 RGPD"], "ambito": "contrato"},
    {"id": "auditorias", "descripcion": "Auditorías", "referencias": ["art. 28.3.h RGPD"], "ambito": "contrato"},
    {"id": "seguridad", "descripcion": "Seguridad", "referencias": ["art. 28.3.c RGPD"], "ambito": "contrato"},
]


def entrada(id_, estado, clausula_id=None):
    return EstadoObligacionContrato(obligacion_id=id_, estado=estado, clausula_id=clausula_id, justificacion="j")


def test_normalizar_checklist_con_clausula_id():
    comprobacion = ComprobacionChecklistContrato(obligaciones=[
        entrada("subencargados", "cubierta", 1),
        entrada("auditorias", "cubierta", 99),        # cláusula inexistente
    ])
    resultado = {o["id"]: o for o in normalizar_checklist(comprobacion, CHECKLIST, [CLAUSULA], "clausula_id")}
    assert (resultado["subencargados"]["estado"], resultado["subencargados"]["clausula_id"]) == ("cubierta", 1)
    assert resultado["auditorias"]["estado"] == "no_cubierta" and resultado["auditorias"]["clausula_id"] is None
    assert resultado["seguridad"]["estado"] == "no_cubierta"
    assert "acuerdo_id" not in resultado["seguridad"]


def test_el_esquema_del_contrato_no_admite_no_aplica():
    with pytest.raises(ValueError):
        entrada("seguridad", "no_aplica")


# --- Grafo completo con dobles ---------------------------------------------------------------------

class RetrieverFijo(BaseRetriever):
    documentos: list[Document]

    def _get_relevant_documents(self, query, *, run_manager):
        return self.documentos


def revisor_falso(prompt):
    clausula = prompt.to_string().split("RESTO DEL CONTRATO")[0]  # solo la cláusula revisada, sin el índice
    if "Precio" in clausula:
        return propuesto("fuera_de_alcance", [], que_contradice="", explicacion="Cláusula comercial.")
    return propuesto()


def comprobador_falso(prompt):
    return ComprobacionChecklistContrato(obligaciones=[entrada("subencargados", "cubierta", 1)])


def test_grafo_completo_con_el_perfil_contrato():
    grafo = crear_grafo(retriever=RetrieverFijo(documentos=DOCS), revisor=RunnableLambda(revisor_falso),
                        comprobador=RunnableLambda(comprobador_falso), checklist=CHECKLIST, perfil=PERFIL_CONTRATO)
    resultado = grafo.invoke({"acta": "PRIMERA.- Subencargados\nSubcontratará libremente.\n\nSEGUNDA.- Precio\n100 €."})
    informe = resultado["informe"]
    assert "acuerdos" not in informe
    assert [(c["titulo"], c["estado"]) for c in informe["clausulas"]] == [
        ("PRIMERA.- Subencargados", "contrario"), ("SEGUNDA.- Precio", "fuera_de_alcance")]
    assert informe["clausulas"][0]["que_contradice"] == "Exige autorización previa."
    assert informe["resumen"]["clausulas"] == 2 and informe["resumen"]["contrario"] == 1
    assert [o["clausula_id"] for o in informe["obligaciones"]] == [1, None, None]

    md = resultado["informe_md"]
    assert md.startswith("# Informe de revisión del contrato de encargo (art. 28 RGPD)")
    assert "- **2 cláusulas:** 0 conformes · 0 incompletas · 1 contraria · 0 no accionables · 1 fuera de alcance" in md
    assert "- **Obligaciones de la lista curada (3):** 2 no cubiertas · 1 cubierta" in md and "no aplica" not in md
    assert "| # | Cláusula | Veredicto |" in md
    assert "⛔ Contrario | art. 28.2 RGPD |" in md and "**Contradice:** Exige autorización previa." in md
    assert "## Contenido obligatorio del contrato (art. 28.3 RGPD)" in md     # tabla por obligación
    assert "| Subencargados | art. 28.2 RGPD | PRIMERA.- Subencargados | ⛔ Contrario |" in md
    assert "| Auditorías | art. 28.3.h RGPD | ❌ No cubierta | — |" in md
    assert "### ❌ No cubiertas" not in md
    assert "### Cláusula 1: PRIMERA.- Subencargados" in md


# --- Contratos de evaluación (eval/contratos) ------------------------------------------------------

CONTRATOS = sorted((RAIZ / "eval" / "contratos").glob("*.esperado.json"))
CONTRATOS_NUEVOS = sorted((RAIZ / "eval" / "contratos_nuevos").glob("*.esperado.json"))  # conjunto apartado
CONTRATOS_CONTROL = sorted((RAIZ / "eval" / "contratos_control").glob("*.esperado.json"))  # control de la v4


@pytest.fixture(scope="module")
def articulos():
    from asistente_rgpd_ia.ingest import cargar_articulos
    return {(a.norma, a.articulo): a for a in cargar_articulos() if a.tipo in ("articulado", "anexo")}


def test_hay_cinco_contratos():
    assert len(CONTRATOS) == 5


def test_conjunto_apartado_de_tres_contratos():
    assert len(CONTRATOS_NUEVOS) == 3


def test_conjunto_de_control_de_tres_contratos():
    assert len(CONTRATOS_CONTROL) == 3


@pytest.mark.parametrize("ruta", CONTRATOS + CONTRATOS_NUEVOS + CONTRATOS_CONTROL,
                         ids=lambda r: r.name.removesuffix(".esperado.json"))
def test_esperado_coherente_con_el_contrato(ruta, articulos):
    esperado = json.loads(ruta.read_text(encoding="utf-8"))
    contrato = (ruta.parent / esperado["contrato"]).read_text(encoding="utf-8")
    assert "empresas ficticias" in contrato

    clausulas = clausulas_numeradas(contrato)                 # la segmentación reproduce el esperado
    assert [(c.id, c.titulo, c.texto) for c in clausulas] == \
           [(e["id"], e["titulo"], e["texto"]) for e in esperado["clausulas"]]

    for e in esperado["clausulas"]:
        assert e["estado"] in PERFIL_CONTRATO.estados and e["debe_senalar"]
        # caso (informativo): "repartida" = conforme con su complemento en otra cláusula;
        # "trampa" = incompleto sin lo que falta en ninguna parte del contrato
        assert {None: e["estado"], "repartida": "conforme", "trampa": "incompleto"}[e.get("caso")] == e["estado"]
        # criterio (informativo, conjunto de control): qué criterio prueba la cláusula y si es caso o contracaso
        assert isinstance(e.get("criterio", ""), str)
        assert bool(e["articulos_clave"]) == (e["estado"] in PERFIL_CONTRATO.estados_con_cita)
        for ref in e["articulos_clave"]:
            articulo = articulos[(ref["norma"], ref["articulo"])]
            assert not ref["apartado"] or any(a.numero == ref["apartado"] for a in articulo.apartados), ref

    obligaciones = esperado["obligaciones"]
    ids = [*obligaciones["cubiertas"], *obligaciones["no_cubiertas"], *obligaciones["dudosas"]]
    assert sorted(ids) == sorted(o["id"] for o in cargar_checklist(PERFIL_CONTRATO.ruta_checklist))
    assert set(obligaciones["cubiertas"].values()) <= {c.id for c in clausulas}


# --- Métricas de evaluación con el perfil contrato -------------------------------------------------

def test_metricas_con_el_perfil_contrato():
    from asistente_rgpd_ia.evaluacion import estabilidad, resumir_auditoria

    cita_28_3 = {"norma": "RGPD", "articulo": "28", "apartado": "3", "tipo": "articulado"}
    clave_28_2 = [{"norma": "RGPD", "articulo": "28", "apartado": "2"}]
    esperado = {
        "clausulas": [
            {"id": 1, "texto": "Subcontratará libremente.", "estado": "contrario", "articulos_clave": clave_28_2},
            {"id": 2, "texto": "Precio.", "estado": "fuera_de_alcance", "articulos_clave": []},
            {"id": 3, "texto": "Autorización general.", "estado": "incompleto", "articulos_clave": clave_28_2},
        ],
        "obligaciones": {"cubiertas": {"subencargados": 1}, "no_cubiertas": ["auditorias"], "dudosas": []},
    }
    informe = {
        "clausulas": [
            {"texto": "Subcontratará libremente.", "estado": "contrario", "revision_humana": False,
             "citas": [cita_28_3]},                                  # artículo bien, apartado mal
            {"texto": "Precio.", "estado": "fuera_de_alcance", "revision_humana": False, "citas": []},
            {"texto": "Autorización general.", "estado": "contrario", "revision_humana": False, "citas": []},
        ],
        "obligaciones": [{"id": "subencargados", "estado": "cubierta"}, {"id": "auditorias", "estado": "no_cubierta"}],
    }
    r = resumir_auditoria([(esperado, informe)], PERFIL_CONTRATO, apartado=True)
    assert r["clausulas"] == 3 and "acuerdos" not in r
    assert r["exactitud"] == 2 / 3
    assert r["matriz"]["incompleto"]["contrario"] == 1                   # la frontera incompleto/contrario
    assert r["por_estado"]["contrario"]["precision"] == 1 / 2
    assert r["veredictos_con_cita_valida"] == 1 / 2                     # contrario también exige cita
    assert r["acierto_articulo"] == 1 / 2 and r["acierto_apartado"] == 0
    assert r["omisiones_precision"] == 1 and r["no_aplica_exactitud"] is None
    assert "acierto_apartado" not in resumir_auditoria([(esperado, informe)], PERFIL_CONTRATO)
    assert estabilidad(informe, informe, PERFIL_CONTRATO) == {"clausulas": 1, "obligaciones": 1}


# --- Índice del contrato (v3) ----------------------------------------------------------------------

def test_indice_documento_excluye_la_actual_y_usa_el_principio_del_texto(clausulas):
    indice = indice_documento(clausulas, clausulas[2])            # revisando TERCERA (3.1)
    lineas = indice.splitlines()
    assert len(lineas) == len(clausulas) - 1
    assert "(3.1)" not in indice                                  # no se incluye a sí misma
    # subapartado: encabezado de la madre con su número y el texto propio, sin repetir el encabezado
    assert "- TERCERA.- Subencargados (3.2) — 3.2 Informará de los cambios." in lineas
    # encabezado y cuerpo en la misma línea: se muestra una sola vez
    assert lineas[0] == "- PRIMERA.- Objeto. El encargado tratará los datos para alojar la web."


def test_indice_documento_recorta_en_palabra_completa():
    largo = Clausula(id=2, titulo="SEGUNDA.- Datos.", texto="SEGUNDA.- Datos.\n" + "palabra " * 40)
    indice = indice_documento([CLAUSULA, largo], CLAUSULA, maximo=50)
    cuerpo = indice.split(" — ", 1)[1]
    assert cuerpo.endswith("palabra…") and len(cuerpo) <= 51


def test_indice_documento_sin_otros_puntos():
    assert indice_documento([CLAUSULA], CLAUSULA) == "(no hay más puntos)"


def test_el_revisor_recibe_el_indice_de_las_demas_clausulas():
    recibidos = []

    def revisor(prompt):
        recibidos.append(prompt.to_string())
        return propuesto("fuera_de_alcance", [], que_contradice="", explicacion="x")

    grafo = crear_grafo(retriever=RetrieverFijo(documentos=DOCS), revisor=RunnableLambda(revisor),
                        comprobador=RunnableLambda(comprobador_falso), checklist=CHECKLIST, perfil=PERFIL_CONTRATO)
    grafo.invoke({"acta": "PRIMERA.- Objeto\nAlojar la web.\n\nSEGUNDA.- Precio\n100 euros."})
    revision_objeto = next(r for r in recibidos if r.split("RESTO DEL CONTRATO")[0].endswith(
        "CLÁUSULA: PRIMERA.- Objeto\nAlojar la web.\n\n"))
    indice = revision_objeto.split("RESTO DEL CONTRATO")[1].split("FRAGMENTOS NORMATIVOS")[0]
    assert "- SEGUNDA.- Precio — 100 euros." in indice and "Alojar la web" not in indice


def test_las_actas_no_reciben_indice():
    from langchain_core.prompts import PromptTemplate
    assert "indice" not in PromptTemplate.from_template(PERFIL_ACTA.plantilla_veredicto).input_variables
