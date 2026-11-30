"""Grafo LangGraph de auditoría (reglas de diseño 3 y 4), común a todos los perfiles (audit/perfiles.py).

                     ┌─► revisar_acuerdo (1) ─┐
    extraer_acuerdos ├─► revisar_acuerdo (N) ─┼─► generar_informe
                     └─► comprobar_checklist ─┘

- extraer_acuerdos: si el documento ya trae los puntos escritos (perfil.segmentar; en un acta, la
  lista numerada de acuerdos), se usan tal cual; si no, se extraen con salida estructurada.
- revisar_acuerdo: uno por acuerdo, en paralelo (Send). Recupera fragmentos con el mismo retriever
  que el modo preguntas, el modelo propone un VeredictoPropuesto y aplicar_regla() decide en código.
- comprobar_checklist: en paralelo con las revisiones; el modelo marca cada obligación de la lista
  curada y normalizar_checklist() corrige lo que no respete la lista.
- generar_informe: informe en Markdown y JSON (audit/report.py).

El perfil (por defecto, PERFIL_ACTA) decide la segmentación, los prompts, los esquemas, la consulta al
retriever, la lista curada y qué estados exigen cita. El estado del grafo y el informe conservan los
nombres de las actas ("acta", "acuerdos").

Uso (desde la raíz del proyecto):
    python -m asistente_rgpd_ia.audit.graph eval/actas/acta_01_proveedores.md [--salida informe.md]
    python -m asistente_rgpd_ia.audit.graph contrato.md --perfil contrato
"""
import argparse
import json
import logging
import operator
from pathlib import Path
from typing import Annotated, TypedDict

import yaml
from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from asistente_rgpd_ia.audit.perfiles import (
    PERFIL_ACTA,
    PERFIL_CONTRATO,
    acuerdos_numerados,  # noqa: F401  (se reexporta: lo importan tests y eval)
)
from asistente_rgpd_ia.audit.report import construir_informe, informe_markdown
from asistente_rgpd_ia.chain import formatear_docs
from asistente_rgpd_ia.citations import TIPOS_BASE_LEGAL, validar_citas
from asistente_rgpd_ia.config import CHECKLIST_PATH, GENERATION_MODEL, QUERY_MODEL
from asistente_rgpd_ia.schemas import Acuerdo, Veredicto

load_dotenv()
logger = logging.getLogger(__name__)

ESTADOS_CON_CITA = PERFIL_ACTA.estados_con_cita


class EstadoAuditoria(TypedDict, total=False):
    acta: str
    acuerdos: list[Acuerdo]
    veredictos: Annotated[list[Veredicto], operator.add]  # cada revisión en paralelo añade el suyo
    obligaciones: list[dict]
    informe: dict
    informe_md: str


# --- Funciones puras (sin LLM) ---------------------------------------------------------------------

def cargar_checklist(ruta=CHECKLIST_PATH):
    return yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))["obligaciones"]


def aplicar_regla(acuerdo, propuesto, docs, estados_con_cita=ESTADOS_CON_CITA):
    """Regla de diseño 3: sin cita válida no hay veredicto conforme/incompleto.

    - los estados de estados_con_cita (en actas, conforme e incompleto) exigen al menos una cita válida
      de articulado o anexo;
    - incompleto exige decir qué falta;
    - contrario (solo perfil contrato) exige decir qué contradice;
    - no_accionable y fuera_de_alcance exigen una justificación (pueden ir sin cita).
    Si no se cumple, el acuerdo va a revisión humana (estado=None) en lugar de inventar un estado.
    """
    validas, descartadas = validar_citas(propuesto.citas, docs)
    que_falta = [q.strip() for q in propuesto.que_falta if q.strip()]
    que_contradice = getattr(propuesto, "que_contradice", "").strip()  # solo existe en el esquema del contrato

    motivo = ""
    if propuesto.estado in estados_con_cita and not any(c.tipo in TIPOS_BASE_LEGAL for c in validas):
        motivo = (f"El modelo propuso «{propuesto.estado}», pero ninguna cita del articulado o de los anexos "
                  f"superó la validación.")
    elif propuesto.estado == "incompleto" and not que_falta:
        motivo = "El modelo propuso «incompleto» sin indicar qué falta."
    elif propuesto.estado == "contrario" and not que_contradice:
        motivo = "El modelo propuso «contrario» sin indicar qué contradice."
    elif not propuesto.explicacion.strip():
        motivo = f"El modelo propuso «{propuesto.estado}» sin justificarlo."

    if motivo:
        logger.info("Acuerdo %s a revisión humana: %s", acuerdo.id, motivo)
    return Veredicto(
        acuerdo=acuerdo,
        estado=None if motivo else propuesto.estado,
        estado_propuesto=propuesto.estado,
        explicacion=propuesto.explicacion.strip(),
        que_falta=que_falta if propuesto.estado == "incompleto" else [],
        citas_validas=validas,
        citas_descartadas=descartadas,
        revision_humana=bool(motivo),
        motivo_revision=motivo,
        docs=list(docs),
        que_contradice=que_contradice if propuesto.estado == "contrario" else "",
    )


def normalizar_checklist(comprobacion, checklist, acuerdos, campo_id="acuerdo_id"):
    """Regla de diseño 4: una entrada por obligación de la lista curada, y coherente con ella.

    - Se ignoran ids que no están en la lista y duplicados; las que falten quedan no_cubierta.
    - cubierta exige un acuerdo que exista.
    - no_aplica solo vale para el ámbito ia (las del RGPD siempre aplican) y solo si el acta no trata
      IA (ver coherencia_ia).
    campo_id es el nombre del id del punto en la entrada del modelo y en el resultado ("acuerdo_id",
    "clausula_id"; ver PerfilAuditoria.campo_id).
    """
    ids_acuerdos = {a.id for a in acuerdos}
    propuestas = {}
    for entrada in comprobacion.obligaciones:
        if entrada.obligacion_id not in {o["id"] for o in checklist}:
            logger.warning("Obligación desconocida ignorada: %s", entrada.obligacion_id)
        else:
            propuestas.setdefault(entrada.obligacion_id, entrada)

    resultado = []
    for obligacion in checklist:
        entrada = propuestas.get(obligacion["id"])
        if entrada is None:
            estado, acuerdo_id = "no_cubierta", None
            justificacion = "El modelo no la evaluó; se marca como no cubierta."
        else:
            estado, acuerdo_id, justificacion = entrada.estado, getattr(entrada, campo_id), entrada.justificacion
        if estado == "cubierta" and acuerdo_id not in ids_acuerdos:
            estado, justificacion = "no_cubierta", f"{justificacion} (marcada como cubierta sin un acuerdo válido)"
        if estado == "no_aplica" and obligacion["ambito"] != "ia":
            estado, justificacion = "no_cubierta", f"{justificacion} (las obligaciones del RGPD siempre aplican)"
        resultado.append({**obligacion, "estado": estado,
                          campo_id: acuerdo_id if estado == "cubierta" else None,
                          "justificacion": justificacion})
    return coherencia_ia(resultado)


def coherencia_ia(obligaciones):
    """Si el acta trata IA (alguna obligación de IA está cubierta), ninguna de IA puede ser no_aplica.

    Es la definición de la lista curada: las obligaciones de ámbito ia "no aplican" solo cuando el acta
    no trata sistemas de IA. El modelo a veces las descarta aunque el acta sí los trate.
    """
    if not any(o["ambito"] == "ia" and o["estado"] == "cubierta" for o in obligaciones):
        return obligaciones
    resultado = []
    for o in obligaciones:
        if o["ambito"] == "ia" and o["estado"] == "no_aplica":
            logger.info("Obligación %s: no_aplica -> no_cubierta (el acta trata IA)", o["id"])
            o = {**o, "estado": "no_cubierta",
                 "justificacion": f"{o['justificacion']} (el acta trata sistemas de IA, así que sí aplica)"}
        resultado.append(o)
    return resultado


def extraer_acuerdos_de_texto(acta, extractor=None, perfil=PERFIL_ACTA):
    """Puntos de un documento: los ya escritos si los trae (perfil.segmentar); si no, extracción con el modelo."""
    acuerdos = perfil.segmentar(acta)
    if acuerdos is not None:
        return acuerdos
    cadena = (PromptTemplate.from_template(perfil.plantilla_extraccion)
              | (extractor or _llm(QUERY_MODEL, perfil.esquema_extraccion)))
    acuerdos = getattr(cadena.invoke({"documento": acta}), perfil.clave_puntos)  # ListaAcuerdos.acuerdos, ...
    return [a.model_copy(update={"id": i}) for i, a in enumerate(acuerdos, 1)]  # ids 1..N seguros


def describir_obligaciones(checklist):
    return "\n".join(f"{o['id']} | {o['descripcion']} | {', '.join(o['referencias'])} | {o['ambito']}"
                     for o in checklist)


def _recortar(texto, maximo):
    """Texto en una línea y, si pasa de maximo caracteres, cortado en una palabra completa con «…»."""
    texto = " ".join(texto.split())
    if len(texto) <= maximo:
        return texto
    return texto[:maximo].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def indice_documento(puntos, actual, maximo=150):
    """Índice de los demás puntos del documento, para que el revisor sepa qué se regula en otra parte.

    Una línea por punto: su encabezado (si lo tiene) y el principio de su texto. Solo el encabezado no
    basta: los subapartados comparten el de su cláusula madre ("3. Obligaciones del encargado (3.1)").
    """
    lineas = []
    for p in puntos:
        if p.id == actual.id:
            continue
        titulo = getattr(p, "titulo", "")
        cuerpo = " ".join(p.texto.split("\n")[1:]) if titulo else p.texto  # sin repetir el encabezado
        if titulo and cuerpo.strip():
            lineas.append(f"- {_recortar(titulo, 80)} — {_recortar(cuerpo, maximo)}")
        else:
            lineas.append(f"- {_recortar(titulo or f'{p.id}. {p.texto}', maximo)}")
    return "\n".join(lineas) or "(no hay más puntos)"


def describir_acuerdos(acuerdos):
    """Una línea por punto, aunque el texto tenga varias (cláusulas de un contrato)."""
    return "\n".join(f"{a.id}. {a.texto.replace('\n', ' ')}" for a in acuerdos) or "(ninguno)"


# --- Grafo -----------------------------------------------------------------------------------------

def _llm(modelo, esquema):
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=modelo, temperature=0).with_structured_output(esquema)


def crear_grafo(retriever=None, extractor=None, revisor=None, comprobador=None, checklist=None, perfil=PERFIL_ACTA):
    """Compila el grafo para un perfil. Los modelos y el retriever se pueden inyectar (dobles en los tests)."""
    if retriever is None:
        from asistente_rgpd_ia.retrieval import crear_retriever

        retriever = crear_retriever()
    plantilla_veredicto = PromptTemplate.from_template(perfil.plantilla_veredicto)
    usa_indice = "indice" in plantilla_veredicto.input_variables  # solo la plantilla del contrato
    revisar = plantilla_veredicto | (revisor or _llm(GENERATION_MODEL, perfil.esquema_veredicto))
    comprobar = (PromptTemplate.from_template(perfil.plantilla_checklist)
                 | (comprobador or _llm(GENERATION_MODEL, perfil.esquema_checklist)))
    checklist = checklist if checklist is not None else cargar_checklist(perfil.ruta_checklist)

    def extraer_acuerdos(estado):
        return {"acuerdos": extraer_acuerdos_de_texto(estado["acta"], extractor, perfil)}

    def repartir(estado):
        envios = [Send("revisar_acuerdo", {"acuerdo": a, "acuerdos": estado["acuerdos"]}) for a in estado["acuerdos"]]
        return envios + [Send("comprobar_checklist", {"acuerdos": estado["acuerdos"]})]

    def revisar_acuerdo(entrada):
        acuerdo = entrada["acuerdo"]
        consulta = perfil.consulta.format(texto=acuerdo.texto)
        try:
            docs = retriever.invoke(consulta)
            entrada_prompt = {"punto": acuerdo.texto, "context": formatear_docs(docs)}
            if usa_indice:
                entrada_prompt["indice"] = indice_documento(entrada["acuerdos"], acuerdo)
            propuesto = revisar.invoke(entrada_prompt)
            return {"veredictos": [aplicar_regla(acuerdo, propuesto, docs, perfil.estados_con_cita)]}
        except Exception as e:  # un acuerdo que falla no tumba la auditoría: va a revisión humana
            logger.exception("Error al revisar el acuerdo %s", acuerdo.id)
            return {"veredictos": [Veredicto(acuerdo=acuerdo, estado=None, estado_propuesto=None, explicacion="",
                                             revision_humana=True, motivo_revision=f"Error al revisarlo: {e}")]}

    def comprobar_checklist(entrada):
        acuerdos = entrada["acuerdos"]
        comprobacion = comprobar.invoke({"puntos": describir_acuerdos(acuerdos),
                                         "obligaciones": describir_obligaciones(checklist)})
        return {"obligaciones": normalizar_checklist(comprobacion, checklist, acuerdos, perfil.campo_id)}

    def generar_informe(estado):
        veredictos = sorted(estado.get("veredictos", []), key=lambda v: v.acuerdo.id)
        informe = construir_informe(estado["acuerdos"], veredictos, estado.get("obligaciones", []), perfil)
        return {"informe": informe, "informe_md": informe_markdown(informe, perfil)}

    grafo = StateGraph(EstadoAuditoria)
    grafo.add_node("extraer_acuerdos", extraer_acuerdos)
    grafo.add_node("revisar_acuerdo", revisar_acuerdo)
    grafo.add_node("comprobar_checklist", comprobar_checklist)
    grafo.add_node("generar_informe", generar_informe)
    grafo.add_edge(START, "extraer_acuerdos")
    grafo.add_conditional_edges("extraer_acuerdos", repartir, ["revisar_acuerdo", "comprobar_checklist"])
    grafo.add_edge("revisar_acuerdo", "generar_informe")
    grafo.add_edge("comprobar_checklist", "generar_informe")
    grafo.add_edge("generar_informe", END)
    return grafo.compile()


def auditar(acta, grafo=None):
    """Audita el texto de un documento y devuelve el estado final (acuerdos, veredictos, obligaciones, informe).

    Sin grafo, audita un acta; para otro perfil, crear_grafo(perfil=...).
    """
    return (grafo or crear_grafo()).invoke({"acta": acta})


if __name__ == "__main__":
    perfiles = {"acta": PERFIL_ACTA, "contrato": PERFIL_CONTRATO}
    parser = argparse.ArgumentParser(description="Audita un acta (RGPD, LOPDGDD y Reglamento de IA) o un contrato "
                                                 "de encargo del tratamiento (art. 28 RGPD).")
    parser.add_argument("acta", help="Fichero de texto o Markdown con el acta o el contrato")
    parser.add_argument("--perfil", choices=perfiles, default="acta", help="Tipo de documento (por defecto, acta)")
    parser.add_argument("--salida", help="Guarda el informe en Markdown (y el JSON junto a él)")
    args = parser.parse_args()

    resultado = auditar(Path(args.acta).read_text(encoding="utf-8"), crear_grafo(perfil=perfiles[args.perfil]))
    if args.salida:
        salida = Path(args.salida)
        salida.write_text(resultado["informe_md"], encoding="utf-8")
        salida.with_suffix(".json").write_text(json.dumps(resultado["informe"], ensure_ascii=False, indent=2),
                                               encoding="utf-8")
        print(f"Informe guardado en {salida} y {salida.with_suffix('.json')}")
    else:
        print(resultado["informe_md"])
