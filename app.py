"""Interfaz web (Streamlit) del asistente.

Uso (desde la raíz del proyecto):
    streamlit run app.py

Pestaña de preguntas: chat con la respuesta, el indicador de confianza y las citas validadas; aviso
claro cuando hay abstención; panel con los fragmentos que recibió el modelo y el texto citado
resaltado. Cada mensaje guarda el ResultadoConsulta completo, así que el historial se pinta igual
en cada recarga.

Pestaña de auditoría: pegar o subir un acta y ver el informe del grafo de auditoría (audit/graph.py):
veredicto de cada acuerdo con sus citas, acuerdos para revisión humana, obligaciones de la lista
curada no cubiertas y descarga del informe en Markdown y JSON.

Pestaña de contratos: lo mismo con un contrato de encargo del tratamiento (perfil contrato, art. 28
RGPD): veredicto de cada cláusula (también contrario, con qué contradice) y una tabla con cada
obligación del art. 28.3, la cláusula que la trata y su veredicto. Su grafo se crea al usarla.
"""
import json

import streamlit as st

from asistente_rgpd_ia.audit.graph import auditar, crear_grafo
from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA, PERFIL_CONTRATO
from asistente_rgpd_ia.audit.report import ETIQUETA_ESTADO, FORMAS, contar, filas_obligaciones, rotulo_punto
from asistente_rgpd_ia.chain import crear_cadena
from asistente_rgpd_ia.citations import referencia
from asistente_rgpd_ia.cola import turno_documento
from asistente_rgpd_ia.config import (
    ENABLE_WEB_FALLBACK,
    GENERATION_MODEL,
    NOMBRES_NORMA,
    QUERY_MODEL,
    RAIZ,
    WEB_FALLBACK_DOMAINS,
)
from asistente_rgpd_ia.documentos import EXTENSIONES, DocumentoNoLegible, texto_de_documento
from asistente_rgpd_ia.ingest import texto_normativo
from asistente_rgpd_ia.presentacion import etiqueta_confianza, motivo_legible, resaltar, versiones_corpus
from asistente_rgpd_ia.retrieval import describir_configuracion
from asistente_rgpd_ia.web_fallback import consultar_con_respaldo

AVISO_LEGAL = ("⚖️ **Herramienta de apoyo: no sustituye al asesoramiento jurídico profesional.** "
               "Las respuestas se limitan al texto del RGPD, la LOPDGDD y el Reglamento de IA.")
EJEMPLOS = [
    "¿En cuánto tiempo hay que notificar una brecha de seguridad a la autoridad de control?",
    "¿Cuándo es obligatorio designar un delegado de protección de datos?",
    "¿Puede un proveedor considerar que su sistema del anexo III no es de alto riesgo?",
    "¿Qué plazo tiene un inquilino para devolver la fianza del alquiler?",
]
ACTA_EJEMPLO = RAIZ / "eval" / "actas" / "acta_01_proveedores.md"
CONTRATO_EJEMPLO = RAIZ / "eval" / "contratos" / "contrato_02_crm.md"
NOMBRE_DESCARGA = {"acta": "informe_auditoria", "contrato": "informe_contrato"}

st.set_page_config(page_title="Asistente RGPD + IA", page_icon="🛡️", layout="wide")


# La cadena (con el cross-encoder y Chroma) se construye una vez y se reutiliza entre recargas.
@st.cache_resource(show_spinner=False)
def obtener_cadena():
    return crear_cadena()


def lanzar_ejemplo(pregunta):
    st.session_state.pregunta_pendiente = pregunta


# --- Pintado de un resultado -----------------------------------------------------------------------

def pintar_resultado(resultado):
    """Contenido de un mensaje del asistente: respuesta normal, abstención o error."""
    if resultado.error:
        st.error(resultado.error, icon="❌")
        return

    if resultado.abstencion:
        with st.container(border=True):
            st.markdown(f"### 🚫 {resultado.respuesta}")
            st.markdown(motivo_legible(resultado.motivo_abstencion))
            st.caption("Prueba a reformular la pregunta o consulta directamente las fuentes oficiales "
                       "(EUR-Lex, BOE, AEPD).")
    else:
        st.markdown(resultado.respuesta)
        texto, color, explicacion = etiqueta_confianza(resultado.confianza)
        st.badge(texto, color=color, icon=":material/verified:", help=explicacion)

        st.markdown("**Citas verificadas en el texto de la norma:**")
        for cita in resultado.citas_validas:
            enlace = f"[{cita.referencia}]({cita.url})" if cita.url else cita.referencia
            complementaria = (" · _complementaria (explicativa, no es base legal)_"
                              if cita.tipo in ("considerando", "preambulo") else "")
            st.markdown(f"- {enlace}{complementaria}\n\n  > {cita.cita.texto_literal}")

    if resultado.citas_descartadas:
        n = len(resultado.citas_descartadas)
        titulo = f"⚠️ {n} cita no superó la validación" if n == 1 else f"⚠️ {n} citas no superaron la validación"
        with st.expander(titulo):
            st.caption("Se descartan porque el texto no aparece literalmente en el fragmento indicado o no "
                       "coincide con su artículo. No respaldan la respuesta.")
            for descartada in resultado.citas_descartadas:
                c = descartada.cita
                st.markdown(f"- **{NOMBRES_NORMA[c.norma]}, {c.articulo} {c.apartado}** (fragmento "
                            f"{c.fragmento}): {descartada.motivo}\n\n  > {c.texto_literal}")

    if resultado.web:
        pintar_web(resultado.web)


def pintar_web(web):
    """Bloque aparte con los resultados de la web oficial (regla de diseño 5): sin texto generado."""
    with st.container(border=True):
        st.markdown("##### 🌐 Fuente web oficial (no verificada contra el corpus)")
        st.caption(web.motivo)
        if web.error:
            st.warning(web.error, icon="⚠️")
        elif not web.resultados:
            st.caption("No se encontraron resultados en los dominios oficiales.")
        for r in web.resultados:
            st.markdown(f"**[{r.titulo}]({r.url})** · `{r.dominio}`\n\n{r.extracto}")
        st.caption("Estos resultados no se han comprobado contra el texto de las normas del corpus. "
                   "Consulta la fuente para confirmarlos.")


def pintar_fragmentos(resultado):
    """Panel con los fragmentos que recibió el modelo; los citados, primero y con el texto resaltado."""
    tramos = {}
    for cita in resultado.citas_validas:
        tramos.setdefault(cita.cita.fragmento, []).append((cita.inicio, cita.fin))

    numerados = list(enumerate(resultado.docs, 1))
    numerados.sort(key=lambda par: par[0] not in tramos)  # citados primero, manteniendo su orden
    for numero, doc in numerados:
        citado = numero in tramos
        explicativo = doc.metadata.get("tipo") in ("considerando", "preambulo")
        etiqueta = f"{'✔ ' if citado else ''}Fragmento {numero} — {referencia(doc.metadata)}"
        if explicativo:
            etiqueta += " · explicativo"
        with st.expander(etiqueta, expanded=citado):
            st.caption(doc.page_content.split("\n", 1)[0])
            if explicativo:
                st.caption("Considerando o preámbulo: explica la norma, pero no es base legal.")
            st.html(f"<div style='font-size:0.9rem;line-height:1.5'>"
                    f"{resaltar(texto_normativo(doc), tramos.get(numero, []))}</div>")
            if doc.metadata.get("url"):
                st.markdown(f"[Ver en la fuente oficial]({doc.metadata['url']})")


# --- Auditoría de actas ----------------------------------------------------------------------------

@st.cache_resource(show_spinner=False)
def obtener_grafo():
    return crear_grafo()


def cargar_acta_ejemplo():
    st.session_state.acta_texto = ACTA_EJEMPLO.read_text(encoding="utf-8")


@st.cache_resource(show_spinner=False)
def obtener_grafo_contrato():
    return crear_grafo(perfil=PERFIL_CONTRATO)


def revisar_por_turno(texto, obtener):
    """Revisa un documento cuando le toca (uno a la vez entre todos los usuarios), con aviso si espera."""
    aviso = st.empty()
    with turno_documento(lambda: aviso.info("Hay otro documento en revisión. El tuyo empezará en cuanto termine; "
                                            "no cierres esta página.", icon="⏳")):
        aviso.empty()
        return auditar(texto, obtener())


def cargar_contrato_ejemplo():
    st.session_state.contrato_texto = CONTRATO_EJEMPLO.read_text(encoding="utf-8")


# Estado de cada pestaña de documento: (texto pegado, informe, selector de ficheros).
PESTANAS = {"acta": ("acta_texto", "auditoria", "acta_subida"),
            "contrato": ("contrato_texto", "revision_contrato", "contrato_subido")}


def clave_subida(documento):
    """Clave del selector de ficheros. Streamlit no deja vaciarlo: al limpiar cambia de clave y sale vacío."""
    subida = PESTANAS[documento][2]
    return f"{subida}_{st.session_state.get(f'{subida}_n', 0)}"


def leer_subido(subido, alternativo):
    """Texto del fichero subido (.md, .txt o .pdf) o, si no hay fichero, el texto pegado.

    Si el PDF no tiene texto seleccionable avisa y devuelve "" (el botón de revisar queda desactivado).
    """
    if not subido:
        return alternativo
    try:
        return texto_de_documento(subido.name, subido.getvalue())
    except DocumentoNoLegible as e:
        st.warning(str(e), icon="⚠️")
        return ""


def limpiar_documento(documento):
    """Vacía una pestaña de documento (texto, fichero subido e informe) sin tocar las demás ni el chat."""
    texto, informe, subida = PESTANAS[documento]
    st.session_state[texto] = ""
    st.session_state.pop(informe, None)
    st.session_state[f"{subida}_n"] = st.session_state.get(f"{subida}_n", 0) + 1


def pintar_informe(informe, markdown, perfil=PERFIL_ACTA):
    """Resumen, puntos (acuerdos o cláusulas) con su veredicto y citas, obligaciones y descargas."""
    r, punto = informe["resumen"], perfil.punto
    genero = "f" if perfil.femenino else "m"
    metricas = [(e, FORMAS[e][genero][1].capitalize()) for e in perfil.estados]
    for columna, (clave, titulo) in zip(st.columns(len(metricas) + 1),
                                        metricas + [("revision_humana", "Revisión humana")], strict=True):
        columna.metric(titulo, r[clave])
    resumen = (f"{contar(r[perfil.clave_puntos], punto, punto + 's')} · obligaciones de la lista curada: "
               f"{contar(r['obligaciones_no_cubierta'], 'no cubierta', 'no cubiertas')}, "
               f"{contar(r['obligaciones_cubierta'], 'cubierta', 'cubiertas')}")
    if any(o["ambito"] == "ia" for o in informe["obligaciones"]):
        resumen += f", {contar(r['obligaciones_no_aplica'], 'no aplica', 'no aplican')}"
    st.caption(resumen + ".")

    st.markdown(f"#### {punto.capitalize()}s")
    for f in informe[perfil.clave_puntos]:
        etiqueta = ETIQUETA_ESTADO[None if f["revision_humana"] else f["estado"]]
        with st.expander(f"{rotulo_punto(f)} — {etiqueta}", expanded=f["revision_humana"]):
            if f.get("titulo"):
                st.caption(f["texto"].replace("\n", "  \n"))
            if f["revision_humana"]:
                st.warning(f["motivo_revision"], icon="👤")
            if f["explicacion"]:
                st.markdown(f["explicacion"])
            if f["que_falta"]:
                st.markdown("**Qué falta:**\n" + "\n".join(f"- {q}" for q in f["que_falta"]))
            if f.get("que_contradice"):
                st.markdown(f"**Qué contradice:** {f['que_contradice']}")
            for c in f["citas"]:
                enlace = f"[{c['referencia']}]({c['url']})" if c["url"] else c["referencia"]
                complementaria = " · _complementaria_" if c["tipo"] in ("considerando", "preambulo") else ""
                st.markdown(f"{enlace}{complementaria}\n\n> {c['texto_literal']}")
            if f["citas_descartadas"]:
                st.caption(f"{len(f['citas_descartadas'])} cita(s) descartada(s): "
                           + "; ".join(c["motivo"] for c in f["citas_descartadas"]))

    if perfil.documento == "contrato":
        st.markdown("#### Contenido obligatorio del contrato (art. 28.3 RGPD)")
        filas = [f"| {f['obligacion']} | {f['referencias']} | {f['punto'] or '❌ No cubierta'} | "
                 f"{f['veredicto'] or '—'} |" for f in filas_obligaciones(informe, perfil)]
        st.markdown("| Obligación | Referencias | Cláusula que la trata | Veredicto de esa cláusula |\n"
                    "|---|---|---|---|\n" + "\n".join(filas))
        descargas(informe, markdown, perfil)
        return

    st.markdown("#### Obligaciones de la lista curada")
    grupos = {e: [o for o in informe["obligaciones"] if o["estado"] == e]
              for e in ("no_cubierta", "cubierta", "no_aplica")}
    col_no, col_si = st.columns(2)
    with col_no:
        st.markdown(f"**❌ No cubiertas ({len(grupos['no_cubierta'])})**")
        for o in grupos["no_cubierta"]:
            st.markdown(f"- **{o['descripcion']}** ({', '.join(o['referencias'])})")
    with col_si:
        st.markdown(f"**✔️ Cubiertas ({len(grupos['cubierta'])})**")
        for o in grupos["cubierta"]:
            st.markdown(f"- {o['descripcion']} → acuerdo {o['acuerdo_id']}")
        if grupos["no_aplica"]:
            st.caption("No aplican: " + " · ".join(o["descripcion"] for o in grupos["no_aplica"]))
    descargas(informe, markdown, perfil)


def descargas(informe, markdown, perfil):
    nombre = NOMBRE_DESCARGA[perfil.documento]
    col_md, col_json = st.columns(2)
    col_md.download_button("⬇️ Descargar informe (Markdown)", markdown, file_name=f"{nombre}.md",
                           mime="text/markdown", width="stretch", key=f"descarga_md_{perfil.documento}")
    col_json.download_button("⬇️ Descargar informe (JSON)", json.dumps(informe, ensure_ascii=False, indent=2),
                             file_name=f"{nombre}.json", mime="application/json", width="stretch",
                             key=f"descarga_json_{perfil.documento}")


# --- Página ----------------------------------------------------------------------------------------

st.title("🛡️ Asistente RGPD + Reglamento de IA")
st.info(AVISO_LEGAL)

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.header("📋 Información del sistema")
    st.markdown("**🔍 Recuperación**")
    st.caption(describir_configuracion())
    st.markdown("**🤖 Modelos**")
    st.caption(f"Consultas: {QUERY_MODEL} · Respuestas: {GENERATION_MODEL}")
    st.markdown("**📚 Corpus**")
    versiones = {}
    for norma, archivo, version, _fecha in versiones_corpus():
        uso = "considerandos" if "original" in archivo else "texto"
        versiones.setdefault(norma, []).append(f"{uso} {version}")
    for norma, partes in versiones.items():
        st.caption(f"**{NOMBRES_NORMA.get(norma, norma)}**: {' · '.join(partes)}")
    st.divider()
    st.markdown("**💡 Preguntas de ejemplo**")
    for i, ejemplo in enumerate(EJEMPLOS):
        st.button(ejemplo, key=f"ejemplo_{i}", on_click=lanzar_ejemplo, args=(ejemplo,), width="stretch")
    st.divider()
    st.toggle("🌐 Respaldo web (fuentes oficiales)", key="usar_web", value=ENABLE_WEB_FALLBACK,
              help="Si no consta en el corpus, o la pregunta trata de fechas de aplicación o del estado de la "
                   "norma, busca en " + ", ".join(WEB_FALLBACK_DOMAINS) + ". Se muestra aparte y sin verificar.")
    st.divider()
    if st.button("🗑️ Limpiar chat", width="stretch", help="Vacía la conversación de la pestaña Preguntas. Las "
                 "pestañas de actas y de contratos tienen su propio botón «Limpiar»."):
        st.session_state.messages = []
        st.rerun()
    st.caption("No sustituye al asesoramiento jurídico profesional.")

with st.spinner("Cargando modelos (la primera vez tarda unos segundos)..."):
    cadena = obtener_cadena()

tab_preguntas, tab_auditoria, tab_contratos = st.tabs(["💬 Preguntas", "📝 Auditoría de actas",
                                                      "📑 Revisión de contratos"])

with tab_preguntas:
    col_chat, col_fuentes = st.columns([3, 2])

    with col_chat:
        if not st.session_state.messages:
            st.caption("Escribe una pregunta abajo o elige un ejemplo en la barra lateral.")
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                if message["role"] == "user":
                    st.markdown(message["content"])
                else:
                    pintar_resultado(message["resultado"])
        # Dentro de la pestaña (y no fijado al pie de la página) para que no aparezca en la auditoría.
        pregunta = st.chat_input("Pregunta sobre RGPD, LOPDGDD o el Reglamento de IA...")

    with col_fuentes:
        st.markdown("### 📄 Fragmentos usados")
        ultimo = st.session_state.messages[-1] if st.session_state.messages else None
        if ultimo and ultimo["role"] == "assistant" and ultimo["resultado"].docs:
            pintar_fragmentos(ultimo["resultado"])
        else:
            st.caption("Aquí aparecerán los fragmentos de la norma que recibió el modelo.")

with tab_auditoria:
    st.markdown("Pega o sube un acta de reunión. Cada acuerdo se revisa contra la normativa con un veredicto "
                "cerrado y citas verificadas, y se comprueba qué obligaciones de la lista curada no se han tratado.")
    st.button("📄 Cargar el acta de ejemplo", on_click=cargar_acta_ejemplo)
    subido = st.file_uploader("Sube el acta (.md, .txt o .pdf con texto)", type=list(EXTENSIONES),
                              key=clave_subida("acta"))
    st.text_area("…o pega aquí el texto del acta", key="acta_texto", height=220)
    acta = leer_subido(subido, st.session_state.get("acta_texto", ""))

    col_auditar, col_limpiar_acta, _ = st.columns([2, 1, 5])
    col_limpiar_acta.button("🗑️ Limpiar", key="limpiar_acta", on_click=limpiar_documento, args=("acta",),
                            disabled=not (acta.strip() or "auditoria" in st.session_state), width="stretch")
    if col_auditar.button("🔎 Auditar el acta", type="primary", disabled=not acta.strip(), width="stretch"):
        with st.spinner("Auditando: extracción de acuerdos, revisión de cada uno y comprobación de la lista "
                        "curada (puede tardar un minuto)..."):
            try:
                resultado = revisar_por_turno(acta, obtener_grafo)
                st.session_state.auditoria = {"informe": resultado["informe"], "md": resultado["informe_md"]}
            except Exception as e:  # se muestra el error sin romper la app
                st.session_state.auditoria = {"error": f"Error al auditar el acta: {e}"}

    if "auditoria" in st.session_state:
        st.divider()
        if "error" in st.session_state.auditoria:
            st.error(st.session_state.auditoria["error"], icon="❌")
        else:
            pintar_informe(st.session_state.auditoria["informe"], st.session_state.auditoria["md"])

with tab_contratos:
    st.markdown("Pega o sube un contrato de encargo del tratamiento. Cada cláusula se revisa contra el art. 28 "
                "RGPD y el art. 33 LOPDGDD con un veredicto cerrado (también si es **contraria** a la norma) y citas "
                "verificadas, y se comprueba qué contenido obligatorio del art. 28.3 falta.")
    st.button("📄 Cargar el contrato de ejemplo", on_click=cargar_contrato_ejemplo)
    subido_contrato = st.file_uploader("Sube el contrato (.md, .txt o .pdf con texto)", type=list(EXTENSIONES),
                                       key=clave_subida("contrato"))
    st.text_area("…o pega aquí el texto del contrato", key="contrato_texto", height=220)
    contrato = leer_subido(subido_contrato, st.session_state.get("contrato_texto", ""))

    col_revisar, col_limpiar_contrato, _ = st.columns([2, 1, 5])
    col_limpiar_contrato.button("🗑️ Limpiar", key="limpiar_contrato", on_click=limpiar_documento, args=("contrato",),
                                disabled=not (contrato.strip() or "revision_contrato" in st.session_state),
                                width="stretch")
    if col_revisar.button("📑 Revisar el contrato", type="primary", disabled=not contrato.strip(), width="stretch"):
        with st.spinner("Revisando: división en cláusulas, revisión de cada una y comprobación del contenido "
                        "obligatorio (puede tardar un par de minutos)..."):
            try:
                resultado = revisar_por_turno(contrato, obtener_grafo_contrato)
                st.session_state.revision_contrato = {"informe": resultado["informe"], "md": resultado["informe_md"]}
            except Exception as e:  # se muestra el error sin romper la app
                st.session_state.revision_contrato = {"error": f"Error al revisar el contrato: {e}"}

    if "revision_contrato" in st.session_state:
        st.divider()
        if "error" in st.session_state.revision_contrato:
            st.error(st.session_state.revision_contrato["error"], icon="❌")
        else:
            pintar_informe(st.session_state.revision_contrato["informe"], st.session_state.revision_contrato["md"],
                           PERFIL_CONTRATO)

pregunta = pregunta or st.session_state.pop("pregunta_pendiente", None)
if pregunta:
    st.session_state.messages.append({"role": "user", "content": pregunta})
    with st.spinner("🔍 Buscando en la normativa y verificando las citas..."):
        resultado = consultar_con_respaldo(cadena, pregunta, st.session_state.get("usar_web", False))
    st.session_state.messages.append({"role": "assistant", "content": resultado.respuesta, "resultado": resultado})
    st.rerun()
