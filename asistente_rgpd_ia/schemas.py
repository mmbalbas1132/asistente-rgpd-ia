"""Modelos de salida estructurada y del resultado validado.

- Cita y Respuesta: lo que devuelve el modelo (with_structured_output). Las descripciones de cada
  campo forman parte del esquema que recibe el modelo, así que son instrucciones.
- CitaValidada, CitaDescartada y ResultadoConsulta: lo que devuelve la cadena después de validar
  las citas en código (citations.py). Nunca los genera el modelo.

Modo auditoría (Fase 7):
- Acuerdo / ListaAcuerdos: extracción de los acuerdos de un acta.
- VeredictoPropuesto: lo que propone el modelo para un acuerdo (estado cerrado + citas).
- Veredicto: resultado tras aplicar la regla de diseño 3 en código (audit/graph.py).
- EstadoObligacion / ComprobacionChecklist: cobertura de cada obligación de la lista curada.

Perfil contrato (revisión de contratos de encargado, art. 28 RGPD):
- Clausula / ListaClausulas: cláusulas del contrato.
- VeredictoClausulaPropuesto: como VeredictoPropuesto, con el estado contrario y que_contradice.
- EstadoObligacionContrato / ComprobacionChecklistContrato: cobertura de la checklist del art. 28.3
  (todas aplican siempre: no hay no_aplica).
"""
from dataclasses import dataclass, field
from typing import Literal

from langchain_core.documents import Document
from pydantic import BaseModel, Field

Norma = Literal["RGPD", "LOPDGDD", "RIA"]
Confianza = Literal["alta", "media", "baja"]


class Cita(BaseModel):
    """Cita literal de un fragmento normativo."""

    fragmento: int = Field(description="Número del [Fragmento N] del que se copia el texto.")
    norma: Norma = Field(description="Norma del fragmento: RGPD, LOPDGDD o RIA (Reglamento de IA).")
    articulo: str = Field(description='Artículo tal como aparece en el encabezado del fragmento: "33", '
                                      '"4a", "Disposición adicional séptima", "Anexo III" o "Considerando 85".')
    apartado: str = Field(description='Apartado o punto citado ("1", "1 bis"); cadena vacía si no tiene.')
    texto_literal: str = Field(description="Texto copiado EXACTAMENTE del cuerpo del fragmento (no del "
                                           "encabezado): un trozo continuo, sin puntos suspensivos ni cambios.")


class Respuesta(BaseModel):
    """Respuesta del modelo a una pregunta, basada solo en los fragmentos."""

    respuesta: str = Field(description="Respuesta clara y directa, basada únicamente en los fragmentos. Sin "
                                       "citas textuales ni lista de fuentes: esas van solo en el campo citas.")
    encontrado: bool = Field(description="false si los fragmentos no contienen la respuesta.")
    confianza: Confianza = Field(description="alta: los fragmentos responden de forma directa y completa; "
                                             "media: responden en parte o requieren interpretación; "
                                             "baja: el respaldo es indirecto.")
    citas: list[Cita] = Field(description="Citas literales que respaldan la respuesta.")


@dataclass
class CitaValidada:
    cita: Cita
    referencia: str      # "art. 33.1 RGPD"
    tipo: str            # articulado | considerando | preambulo | anexo
    url: str
    inicio: int          # posición del texto citado dentro del cuerpo del fragmento (para resaltarlo)
    fin: int
    metadata: dict = field(default_factory=dict)  # metadatos del fragmento citado (norma, artículo, apartado...)


@dataclass
class CitaDescartada:
    cita: Cita
    motivo: str


@dataclass
class ResultadoWeb:
    titulo: str
    url: str
    dominio: str
    extracto: str


@dataclass
class RespaldoWeb:
    """Resultados de la web oficial (Tavily). Van SIEMPRE aparte de las citas del corpus (regla 5)."""
    motivo: str
    resultados: list[ResultadoWeb] = field(default_factory=list)
    error: str = ""


@dataclass
class ResultadoConsulta:
    respuesta: str
    abstencion: bool
    confianza: Confianza | None
    citas_validas: list[CitaValidada] = field(default_factory=list)
    citas_descartadas: list[CitaDescartada] = field(default_factory=list)
    docs: list[Document] = field(default_factory=list)
    motivo_abstencion: str = ""
    error: str = ""
    web: RespaldoWeb | None = None  # respaldo web opcional (Fase 9), nunca mezclado con las citas


# --- Modo auditoría (Fase 7) -----------------------------------------------------------------------

Estado = Literal["conforme", "incompleto", "no_accionable", "fuera_de_alcance"]
EstadoCobertura = Literal["cubierta", "no_cubierta", "no_aplica"]


class Acuerdo(BaseModel):
    """Un acuerdo o próximo paso de un acta."""

    id: int = Field(description="Número del acuerdo, empezando por 1, en el orden del acta.")
    texto: str = Field(description="Texto del acuerdo tal como aparece en el acta, sin reformularlo.")
    responsable: str | None = Field(description="Persona o área responsable, si el acta la indica; si no, null.")
    plazo: str | None = Field(description="Plazo o fecha, si el acta lo indica; si no, null.")


class ListaAcuerdos(BaseModel):
    acuerdos: list[Acuerdo] = Field(description="Acuerdos y próximos pasos del acta; lista vacía si no hay.")


class VeredictoPropuesto(BaseModel):
    """Veredicto que propone el modelo para un acuerdo, basado solo en los fragmentos."""

    estado: Estado = Field(description="conforme: cumple la obligación aplicable; incompleto: va en la dirección "
                                       "correcta pero le falta algo que exige la norma; no_accionable: demasiado vago "
                                       "para ejecutarlo o verificarlo; fuera_de_alcance: no tiene que ver con el RGPD, "
                                       "la LOPDGDD ni el Reglamento de IA.")
    explicacion: str = Field(description="Justificación breve del estado, basada en los fragmentos.")
    que_falta: list[str] = Field(description="Si es incompleto: cada cosa que exige la norma y el acuerdo no recoge. "
                                             "Lista vacía en los demás estados.")
    citas: list[Cita] = Field(description="Citas literales que respaldan el veredicto (obligatorias en conforme e "
                                          "incompleto).")


@dataclass
class Veredicto:
    acuerdo: Acuerdo
    estado: Estado | None            # None si va a revisión humana
    estado_propuesto: Estado | None  # lo que propuso el modelo (None si la revisión falló)
    explicacion: str
    que_falta: list[str] = field(default_factory=list)
    citas_validas: list[CitaValidada] = field(default_factory=list)
    citas_descartadas: list[CitaDescartada] = field(default_factory=list)
    revision_humana: bool = False
    motivo_revision: str = ""
    docs: list[Document] = field(default_factory=list)
    que_contradice: str = ""         # solo en el perfil contrato


class EstadoObligacion(BaseModel):
    obligacion_id: str = Field(description="id de la obligación en la lista curada.")
    estado: EstadoCobertura = Field(description="cubierta: algún acuerdo la trata; no_cubierta: ningún acuerdo la "
                                                "trata; no_aplica: solo para obligaciones de ámbito ia cuando el acta "
                                                "no trata sistemas de IA.")
    acuerdo_id: int | None = Field(description="id del acuerdo que la cubre (obligatorio si está cubierta).")
    justificacion: str = Field(description="Justificación breve.")


class ComprobacionChecklist(BaseModel):
    obligaciones: list[EstadoObligacion] = Field(description="Una entrada por cada obligación de la lista.")


# --- Perfil contrato (art. 28 RGPD) ----------------------------------------------------------------

EstadoContrato = Literal["conforme", "incompleto", "contrario", "no_accionable", "fuera_de_alcance"]


class Clausula(BaseModel):
    """Una cláusula (o un subapartado numerado) de un contrato de encargo del tratamiento."""

    id: int = Field(description="Número de orden de la cláusula, empezando por 1.")
    titulo: str = Field(description="Encabezado de la cláusula tal como aparece (p. ej. \"TERCERA. Subencargados\"); "
                                    "cadena vacía si no tiene.")
    texto: str = Field(description="Texto completo de la cláusula, encabezado incluido, copiado sin reformularlo.")


class ListaClausulas(BaseModel):
    clausulas: list[Clausula] = Field(description="Cláusulas del contrato en orden; lista vacía si no hay.")


class VeredictoClausulaPropuesto(BaseModel):
    """Veredicto que propone el modelo para una cláusula, basado solo en los fragmentos."""

    estado: EstadoContrato = Field(
        description="conforme: cumple lo que exige la norma sobre lo que regula; incompleto: va en la dirección "
                    "correcta pero le falta algo que exige la norma (el silencio nunca es contrario); contrario: "
                    "permite algo que la norma prohíbe, o excluye, limita o condiciona expresamente algo que la norma "
                    "exige (si una parte es contraria, la cláusula es contraria); no_accionable: demasiado genérica "
                    "para verificarla; fuera_de_alcance: no regula el tratamiento que hace el encargado por cuenta del "
                    "responsable (precio, jurisdicción, responsabilidad e indemnizaciones, obligaciones propias del "
                    "Reglamento de IA).")
    explicacion: str = Field(description="Justificación breve del estado, basada en los fragmentos.")
    que_falta: list[str] = Field(description="Si es incompleto: cada cosa que exige la norma y la cláusula no recoge. "
                                             "Lista vacía en los demás estados.")
    que_contradice: str = Field(description="Si es contrario: qué exige o prohíbe la norma y qué dice la cláusula en "
                                            "sentido opuesto. Cadena vacía en los demás estados.")
    citas: list[Cita] = Field(description="Citas literales que respaldan el veredicto (obligatorias en conforme, "
                                          "incompleto y contrario).")


class EstadoObligacionContrato(BaseModel):
    obligacion_id: str = Field(description="id de la obligación en la lista curada.")
    estado: Literal["cubierta", "no_cubierta"] = Field(
        description="cubierta: alguna cláusula trata esa obligación, aunque sea de forma incompleta o contraria; "
                    "no_cubierta: ninguna cláusula la trata.")
    clausula_id: int | None = Field(description="id de la cláusula que la trata (obligatorio si está cubierta).")
    justificacion: str = Field(description="Justificación breve.")


class ComprobacionChecklistContrato(BaseModel):
    obligaciones: list[EstadoObligacionContrato] = Field(description="Una entrada por cada obligación de la lista.")
