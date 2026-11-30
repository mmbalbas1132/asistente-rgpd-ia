"""Procesador de reuniones con LangGraph: transcripción (opcional) y extracción de acuerdos.

Origen: curso-langchain/Tema4/4.2_procesador_reuniones_langgraph_limpio.py

Es la fuente de las actas que se auditan. Cambios respecto al original:
- El selector gráfico de archivos (tkinter, falla en WSL sin entorno gráfico) se sustituye por un
  argumento de línea de comandos.
- Los modelos salen de config.py y el modelo se crea al usarlo, no al importar el módulo.
- La extracción de acuerdos usa salida estructurada (schemas.Acuerdo), la misma que el grafo de
  auditoría (audit/graph.py), en lugar de una lista separada por "|".
- Nombres en español.

Uso (desde la raíz del proyecto):
    python -m asistente_rgpd_ia.audit.procesador_reuniones reunion.mp4|notas.txt
"""
import argparse
import os
from functools import cache
from typing import TypedDict

import openai
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from asistente_rgpd_ia.config import QUERY_MODEL

load_dotenv()

EXTENSIONES_MEDIA = {".mp4", ".mov", ".m4a", ".mp3", ".wav", ".mkv", ".webm"}


@cache
def obtener_llm():
    """Crea el modelo la primera vez que se usa (no al importar: así el módulo se puede importar
    sin OPENAI_API_KEY, p. ej. en los tests o desde audit/graph.py)."""
    return ChatOpenAI(model=QUERY_MODEL, temperature=0.3)


class EstadoReunion(TypedDict):
    notas: str
    participantes: list[str]
    temas: list[str]
    acuerdos: list[str]
    minuta: str
    resumen: str


# ============= NODOS DEL GRAFO =============
# Cada nodo llama al modelo y devuelve solo la clave que rellena.

def extraer_participantes(estado: EstadoReunion) -> dict:
    """Extrae los participantes de la reunión."""
    prompt = f"""
    De las siguientes notas de reunión, extrae SOLO los nombres de los participantes.

    Notas: {estado['notas']}

    Responde ÚNICAMENTE con una lista de nombres separados por comas, sin explicaciones adicionales.
    Ejemplo: Juan García, María López, Carlos Ruiz
    """
    respuesta = obtener_llm().invoke(prompt)
    participantes = [p.strip() for p in respuesta.text.split(",") if p.strip()]
    print(f"✓ Participantes extraídos: {len(participantes)} personas")
    return {"participantes": participantes}


def identificar_temas(estado: EstadoReunion) -> dict:
    """Identifica los temas principales tratados."""
    prompt = f"""
    Identifica los 3-5 temas principales discutidos en esta reunión.

    Notas: {estado['notas']}

    Responde SOLO con los temas separados por punto y coma (;).
    Ejemplo: Arquitectura del sistema; Plazos de entrega; Asignación de tareas
    """
    respuesta = obtener_llm().invoke(prompt)
    temas = [t.strip() for t in respuesta.text.split(";") if t.strip()][:5]
    print(f"✓ Temas identificados: {len(temas)} temas")
    return {"temas": temas}


def extraer_acuerdos(estado: EstadoReunion) -> dict:
    """Extrae los acuerdos con salida estructurada (schemas.Acuerdo), igual que la auditoría."""
    from asistente_rgpd_ia.audit.graph import extraer_acuerdos_de_texto

    acuerdos = []
    for a in extraer_acuerdos_de_texto(estado["notas"]):
        detalles = ", ".join(x for x in (a.responsable and f"responsable: {a.responsable}",
                                         a.plazo and f"plazo: {a.plazo}") if x)
        acuerdos.append(f"{a.texto} ({detalles})" if detalles else a.texto)
    print(f"✓ Acuerdos extraídos: {len(acuerdos)}")
    return {"acuerdos": acuerdos}


def generar_minuta(estado: EstadoReunion) -> dict:
    """Genera una minuta formal de la reunión."""
    participantes = ", ".join(estado["participantes"]) or "No identificados"
    temas = "\n• ".join(estado["temas"]) or "No se identificaron temas"
    acuerdos = "\n• ".join(estado["acuerdos"]) or "No se definieron acciones específicas"

    prompt = f"""
    Genera una minuta formal y profesional basándote en la siguiente información:

    PARTICIPANTES: {participantes}

    TEMAS DISCUTIDOS:
    • {temas}

    ACUERDOS Y PRÓXIMOS PASOS:
    • {acuerdos}

    NOTAS ORIGINALES: {estado['notas']}

    Genera una minuta profesional de máximo 150 palabras que incluya:
    1. Encabezado con tipo de reunión
    2. Lista de asistentes
    3. Puntos principales discutidos
    4. Acuerdos y próximos pasos

    Usa un tono formal y estructura clara.
    """
    minuta = obtener_llm().invoke(prompt).text
    print(f"✓ Minuta generada: {len(minuta.split())} palabras")
    return {"minuta": minuta}


def crear_resumen(estado: EstadoReunion) -> dict:
    """Crea un resumen ejecutivo muy breve."""
    prompt = f"""
    Crea un resumen ejecutivo de MÁXIMO 2 líneas (30 palabras) que capture la esencia de esta reunión.

    Participantes: {', '.join(estado['participantes']) or 'No identificados'}
    Temas: {'; '.join(estado['temas']) or 'General'}
    Acuerdos: {' | '.join(estado['acuerdos']) or 'Ninguno'}
    Minuta: {estado['minuta']}

    El resumen debe ser conciso y directo al punto. Responde solo con el resumen.
    """
    resumen = obtener_llm().invoke(prompt).text
    print(f"✓ Resumen creado: {len(resumen.split())} palabras")
    return {"resumen": resumen}


# ============= CONSTRUCCIÓN DEL GRAFO =============

def crear_flujo():
    """Crea el grafo secuencial de LangGraph."""
    flujo = StateGraph(EstadoReunion)
    flujo.add_node("extraer_participantes", extraer_participantes)
    flujo.add_node("identificar_temas", identificar_temas)
    flujo.add_node("extraer_acuerdos", extraer_acuerdos)
    flujo.add_node("generar_minuta", generar_minuta)
    flujo.add_node("crear_resumen", crear_resumen)

    flujo.add_edge(START, "extraer_participantes")
    flujo.add_edge("extraer_participantes", "identificar_temas")
    flujo.add_edge("identificar_temas", "extraer_acuerdos")
    flujo.add_edge("extraer_acuerdos", "generar_minuta")
    flujo.add_edge("generar_minuta", "crear_resumen")
    flujo.add_edge("crear_resumen", END)
    return flujo.compile()


# ============= ENTRADA =============

def transcribir(ruta: str) -> str:
    """Transcribe audio/vídeo con la API de OpenAI (Whisper)."""
    print("🎙️ Transcribiendo con OpenAI Whisper...")
    cliente = openai.OpenAI()
    with open(ruta, "rb") as audio:
        transcripcion = cliente.audio.transcriptions.create(
            model="whisper-1",
            file=audio,
            language="es",
            prompt="Esta es una reunión de trabajo en español con múltiples participantes.",
            response_format="text",
        )
    print(f"✓ Transcripción completada: {len(transcripcion)} caracteres")
    return transcripcion


def leer_entrada(ruta: str) -> str:
    """Devuelve el texto de la reunión (transcribiendo si es audio/vídeo)."""
    if os.path.splitext(ruta)[1].lower() in EXTENSIONES_MEDIA:
        return transcribir(ruta)
    with open(ruta, encoding="utf-8", errors="ignore") as f:
        return f.read()


def procesar(notas: str, flujo=None) -> EstadoReunion:
    flujo = flujo or crear_flujo()
    estado_inicial = {"notas": notas, "participantes": [], "temas": [], "acuerdos": [], "minuta": "", "resumen": ""}
    return flujo.invoke(estado_inicial)


def mostrar(resultado: EstadoReunion):
    print("\n👥 Participantes:", ", ".join(resultado["participantes"]) or "—")
    print("📍 Temas:", "; ".join(resultado["temas"]) or "—")
    print("✅ Acuerdos:")
    for acuerdo in resultado["acuerdos"] or ["No se definieron acciones específicas"]:
        print(f"   • {acuerdo}")
    print("\n📄 MINUTA:\n" + resultado["minuta"])
    print("\n💡 RESUMEN: " + resultado["resumen"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Procesa una reunión (audio/vídeo o texto).")
    parser.add_argument("archivo", help="Vídeo/audio (.mp4, .mp3, ...) o texto (.txt, .md)")
    args = parser.parse_args()

    notas = leer_entrada(args.archivo)
    if not notas.strip():
        raise SystemExit("❌ El archivo no contiene texto que procesar.")
    mostrar(procesar(notas))
