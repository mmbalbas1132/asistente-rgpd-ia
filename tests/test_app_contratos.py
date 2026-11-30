"""Pestaña de revisión de contratos con streamlit.testing (AppTest) y un grafo falso: sin APIs ni modelos."""
import pytest
import streamlit as st
from langchain_core.runnables import RunnableLambda
from streamlit.testing.v1 import AppTest

import asistente_rgpd_ia.chain
from asistente_rgpd_ia.audit.perfiles import PERFIL_CONTRATO
from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.schemas import Clausula, VeredictoClausulaPropuesto
from tests.test_app import CITA, DOC, resultado_falso


def informe_contrato_falso(entrada):
    from asistente_rgpd_ia.audit.graph import aplicar_regla
    from asistente_rgpd_ia.audit.report import construir_informe, informe_markdown

    clausulas = [Clausula(id=1, titulo="Cláusula 7. Incidentes de seguridad.",
                          texto="Cláusula 7. Incidentes de seguridad.\nComunicará las brechas cuando termine la "
                                "investigación."),
                 Clausula(id=2, titulo="Cláusula 10. Precio.", texto="Cláusula 10. Precio.\n100 euros al mes.")]
    veredictos = [
        aplicar_regla(clausulas[0], VeredictoClausulaPropuesto(
            estado="contrario", explicacion="Condiciona la notificación.", que_falta=[],
            que_contradice="La norma exige notificar sin dilación indebida.", citas=[CITA]), [DOC],
            PERFIL_CONTRATO.estados_con_cita),
        aplicar_regla(clausulas[1], VeredictoClausulaPropuesto(
            estado="fuera_de_alcance", explicacion="Comercial.", que_falta=[], que_contradice="", citas=[]), [DOC],
            PERFIL_CONTRATO.estados_con_cita),
    ]
    obligaciones = [
        {"id": "notificacion_brechas", "descripcion": "Notificar las brechas", "referencias": ["art. 33.2 RGPD"],
         "ambito": "contrato", "estado": "cubierta", "clausula_id": 1, "justificacion": "j"},
        {"id": "auditorias", "descripcion": "Auditorías e inspecciones", "referencias": ["art. 28.3.h RGPD"],
         "ambito": "contrato", "estado": "no_cubierta", "clausula_id": None, "justificacion": "j"},
    ]
    informe = construir_informe(clausulas, veredictos, obligaciones, PERFIL_CONTRATO)
    return {"informe": informe, "informe_md": informe_markdown(informe, PERFIL_CONTRATO)}


@pytest.fixture
def app_contratos(monkeypatch):
    import asistente_rgpd_ia.audit.graph as modulo_grafo
    monkeypatch.setattr(asistente_rgpd_ia.chain, "crear_cadena", lambda: RunnableLambda(resultado_falso))
    monkeypatch.setattr(modulo_grafo, "crear_grafo",
                        lambda **kwargs: RunnableLambda(informe_contrato_falso))
    st.cache_resource.clear()
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()


def test_revision_de_contrato(app_contratos):
    at = app_contratos
    assert [t.label for t in at.tabs] == ["💬 Preguntas", "📝 Auditoría de actas", "📑 Revisión de contratos"]
    boton = next(b for b in at.button if "Revisar el contrato" in b.label)
    assert boton.disabled                                    # sin contrato no se puede revisar
    next(b for b in at.button if "contrato de ejemplo" in b.label).click().run()
    assert "Software Ficticio de Gestión" in at.text_area(key="contrato_texto").value
    next(b for b in at.button if "Revisar el contrato" in b.label).click().run()
    assert not at.exception

    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Contrarias"] == "1" and metricas["Incompletas"] == "0" and metricas["Fuera de alcance"] == "1"
    etiquetas = [e.label for e in at.expander]
    assert "Cláusula 7. Incidentes de seguridad. — ⛔ Contrario" in etiquetas  # el encabezado, no el texto
    markdown = " ".join(m.value for m in at.markdown)
    assert "**Qué contradice:** La norma exige notificar sin dilación indebida." in markdown
    assert "| Notificar las brechas | art. 33.2 RGPD | Cláusula 7. Incidentes de seguridad. | ⛔ Contrario |" \
        in markdown
    assert "| Auditorías e inspecciones | art. 28.3.h RGPD | ❌ No cubierta | — |" in markdown
    assert any("2 cláusulas" in c.value and "1 no cubierta" in c.value for c in at.caption)
    descargas = at.get("download_button")
    assert len(descargas) == 2


def test_singular_en_el_informe_de_actas():
    from asistente_rgpd_ia.audit.report import informe_markdown
    from tests.test_app import informe_falso

    md = informe_markdown(informe_falso(None)["informe"])
    assert ("- **2 acuerdos:** 0 conformes · 1 incompleto · 0 no accionables · 0 fuera de alcance · "
            "1 para revisión humana") in md
    assert "- **Obligaciones de la lista curada (1):** 1 no cubierta · 0 cubiertas" in md


# --- Botón «Limpiar» de las pestañas de documentos -------------------------------------------------

@pytest.fixture
def app_documentos(monkeypatch):
    """App con grafos falsos para actas y contratos (crear_grafo() o crear_grafo(perfil=...))."""
    import asistente_rgpd_ia.audit.graph as modulo_grafo
    from tests.test_app import informe_falso

    def grafo_falso(perfil=None, **kwargs):
        return RunnableLambda(informe_contrato_falso if perfil is PERFIL_CONTRATO else informe_falso)

    monkeypatch.setattr(asistente_rgpd_ia.chain, "crear_cadena", lambda: RunnableLambda(resultado_falso))
    monkeypatch.setattr(modulo_grafo, "crear_grafo", grafo_falso)
    st.cache_resource.clear()
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()


def boton(at, texto, clave=None):
    return next(b for b in at.button if (b.key == clave if clave else texto in b.label))


def test_limpiar_cada_pestana_sin_tocar_las_demas(app_documentos):
    at = app_documentos
    assert boton(at, "", "limpiar_acta").disabled and boton(at, "", "limpiar_contrato").disabled  # nada que limpiar
    at.chat_input[0].set_value("¿Plazo de la brecha?").run()                 # el chat tiene una respuesta
    boton(at, "acta de ejemplo").click().run()
    boton(at, "Auditar").click().run()
    boton(at, "contrato de ejemplo").click().run()
    boton(at, "Revisar el contrato").click().run()
    assert "auditoria" in at.session_state and "revision_contrato" in at.session_state

    boton(at, "", "limpiar_acta").click().run()
    assert not at.exception
    assert at.text_area(key="acta_texto").value == "" and "auditoria" not in at.session_state
    assert boton(at, "Auditar").disabled and boton(at, "", "limpiar_acta").disabled
    assert "Software Ficticio de Gestión" in at.text_area(key="contrato_texto").value   # el contrato sigue
    assert "revision_contrato" in at.session_state and len(at.session_state.messages) == 2  # y el chat también

    boton(at, "", "limpiar_contrato").click().run()
    assert at.text_area(key="contrato_texto").value == "" and "revision_contrato" not in at.session_state
    assert len(at.session_state.messages) == 2
    assert not any("Contenido obligatorio del contrato" in m.value for m in at.markdown)   # sin informe


def test_subir_un_pdf_en_las_pestanas_de_documentos(app_documentos, monkeypatch):
    """Un PDF con texto se revisa como si se hubiera pegado; uno escaneado avisa y no deja revisar."""
    from tests.test_documentos import FIXTURES, pdf_en_blanco

    at = app_documentos
    subidas = {u.label.split()[2]: u for u in at.file_uploader}  # "Sube el acta (...)" -> "acta"
    assert all(".pdf" in u.allowed_type for u in subidas.values())

    pdf = (FIXTURES / "contrato_09_reservas_hotel.pdf").read_bytes()
    subidas["contrato"].set_value(("contrato.pdf", pdf, "application/pdf")).run()
    assert not at.exception and not at.warning
    assert not boton(at, "Revisar el contrato").disabled
    boton(at, "Revisar el contrato").click().run()
    assert "revision_contrato" in at.session_state and "error" not in at.session_state.revision_contrato

    subidas = {u.label.split()[2]: u for u in at.file_uploader}
    subidas["acta"].set_value(("escaneada.pdf", pdf_en_blanco(), "application/pdf")).run()
    assert any("no contiene texto seleccionable" in w.value for w in at.warning)
    assert boton(at, "Auditar").disabled
