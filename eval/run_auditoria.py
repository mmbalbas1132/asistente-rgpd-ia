"""Evaluación de la auditoría de actas (Fase 8).

Audita cada acta de eval/actas/ (las que tienen <nombre>.esperado.json) varias veces, guarda cada
informe en eval/results/auditoria/<acta>_r<n>.json y resume las métricas
(asistente_rgpd_ia/evaluacion.py) en eval/results/resumen_auditoria.json y .md:

- exactitud del estado (global y precisión/recall/F1 por estado) y matriz de confusión;
- % de veredictos conforme/incompleto con cita válida de articulado o anexo;
- acierto del artículo clave;
- precisión y recall de las omisiones (obligaciones no cubiertas) y acierto en no_aplica;
- estabilidad entre ejecuciones.

Uso (desde la raíz del proyecto):
    python eval/run_auditoria.py                       # todas las actas, 2 ejecuciones
    python eval/run_auditoria.py --actas acta_03_brecha --repeticiones 1
    python eval/run_auditoria.py --solo-metricas       # recalcula el resumen con lo ya guardado
"""
import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path
from statistics import mean

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))  # permite ejecutar el script desde la raíz sin instalar el paquete

from dotenv import load_dotenv  # noqa: E402

from asistente_rgpd_ia.config import GENERATION_MODEL  # noqa: E402
from asistente_rgpd_ia.evaluacion import (  # noqa: E402
    ESTADOS,
    ESTADOS_OBTENIDOS,
    estabilidad,
    resumir_auditoria,
)

load_dotenv(RAIZ / ".env")

ACTAS = RAIZ / "eval" / "actas"
RESULTADOS = RAIZ / "eval" / "results"
INFORMES = RESULTADOS / "auditoria"


def nombres_actas():
    return sorted(p.name.removesuffix(".esperado.json") for p in ACTAS.glob("*.esperado.json"))


def cargar_esperado(nombre):
    return json.loads((ACTAS / f"{nombre}.esperado.json").read_text(encoding="utf-8"))


def ruta_informe(nombre, repeticion):
    return INFORMES / f"{nombre}_r{repeticion}.json"


def ejecutar(nombres, repeticiones):
    from asistente_rgpd_ia.audit.graph import auditar, crear_grafo

    grafo = crear_grafo()
    INFORMES.mkdir(parents=True, exist_ok=True)
    for repeticion in range(1, repeticiones + 1):
        for nombre in nombres:
            inicio = time.time()
            resultado = auditar((ACTAS / f"{nombre}.md").read_text(encoding="utf-8"), grafo)
            informe = resultado["informe"] | {"latencia": round(time.time() - inicio, 1)}
            ruta_informe(nombre, repeticion).write_text(json.dumps(informe, ensure_ascii=False, indent=2),
                                                        encoding="utf-8")
            r = informe["resumen"]
            print(f"  r{repeticion} {nombre}: {r['acuerdos']} acuerdos, {r['revision_humana']} a revisión humana "
                  f"({informe['latencia']:.0f}s)")


# --- Resumen ---------------------------------------------------------------------------------------

def pct(valor):
    return "—" if valor is None else f"{valor:.0%}"


def promedio(resumenes, clave):
    valores = [r[clave] for r in resumenes if r[clave] is not None]
    return mean(valores) if valores else None


def escribir_resumen(nombres, repeticiones):
    esperados = {n: cargar_esperado(n) for n in nombres}
    informes = {(n, r): json.loads(ruta_informe(n, r).read_text(encoding="utf-8"))
                for n in nombres for r in range(1, repeticiones + 1) if ruta_informe(n, r).exists()}
    reps = sorted({r for _, r in informes})
    por_rep = {r: resumir_auditoria([(esperados[n], informes[(n, r)]) for n in nombres if (n, r) in informes])
               for r in reps}
    por_acta = {n: resumir_auditoria([(esperados[n], informes[(n, reps[0])])]) for n in nombres}
    estab = [estabilidad(informes[(n, reps[0])], informes[(n, reps[1])])
             for n in nombres if len(reps) > 1 and (n, reps[1]) in informes]

    metricas = ["exactitud", "revision_humana", "veredictos_con_cita_valida", "acierto_articulo",
                "omisiones_precision", "omisiones_recall", "no_aplica_exactitud"]
    datos = {
        "fecha": date.today().isoformat(), "modelo": GENERATION_MODEL, "actas": nombres, "repeticiones": len(reps),
        "media": {m: promedio(por_rep.values(), m) for m in metricas},
        "por_repeticion": por_rep, "por_acta_r1": por_acta,
        "estabilidad": {"acuerdos": mean(e["acuerdos"] for e in estab) if estab else None,
                        "obligaciones": mean(e["obligaciones"] for e in estab) if estab else None},
    }
    (RESULTADOS / "resumen_auditoria.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n",
                                                       encoding="utf-8")

    primero = por_rep[reps[0]]
    titulos = {"exactitud": "Exactitud del estado", "revision_humana": "A revisión humana",
               "veredictos_con_cita_valida": "Conforme/incompleto con cita válida",
               "acierto_articulo": "Artículo clave citado", "omisiones_precision": "Omisiones: precisión",
               "omisiones_recall": "Omisiones: recall", "no_aplica_exactitud": "No aplica correcto"}
    md = [f"# Evaluación de la auditoría de actas ({datos['fecha']})", "",
          f"{len(nombres)} actas, {primero['acuerdos']} acuerdos, {len(reps)} ejecuciones de cada una; "
          f"modelo {GENERATION_MODEL}.", "",
          "## Métricas", "",
          "| Métrica | " + " | ".join(f"Ejecución {r}" for r in reps) + " | Media |",
          "|---" * (len(reps) + 2) + "|"]
    for m in metricas:
        valores = " | ".join(pct(por_rep[r][m]) for r in reps)
        md.append(f"| {titulos[m]} | {valores} | {pct(datos['media'][m])} |")
    md += ["", "**Extracción:** " + " · ".join(
        f"ejecución {r}: {por_rep[r]['no_extraidos']} acuerdos no extraídos y {por_rep[r]['extraidos_de_mas']} de más"
        for r in reps) + "."]
    if estab:
        md += ["", f"**Estabilidad entre ejecuciones:** el {pct(datos['estabilidad']['acuerdos'])} de los acuerdos y "
                   f"el {pct(datos['estabilidad']['obligaciones'])} de las obligaciones obtienen el mismo resultado."]

    md += ["", f"## Por estado (ejecución {reps[0]})", "",
           "| Estado | n | Precisión | Recall | F1 |", "|---|---|---|---|---|"]
    for estado, v in primero["por_estado"].items():
        md.append(f"| {estado} | {v['n']} | {pct(v['precision'])} | {pct(v['recall'])} | {pct(v['f1'])} |")

    columnas = ESTADOS_OBTENIDOS + ["no_extraido"]
    md += ["", f"## Matriz de confusión (ejecución {reps[0]}; filas: esperado, columnas: obtenido)", "",
           "| Esperado \\ Obtenido | " + " | ".join(columnas) + " |", "|---" * (len(columnas) + 1) + "|"]
    for estado in ESTADOS:
        md.append(f"| **{estado}** | " + " | ".join(str(primero["matriz"][estado][c]) for c in columnas) + " |")

    md += ["", f"## Por acta (ejecución {reps[0]})", "",
           "| Acta | Acuerdos | Exactitud | Artículo clave | Omisiones P / R |", "|---|---|---|---|---|"]
    for n, r in por_acta.items():
        md.append(f"| {n} | {r['acuerdos']} | {pct(r['exactitud'])} | {pct(r['acierto_articulo'])} | "
                  f"{pct(r['omisiones_precision'])} / {pct(r['omisiones_recall'])} |")

    md += ["", f"## Discrepancias (ejecución {reps[0]})", ""]
    from asistente_rgpd_ia.evaluacion import alinear, estado_obtenido
    for n in nombres:
        pares, _ = alinear(esperados[n]["acuerdos"], informes[(n, reps[0])]["acuerdos"])
        for e, o in pares:
            obtenido = estado_obtenido(o) if o else "no_extraido"
            if obtenido != e["estado"]:
                citas = ", ".join(c["referencia"] for c in o["citas"]) if o else ""
                md.append(f"- **{n} #{e['id']}** «{e['texto']}»: esperado `{e['estado']}`, obtenido `{obtenido}`"
                          + (f" ({citas})" if citas else "") + f". Debía señalar: {e['debe_senalar']}")
    (RESULTADOS / "resumen_auditoria.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n" + "\n".join(md))


def main():
    parser = argparse.ArgumentParser(description="Evalúa la auditoría de actas.")
    parser.add_argument("--actas", nargs="+", default=None, help="Nombres de las actas (sin extensión)")
    parser.add_argument("--repeticiones", type=int, default=2)
    parser.add_argument("--solo-metricas", action="store_true", help="Recalcula el resumen con lo ya guardado")
    args = parser.parse_args()

    nombres = args.actas or nombres_actas()
    if not args.solo_metricas:
        ejecutar(nombres, args.repeticiones)
    escribir_resumen(nombres, args.repeticiones)


if __name__ == "__main__":
    main()
