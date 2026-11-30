"""Perfiles de auditoría: qué cambia entre auditar un acta y otros tipos de documento.

El grafo (audit/graph.py) es el mismo para todos: documento → puntos → veredicto por punto + lista
curada de obligaciones → informe. Un perfil reúne lo que depende del tipo de documento: cómo se
segmenta, qué prompts y esquemas recibe el modelo (las descripciones de los campos también son
instrucciones), qué se busca en el corpus, qué lista curada se comprueba y qué estados exigen cita.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from asistente_rgpd_ia.config import CHECKLIST_PATH
from asistente_rgpd_ia.prompts import CHECKLIST_TEMPLATE, EXTRACCION_TEMPLATE, VEREDICTO_TEMPLATE
from asistente_rgpd_ia.schemas import Acuerdo, ComprobacionChecklist, ListaAcuerdos, VeredictoPropuesto


@dataclass(frozen=True)
class PerfilAuditoria:
    documento: str                                   # "acta"
    punto: str                                       # "acuerdo"
    segmentar: Callable[[str], list | None]          # puntos ya escritos en el documento, o None
    plantilla_extraccion: str                        # variable: {documento}
    plantilla_veredicto: str                         # variables: {punto} y {context}
    plantilla_checklist: str                         # variables: {puntos} y {obligaciones}
    esquema_extraccion: type[BaseModel]
    esquema_veredicto: type[BaseModel]
    esquema_checklist: type[BaseModel]
    consulta: str                                    # consulta al retriever; variable: {texto}
    ruta_checklist: Path
    estados_con_cita: tuple[str, ...]                # exigen cita válida del articulado o de los anexos


# --- Actas -----------------------------------------------------------------------------------------

PATRON_ACUERDO = re.compile(r"^\s*(\d+)[.)]\s+(.+?)\s*$")


def acuerdos_numerados(acta):
    """Si el acta trae una lista numerada después de una línea que menciona los acuerdos, la devuelve.

    Así no se reformulan acuerdos que ya están escritos. Devuelve None si no la encuentra.
    """
    lineas = acta.splitlines()
    inicio = next((i for i, linea in enumerate(lineas) if "acuerdo" in linea.lower()), None)
    if inicio is None:
        return None
    acuerdos = []
    for linea in lineas[inicio + 1:]:
        coincidencia = PATRON_ACUERDO.match(linea)
        if coincidencia:
            acuerdos.append(Acuerdo(id=len(acuerdos) + 1, texto=coincidencia.group(2), responsable=None, plazo=None))
        elif acuerdos and linea.strip():  # la lista ha terminado
            break
    return acuerdos if len(acuerdos) >= 2 else None


PERFIL_ACTA = PerfilAuditoria(
    documento="acta",
    punto="acuerdo",
    segmentar=acuerdos_numerados,
    plantilla_extraccion=EXTRACCION_TEMPLATE,
    plantilla_veredicto=VEREDICTO_TEMPLATE,
    plantilla_checklist=CHECKLIST_TEMPLATE,
    esquema_extraccion=ListaAcuerdos,
    esquema_veredicto=VeredictoPropuesto,
    esquema_checklist=ComprobacionChecklist,
    consulta="Obligaciones del RGPD, la LOPDGDD o el Reglamento de IA relacionadas con: {texto}",
    ruta_checklist=CHECKLIST_PATH,
    estados_con_cita=("conforme", "incompleto"),
)
