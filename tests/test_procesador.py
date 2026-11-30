"""Test del procesador de reuniones (grafo secuencial heredado del curso) con un modelo falso."""
from types import SimpleNamespace

import asistente_rgpd_ia.audit.procesador_reuniones as procesador

NOTAS = """Reunión con Ana y Luis sobre proveedores.

Acuerdos:
1. Firmar contratos de encargo con cada proveedor (responsable: Ana).
2. Cifrar las copias de seguridad.
"""


class LLMFalso:
    def invoke(self, prompt):
        if "participantes" in prompt and "SOLO los nombres" in prompt:
            return SimpleNamespace(text="Ana, Luis")
        if "temas principales" in prompt:
            return SimpleNamespace(text="Proveedores; Seguridad")
        if "minuta" in prompt.lower() and "150 palabras" in prompt:
            return SimpleNamespace(text="Minuta de la reunión.")
        return SimpleNamespace(text="Resumen breve.")


def test_procesar_reunion_sin_api(monkeypatch):
    monkeypatch.setattr(procesador, "obtener_llm", lambda: LLMFalso())
    resultado = procesador.procesar(NOTAS)
    assert resultado["participantes"] == ["Ana", "Luis"]
    assert resultado["temas"] == ["Proveedores", "Seguridad"]
    # La lista numerada se toma tal cual (misma extracción que la auditoría, sin llamar al modelo).
    assert resultado["acuerdos"] == ["Firmar contratos de encargo con cada proveedor (responsable: Ana).",
                                     "Cifrar las copias de seguridad."]
    assert resultado["minuta"] == "Minuta de la reunión." and resultado["resumen"] == "Resumen breve."


def test_leer_entrada_de_texto(tmp_path):
    ruta = tmp_path / "notas.md"
    ruta.write_text(NOTAS, encoding="utf-8")
    assert procesador.leer_entrada(str(ruta)) == NOTAS
