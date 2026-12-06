"""Descarga del corpus normativo (RGPD, LOPDGDD, Reglamento de IA) a data/corpus/.

Las fuentes están en config.FUENTES. Los ficheros se guardan sin modificar, y en
data/corpus/fuentes.json queda constancia de qué se descargó, de dónde, cuándo y con qué huella
(sha256), para poder comprobar más adelante que el corpus no ha cambiado.

- EUR-Lex: API REST de la Oficina de Publicaciones (Cellar), pidiendo el XHTML en español con
  cabeceras. La web eur-lex.europa.eu tiene un reto anti-bot y no sirve para descargas automáticas.
- BOE: API de datos abiertos de legislación consolidada (XML con todas las versiones de cada bloque).

Uso (desde la raíz del proyecto):
    python scripts/descargar_corpus.py
"""
import hashlib
import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

# Permite ejecutar el script desde la raíz sin instalar el paquete.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from asistente_rgpd_ia.config import CARPETA_CORPUS, FUENTES  # noqa: E402

USER_AGENT = "asistente-rgpd-ia/0.1 (descarga del corpus normativo)"


def cabeceras(fuente):
    if fuente["formato"] == "boe_xml":
        return {"User-Agent": USER_AGENT, "Accept": "application/xml"}
    return {"User-Agent": USER_AGENT, "Accept": "application/xhtml+xml", "Accept-Language": "spa"}


def descargar(fuente):
    peticion = urllib.request.Request(fuente["descarga"], headers=cabeceras(fuente))
    with urllib.request.urlopen(peticion, timeout=120) as respuesta:
        contenido = respuesta.read()
    if len(contenido) < 10_000:
        raise RuntimeError(f"Respuesta demasiado pequeña ({len(contenido)} bytes) para {fuente['descarga']}")
    return contenido


def main():
    CARPETA_CORPUS.mkdir(parents=True, exist_ok=True)
    registro = []
    for i, fuente in enumerate(FUENTES):
        if i:
            time.sleep(1)  # una petición cada vez, sin prisas
        print(f"Descargando {fuente['norma']} ({fuente['id']})...")
        contenido = descargar(fuente)
        (CARPETA_CORPUS / fuente["archivo"]).write_bytes(contenido)
        registro.append({
            **fuente,
            "fecha_descarga": date.today().isoformat(),
            "bytes": len(contenido),
            "sha256": hashlib.sha256(contenido).hexdigest(),
        })
        print(f"  -> {fuente['archivo']} ({len(contenido):,} bytes)")

    ruta = CARPETA_CORPUS / "fuentes.json"
    ruta.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Registro de fuentes en {ruta}")


if __name__ == "__main__":
    main()
