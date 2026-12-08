"""Tests de la interfaz con streamlit.testing (AppTest), con una cadena falsa: sin APIs ni modelos."""
import pytest
import streamlit as st
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from streamlit.testing.v1 import AppTest

import asistente_rgpd_ia.chain
from asistente_rgpd_ia.citations import TEXTO_ABSTENCION
from asistente_rgpd_ia.config import RAIZ
from asistente_rgpd_ia.schemas import Cita, CitaDescartada, CitaValidada, ResultadoConsulta

DOC = Document(page_content="RGPD · Artículo 33. Notificación · Apartado 1\n1. El responsable la notificará "
                            "a más tardar 72 horas después.",
               metadata={"norma": "RGPD", "tipo": "articulado", "articulo": "33", "apartado": "1",
                         "letras": "", "url": "https://eur-lex.europa.eu/x#art_33"})
CITA = Cita(fragmento=1, norma="RGPD", articulo="33", apartado="1", texto_literal="a más tardar 72 horas después")
CUERPO = DOC.page_content.split("\n", 1)[1]
INICIO = CUERPO.index("a más tardar")


def resultado_falso(pregunta):
    if "fianza" in pregunta:
        return ResultadoConsulta(respuesta=TEXTO_ABSTENCION, abstencion=True, confianza=None, docs=[DOC],
                                 motivo_abstencion="el modelo indica que los fragmentos no contienen la respuesta")
    if "fallo" in pregunta:
        return ResultadoConsulta(respuesta="", abstencion=False, confianza=None, error="Error al procesar: API caída")
    validada = CitaValidada(cita=CITA, referencia="art. 33.1 RGPD", tipo="articulado", url=DOC.metadata["url"],
                            inicio=INICIO, fin=INICIO + len(CITA.texto_literal))
    descartada = CitaDescartada(cita=CITA.model_copy(update={"texto_literal": "en 30 días"}),
                                motivo="texto demasiado corto")
    return ResultadoConsulta(respuesta="En 72 horas.", abstencion=False, confianza="media",
                             citas_validas=[validada], citas_descartadas=[descartada], docs=[DOC])


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(asistente_rgpd_ia.chain, "crear_cadena", lambda: RunnableLambda(resultado_falso))
    st.cache_resource.clear()
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()


def textos(at):
    return " ".join(m.value for m in at.markdown) + " " + " ".join(c.value for c in at.caption)


def test_carga_con_aviso_legal_y_ejemplos(app):
    assert not app.exception
    assert any("no sustituye al asesoramiento jurídico" in i.value for i in app.info)
    assert len([b for b in app.button if b.key and b.key.startswith("ejemplo_")]) == 4
    assert "02024R1689-20260727" in textos(app)  # versión del corpus en la barra lateral


def test_respuesta_con_confianza_citas_y_fragmento_resaltado(app):
    app.chat_input[0].set_value("¿Plazo de la brecha?").run()
    assert not app.exception
    contenido = textos(app)
    assert "En 72 horas." in contenido
    assert "[art. 33.1 RGPD](https://eur-lex.europa.eu/x#art_33)" in contenido
    assert "Confianza media" in contenido
    assert any("1 cita no superó la validación" in e.label for e in app.expander)
    fragmento = next(e for e in app.expander if "Fragmento 1" in e.label)
    assert fragmento.label.startswith("✔")
    assert "<mark>a más tardar 72 horas después</mark>" in fragmento.get("html")[0].proto.body


def test_abstencion_se_muestra_como_aviso(app):
    app.chat_input[0].set_value("¿Plazo para devolver la fianza?").run()
    assert not app.exception
    contenido = textos(app)
    assert TEXTO_ABSTENCION in contenido
    assert "no tratan lo que preguntas" in contenido


def test_error_se_distingue_de_la_abstencion(app):
    app.chat_input[0].set_value("provoca un fallo").run()
    assert [e.value for e in app.error] == ["Error al procesar: API caída"]


def test_pregunta_de_ejemplo_se_lanza_con_un_clic(app):
    app.button(key="ejemplo_3").click().run()
    assert TEXTO_ABSTENCION in textos(app)  # el ejemplo 4 es la pregunta de la fianza


# --- Pestaña de auditoría --------------------------------------------------------------------------

def informe_falso(entrada):
    from asistente_rgpd_ia.audit.graph import aplicar_regla
    from asistente_rgpd_ia.audit.report import construir_informe, informe_markdown
    from asistente_rgpd_ia.schemas import Acuerdo, VeredictoPropuesto

    acuerdos = [Acuerdo(id=1, texto="Notificar brechas en 72 horas.", responsable=None, plazo=None),
                Acuerdo(id=2, texto="Evitar errores.", responsable=None, plazo=None)]
    veredictos = [
        aplicar_regla(acuerdos[0], VeredictoPropuesto(estado="incompleto", explicacion="Falta el destinatario.",
                                                      que_falta=["Notificar a la autoridad de control."],
                                                      citas=[CITA]), [DOC]),
        aplicar_regla(acuerdos[1],
                      VeredictoPropuesto(estado="conforme", explicacion="x", que_falta=[], citas=[]), [DOC]),
    ]
    obligaciones = [{"id": "eipd", "descripcion": "Evaluación de impacto", "referencias": ["art. 35 RGPD"],
                     "ambito": "rgpd", "estado": "no_cubierta", "acuerdo_id": None, "justificacion": "j"}]
    informe = construir_informe(acuerdos, veredictos, obligaciones)
    return {"informe": informe, "informe_md": informe_markdown(informe)}


@pytest.fixture
def app_auditoria(monkeypatch):
    import asistente_rgpd_ia.audit.graph
    monkeypatch.setattr(asistente_rgpd_ia.chain, "crear_cadena", lambda: RunnableLambda(resultado_falso))
    monkeypatch.setattr(asistente_rgpd_ia.audit.graph, "crear_grafo", lambda: RunnableLambda(informe_falso))
    st.cache_resource.clear()
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()


def test_auditoria_muestra_informe(app_auditoria):
    at = app_auditoria
    boton = next(b for b in at.button if "Auditar" in b.label)
    assert boton.disabled                                    # sin acta no se puede auditar
    next(b for b in at.button if "acta de ejemplo" in b.label).click().run()
    assert "Borrar automáticamente" in at.text_area(key="acta_texto").value
    next(b for b in at.button if "Auditar" in b.label).click().run()
    assert not at.exception

    assert [m.value for m in at.metric][:5] == ["0", "1", "0", "0", "1"]   # 1 incompleto, 1 revisión humana
    etiquetas = [e.label for e in at.expander]
    assert any(e.startswith("1. Notificar brechas") and "Incompleto" in e for e in etiquetas)
    assert any(e.startswith("2. Evitar errores") and "Revisión humana" in e for e in etiquetas)
    assert any("ninguna cita" in w.value for w in at.warning)
    assert any("Evaluación de impacto" in m.value for m in at.markdown)
    assert len(at.get("download_button")) == 2


# --- Respaldo web ----------------------------------------------------------------------------------

def test_respaldo_web_aparte_y_solo_si_se_activa(app, monkeypatch):
    import asistente_rgpd_ia.web_fallback as web
    respuesta = {"results": [{"title": "NIS2 en EUR-Lex", "url": "https://eur-lex.europa.eu/eli/dir/2022/2555",
                              "content": "Directiva sobre ciberseguridad."}]}
    monkeypatch.setattr(web, "crear_buscador", lambda: RunnableLambda(lambda _: respuesta))

    app.chat_input[0].set_value("¿Plazo para devolver la fianza?").run()       # abstención, web desactivada
    assert "Fuente web oficial" not in textos(app)

    app.toggle(key="usar_web").set_value(True).run()
    app.chat_input[0].set_value("¿Plazo para devolver la fianza otra vez?").run()
    contenido = textos(app)
    assert "Fuente web oficial (no verificada contra el corpus)" in contenido
    assert "[NIS2 en EUR-Lex](https://eur-lex.europa.eu/eli/dir/2022/2555)" in contenido
    # Las URLs web nunca aparecen entre las citas verificadas.
    citas = [m.value for m in app.markdown if "Citas verificadas" in m.value or m.value.startswith("- [art.")]
    assert all("eli/dir/2022/2555" not in c for c in citas)


def test_auditoria_espera_si_hay_otro_documento_en_revision(app_auditoria, monkeypatch):
    from contextlib import contextmanager

    import asistente_rgpd_ia.cola

    avisos = []

    @contextmanager
    def turno_ocupado(al_esperar):
        al_esperar()
        avisos.append(True)
        yield

    monkeypatch.setattr(asistente_rgpd_ia.cola, "turno_documento", turno_ocupado)
    at = app_auditoria
    next(b for b in at.button if "acta de ejemplo" in b.label).click().run()
    next(b for b in at.button if "Auditar" in b.label).click().run()
    assert not at.exception
    assert avisos == [True]
    assert not any("otro documento en revisión" in i.value for i in at.info)  # el aviso se quita al empezar
    assert at.metric
