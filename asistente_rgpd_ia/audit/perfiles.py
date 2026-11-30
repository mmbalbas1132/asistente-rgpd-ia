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

from asistente_rgpd_ia.config import CHECKLIST_CONTRATO_PATH, CHECKLIST_PATH
from asistente_rgpd_ia.prompts import (
    CHECKLIST_CONTRATO_TEMPLATE,
    CHECKLIST_TEMPLATE,
    EXTRACCION_CLAUSULAS_TEMPLATE,
    EXTRACCION_TEMPLATE,
    VEREDICTO_CLAUSULA_TEMPLATE,
    VEREDICTO_TEMPLATE,
)
from asistente_rgpd_ia.schemas import (
    Acuerdo,
    Clausula,
    ComprobacionChecklist,
    ComprobacionChecklistContrato,
    ListaAcuerdos,
    ListaClausulas,
    VeredictoClausulaPropuesto,
    VeredictoPropuesto,
)


@dataclass(frozen=True)
class PerfilAuditoria:
    documento: str                                   # "acta"
    punto: str                                       # "acuerdo" (rótulo del informe)
    femenino: bool                                   # concordancia de los rótulos ("incompletas")
    clave_puntos: str                                # clave en el informe JSON: "acuerdos"
    titulo_informe: str                              # "Informe de auditoría del acta"
    segmentar: Callable[[str], list | None]          # puntos ya escritos en el documento, o None
    plantilla_extraccion: str                        # variable: {documento}
    plantilla_veredicto: str                         # variables: {punto} y {context}
    plantilla_checklist: str                         # variables: {puntos} y {obligaciones}
    esquema_extraccion: type[BaseModel]
    esquema_veredicto: type[BaseModel]
    esquema_checklist: type[BaseModel]
    consulta: str                                    # consulta al retriever; variable: {texto}
    ruta_checklist: Path
    estados: tuple[str, ...]                         # los del Literal de esquema_veredicto, en orden
    estados_con_cita: tuple[str, ...]                # exigen cita válida del articulado o de los anexos

    @property
    def campo_id(self):
        """Clave del punto que cubre cada obligación: "acuerdo_id", "clausula_id"."""
        return f"{self.clave_puntos.removesuffix('s')}_id"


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
    femenino=False,
    clave_puntos="acuerdos",
    titulo_informe="Informe de auditoría del acta",
    segmentar=acuerdos_numerados,
    plantilla_extraccion=EXTRACCION_TEMPLATE,
    plantilla_veredicto=VEREDICTO_TEMPLATE,
    plantilla_checklist=CHECKLIST_TEMPLATE,
    esquema_extraccion=ListaAcuerdos,
    esquema_veredicto=VeredictoPropuesto,
    esquema_checklist=ComprobacionChecklist,
    consulta="Obligaciones del RGPD, la LOPDGDD o el Reglamento de IA relacionadas con: {texto}",
    ruta_checklist=CHECKLIST_PATH,
    estados=("conforme", "incompleto", "no_accionable", "fuera_de_alcance"),
    estados_con_cita=("conforme", "incompleto"),
)


# --- Contratos de encargo del tratamiento (art. 28 RGPD) -------------------------------------------

# Ordinales en femenino ("cláusula primera"): el expositivo suele ir en masculino ("PRIMERO.- Que...").
_ORDINAL = (r"(?:(?:d[eé]cima|vig[eé]sima)[\s-]*)?(?:primera|segunda|tercera|cuarta|quinta|sexta|s[eé]ptima|octava|"
            r"novena)|und[eé]cima|duod[eé]cima|d[eé]cima|vig[eé]sima")
ENCABEZADOS = {  # tipo de encabezado -> patrón sobre la línea sin marcas de Markdown
    "ordinal": re.compile(rf"^(?:{_ORDINAL})\s*(?:[.:\-–—]|$)", re.IGNORECASE),
    "clausula": re.compile(rf"^cl[aá]usula\s+(?:\d+|{_ORDINAL})\b", re.IGNORECASE),
    "numero": re.compile(r"^\d+[.)]\s+\S"),
    "subapartado": re.compile(r"^\d+\.\d+\.?\s+\S"),
    "anexo": re.compile(r"^anexo\b", re.IGNORECASE),
}
PATRON_FIRMAS = re.compile(r"^(?:y\s+)?(?:en prueba de conformidad|para que así conste)|^(?:firmado|fdo\.)",
                           re.IGNORECASE)


def _sin_marcas(linea):
    """Línea sin almohadillas de título ni negritas de Markdown: "## **PRIMERA.- Objeto**" -> "PRIMERA.- Objeto"."""
    return re.sub(r"\*\*|__", "", linea).strip().lstrip("#").strip()


def _tipo_encabezado(linea, estilo):
    """Tipo de encabezado de la línea, o None. Las listas "1." solo son cláusulas si el contrato numera así."""
    for tipo, patron in ENCABEZADOS.items():
        if patron.match(linea):
            if tipo in ("ordinal", "clausula", "numero") and estilo not in (None, tipo):
                return None  # p. ej. una lista "1., 2." dentro de la cláusula TERCERA
            return tipo
    return None


def clausulas_numeradas(contrato):
    """Cláusulas de un contrato a partir de sus encabezados, sin reformular nada (D6).

    Reconoce ordinales ("PRIMERA.", "Segunda.-"), "Cláusula 3", numeración "3." o "3)" (también como
    títulos de Markdown) y anexos. El estilo lo fija el primer encabezado. Cada subapartado "3.1" es
    una cláusula aparte con el encabezado de su cláusula madre delante; la madre solo se evalúa si
    tiene texto propio además del encabezado. Lo anterior al primer encabezado (título, reunidos,
    exponen) y las firmas no son cláusulas. Devuelve None si no encuentra al menos dos.
    """
    estilo, madre, bloques = None, None, []  # bloque: [tipo, encabezado, madre, líneas]
    for linea in contrato.splitlines():
        limpia = _sin_marcas(linea)
        if bloques and PATRON_FIRMAS.match(limpia):
            break
        tipo = _tipo_encabezado(limpia, estilo)
        if (tipo == "subapartado" and madre is None) or (tipo == "anexo" and not bloques):
            tipo = None  # un anexo va después de las cláusulas (el título puede ser "Anexo de tratamiento...")
        if tipo is None:
            if bloques:
                bloques[-1][3].append(linea.rstrip())
            continue
        if tipo in ("ordinal", "clausula", "numero"):
            estilo = estilo or tipo
        if tipo == "subapartado":
            bloques.append([tipo, f"{madre} ({limpia.split()[0].rstrip('.')})", madre, [limpia]])
        else:
            madre = None if tipo == "anexo" else limpia
            bloques.append([tipo, limpia, None, [limpia]])

    clausulas = []
    for i, (tipo, encabezado, madre_bloque, lineas) in enumerate(bloques):
        siguiente_es_hijo = i + 1 < len(bloques) and bloques[i + 1][0] == "subapartado"
        if siguiente_es_hijo and tipo != "subapartado" and not any(linea.strip() for linea in lineas[1:]):
            continue  # encabezado de una cláusula que solo agrupa subapartados
        texto = "\n".join(lineas).strip()
        if madre_bloque:
            texto = f"{madre_bloque}\n{texto}"
        clausulas.append(Clausula(id=len(clausulas) + 1, titulo=encabezado, texto=texto))
    return clausulas if len(clausulas) >= 2 else None


PERFIL_CONTRATO = PerfilAuditoria(
    documento="contrato",
    punto="cláusula",
    femenino=True,
    clave_puntos="clausulas",
    titulo_informe="Informe de revisión del contrato de encargo (art. 28 RGPD)",
    segmentar=clausulas_numeradas,
    plantilla_extraccion=EXTRACCION_CLAUSULAS_TEMPLATE,
    plantilla_veredicto=VEREDICTO_CLAUSULA_TEMPLATE,
    plantilla_checklist=CHECKLIST_CONTRATO_TEMPLATE,
    esquema_extraccion=ListaClausulas,
    esquema_veredicto=VeredictoClausulaPropuesto,
    esquema_checklist=ComprobacionChecklistContrato,
    consulta="Obligaciones del encargado del tratamiento (art. 28 RGPD, art. 33 LOPDGDD) relacionadas con: {texto}",
    ruta_checklist=CHECKLIST_CONTRATO_PATH,
    estados=("conforme", "incompleto", "contrario", "no_accionable", "fuera_de_alcance"),
    estados_con_cita=("conforme", "incompleto", "contrario"),
)
