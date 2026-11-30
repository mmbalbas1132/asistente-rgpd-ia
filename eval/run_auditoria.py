"""Evaluación de la auditoría de actas (Fase 8) y de la revisión de contratos de encargo.

Audita cada documento de la carpeta del perfil (los que tienen <nombre>.esperado.json) varias
veces, guarda cada informe en eval/results/<carpeta>/<nombre>_r<n>.json y resume las métricas
(asistente_rgpd_ia/evaluacion.py) en eval/results/resumen_<...>.json y .md:

- exactitud del estado (global y precisión/recall/F1 por estado) y matriz de confusión;
- % de veredictos que exigen cita (conforme/incompleto, y contrario en contratos) con cita válida
  de articulado o anexo;
- acierto del artículo clave (y, en contratos, del artículo y el apartado);
- precisión y recall de las omisiones (obligaciones no cubiertas) y, en actas, acierto en no_aplica;
- estabilidad entre ejecuciones.

Perfiles: acta (eval/actas -> resumen_auditoria) y contrato (eval/contratos -> resumen_contratos).

Uso (desde la raíz del proyecto):
    python eval/run_auditoria.py                       # todas las actas, 2 ejecuciones
    python eval/run_auditoria.py --actas acta_03_brecha --repeticiones 1
    python eval/run_auditoria.py --perfil contrato     # los contratos de eval/contratos
    python eval/run_auditoria.py --perfil contrato_nuevo --sufijo v2   # conjunto apartado, con etiqueta
    python eval/run_auditoria.py --solo-metricas       # recalcula el resumen con lo ya guardado

--sufijo guarda los informes en eval/results/<carpeta>_<sufijo>/ y el resumen en
resumen_<...>_<sufijo>.json/.md, para comparar versiones del sistema sin sobrescribirlas.
"""
import argparse
import json
import sys
import time
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from statistics import mean

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))  # permite ejecutar el script desde la raíz sin instalar el paquete

from dotenv import load_dotenv  # noqa: E402

from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA, PERFIL_CONTRATO  # noqa: E402
from asistente_rgpd_ia.config import GENERATION_MODEL  # noqa: E402
from asistente_rgpd_ia.evaluacion import (  # noqa: E402
    estabilidad,
    estados_obtenidos,
    resumir_auditoria,
)

load_dotenv(RAIZ / ".env")

RESULTADOS = RAIZ / "eval" / "results"


@dataclass(frozen=True)
class Evaluacion:
    """Dónde están los documentos de un perfil, dónde se guardan sus resultados y cómo se rotulan."""
    perfil: object
    carpeta: Path
    informes: Path
    resumen: str          # nombre de los ficheros de resumen, sin extensión
    titulo: str
    documentos: str       # "actas"
    documento: str        # "Acta"
    apartado: bool        # métrica de artículo y apartado clave
    no_aplica: bool       # la lista curada admite no_aplica (solo las obligaciones de IA de las actas)


EVALUACIONES = {
    "acta": Evaluacion(PERFIL_ACTA, RAIZ / "eval" / "actas", RESULTADOS / "auditoria", "resumen_auditoria",
                       "Evaluación de la auditoría de actas", "actas", "Acta", apartado=False, no_aplica=True),
    "contrato": Evaluacion(PERFIL_CONTRATO, RAIZ / "eval" / "contratos", RESULTADOS / "contratos", "resumen_contratos",
                           "Evaluación de la revisión de contratos de encargo", "contratos", "Contrato", apartado=True,
                           no_aplica=False),
    # Conjunto apartado: contratos que no se usaron para diagnosticar ni ajustar el sistema.
    "contrato_nuevo": Evaluacion(PERFIL_CONTRATO, RAIZ / "eval" / "contratos_nuevos", RESULTADOS / "contratos_nuevos",
                                 "resumen_contratos_nuevos",
                                 "Evaluación de la revisión de contratos de encargo (conjunto apartado)", "contratos",
                                 "Contrato", apartado=True, no_aplica=False),
    # Conjunto de control: escrito después de fijar los criterios de la v4, para medirla sin sesgo.
    "contrato_control": Evaluacion(PERFIL_CONTRATO, RAIZ / "eval" / "contratos_control",
                                   RESULTADOS / "contratos_control", "resumen_contratos_control",
                                   "Evaluación de la revisión de contratos de encargo (conjunto de control)",
                                   "contratos", "Contrato", apartado=True, no_aplica=False),
}


def con_sufijo(ev, sufijo):
    """La misma evaluación con informes y resumen etiquetados: contratos_nuevos_v3, resumen_..._v3."""
    if not sufijo:
        return ev
    return replace(ev, informes=ev.informes.with_name(f"{ev.informes.name}_{sufijo}"),
                   resumen=f"{ev.resumen}_{sufijo}", titulo=f"{ev.titulo} — {sufijo}")


def nombres_documentos(ev):
    return sorted(p.name.removesuffix(".esperado.json") for p in ev.carpeta.glob("*.esperado.json"))


def cargar_esperado(ev, nombre):
    return json.loads((ev.carpeta / f"{nombre}.esperado.json").read_text(encoding="utf-8"))


def ruta_informe(ev, nombre, repeticion):
    return ev.informes / f"{nombre}_r{repeticion}.json"


def plural(ev):
    """Rótulo plural de los puntos: "acuerdos", "cláusulas"."""
    return f"{ev.perfil.punto}s"


def participio(ev, masculino):
    """Concordancia de un participio con los puntos: "extraídos" / "extraídas"."""
    return masculino[:-2] + "as" if ev.perfil.femenino else masculino


def ejecutar(ev, nombres, repeticiones):
    from asistente_rgpd_ia.audit.graph import auditar, crear_grafo

    grafo = crear_grafo(perfil=ev.perfil)
    ev.informes.mkdir(parents=True, exist_ok=True)
    for repeticion in range(1, repeticiones + 1):
        for nombre in nombres:
            inicio = time.time()
            resultado = auditar((ev.carpeta / f"{nombre}.md").read_text(encoding="utf-8"), grafo)
            informe = resultado["informe"] | {"latencia": round(time.time() - inicio, 1)}
            ruta_informe(ev, nombre, repeticion).write_text(json.dumps(informe, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
            r = informe["resumen"]
            print(f"  r{repeticion} {nombre}: {r[ev.perfil.clave_puntos]} {plural(ev)}, {r['revision_humana']} a "
                  f"revisión humana ({informe['latencia']:.0f}s)")


# --- Resumen ---------------------------------------------------------------------------------------

def pct(valor):
    return "—" if valor is None else f"{valor:.0%}"


def promedio(resumenes, clave):
    valores = [r[clave] for r in resumenes if r[clave] is not None]
    return mean(valores) if valores else None


def escribir_resumen(ev, nombres, repeticiones):
    perfil, clave = ev.perfil, ev.perfil.clave_puntos
    esperados = {n: cargar_esperado(ev, n) for n in nombres}
    informes = {(n, r): json.loads(ruta_informe(ev, n, r).read_text(encoding="utf-8"))
                for n in nombres for r in range(1, repeticiones + 1) if ruta_informe(ev, n, r).exists()}
    reps = sorted({r for _, r in informes})

    def resumir(pares):
        return resumir_auditoria(pares, perfil, apartado=ev.apartado)

    por_rep = {r: resumir([(esperados[n], informes[(n, r)]) for n in nombres if (n, r) in informes]) for r in reps}
    por_documento = {n: resumir([(esperados[n], informes[(n, reps[0])])]) for n in nombres}
    estab = [estabilidad(informes[(n, reps[0])], informes[(n, reps[1])], perfil)
             for n in nombres if len(reps) > 1 and (n, reps[1]) in informes]

    metricas = ["exactitud", "revision_humana", "veredictos_con_cita_valida", "acierto_articulo",
                *(["acierto_apartado"] if ev.apartado else []), "omisiones_precision", "omisiones_recall",
                *(["no_aplica_exactitud"] if ev.no_aplica else [])]
    datos = {
        "fecha": date.today().isoformat(), "modelo": GENERATION_MODEL, ev.documentos: nombres,
        "repeticiones": len(reps),
        "media": {m: promedio(por_rep.values(), m) for m in metricas},
        "por_repeticion": por_rep, f"por_{ev.documento.lower()}_r1": por_documento,
        "estabilidad": {clave: mean(e[clave] for e in estab) if estab else None,
                        "obligaciones": mean(e["obligaciones"] for e in estab) if estab else None},
    }
    (RESULTADOS / f"{ev.resumen}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8")

    primero = por_rep[reps[0]]
    titulos = {"exactitud": "Exactitud del estado", "revision_humana": "A revisión humana",
               "veredictos_con_cita_valida": f"{'/'.join(perfil.estados_con_cita).capitalize()} con cita válida",
               "acierto_articulo": "Artículo clave citado", "acierto_apartado": "Artículo y apartado clave citado",
               "omisiones_precision": "Omisiones: precisión",
               "omisiones_recall": "Omisiones: recall", "no_aplica_exactitud": "No aplica correcto"}
    md = [f"# {ev.titulo} ({datos['fecha']})", "",
          f"{len(nombres)} {ev.documentos}, {primero[clave]} {plural(ev)}, {len(reps)} ejecuciones de cada una; "
          f"modelo {GENERATION_MODEL}.", "",
          "## Métricas", "",
          "| Métrica | " + " | ".join(f"Ejecución {r}" for r in reps) + " | Media |",
          "|---" * (len(reps) + 2) + "|"]
    for m in metricas:
        valores = " | ".join(pct(por_rep[r][m]) for r in reps)
        md.append(f"| {titulos[m]} | {valores} | {pct(datos['media'][m])} |")
    md += ["", "**Extracción:** " + " · ".join(
        f"ejecución {r}: {por_rep[r]['no_extraidos']} {plural(ev)} {participio(ev, 'no extraídos')} y "
        f"{por_rep[r]['extraidos_de_mas']} de más" for r in reps) + "."]
    if estab:
        articulo = "las" if perfil.femenino else "los"
        md += ["", f"**Estabilidad entre ejecuciones:** el {pct(datos['estabilidad'][clave])} de {articulo} "
                   f"{plural(ev)} y el {pct(datos['estabilidad']['obligaciones'])} de las obligaciones obtienen el "
                   f"mismo resultado."]

    md += ["", f"## Por estado (ejecución {reps[0]})", "",
           "| Estado | n | Precisión | Recall | F1 |", "|---|---|---|---|---|"]
    for estado, v in primero["por_estado"].items():
        md.append(f"| {estado} | {v['n']} | {pct(v['precision'])} | {pct(v['recall'])} | {pct(v['f1'])} |")

    columnas = estados_obtenidos(perfil) + ["no_extraido"]
    md += ["", f"## Matriz de confusión (ejecución {reps[0]}; filas: esperado, columnas: obtenido)", "",
           "| Esperado \\ Obtenido | " + " | ".join(columnas) + " |", "|---" * (len(columnas) + 1) + "|"]
    for estado in perfil.estados:
        md.append(f"| **{estado}** | " + " | ".join(str(primero["matriz"][estado][c]) for c in columnas) + " |")

    apartado = " Apartado clave |" if ev.apartado else ""
    md += ["", f"## Por {ev.documento.lower()} (ejecución {reps[0]})", "",
           f"| {ev.documento} | {plural(ev).capitalize()} | Exactitud | Artículo clave |{apartado} Omisiones P / R |",
           "|---" * (6 if ev.apartado else 5) + "|"]
    for n, r in por_documento.items():
        celda_apartado = f" {pct(r['acierto_apartado'])} |" if ev.apartado else ""
        md.append(f"| {n} | {r[clave]} | {pct(r['exactitud'])} | {pct(r['acierto_articulo'])} |{celda_apartado} "
                  f"{pct(r['omisiones_precision'])} / {pct(r['omisiones_recall'])} |")

    md += ["", f"## Discrepancias (ejecución {reps[0]})", ""]
    from asistente_rgpd_ia.evaluacion import alinear, estado_obtenido
    for n in nombres:
        pares, _ = alinear(esperados[n][clave], informes[(n, reps[0])][clave])
        for e, o in pares:
            obtenido = estado_obtenido(o) if o else "no_extraido"
            if obtenido != e["estado"]:
                citas = ", ".join(c["referencia"] for c in o["citas"]) if o else ""
                rotulo = e.get("titulo") or e["texto"]  # las cláusulas se identifican por su encabezado
                md.append(f"- **{n} #{e['id']}** «{rotulo}»: esperado `{e['estado']}`, obtenido `{obtenido}`"
                          + (f" ({citas})" if citas else "") + f". Debía señalar: {e['debe_senalar']}")
    (RESULTADOS / f"{ev.resumen}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n" + "\n".join(md))


def main():
    parser = argparse.ArgumentParser(description="Evalúa la auditoría de actas o la revisión de contratos.")
    parser.add_argument("--perfil", choices=EVALUACIONES, default="acta", help="Tipo de documento (por defecto, acta)")
    parser.add_argument("--actas", "--documentos", dest="documentos", nargs="+", default=None,
                        help="Nombres de los documentos (sin extensión)")
    parser.add_argument("--repeticiones", type=int, default=2)
    parser.add_argument("--solo-metricas", action="store_true", help="Recalcula el resumen con lo ya guardado")
    parser.add_argument("--sufijo", default="", help="Etiqueta de la versión evaluada (p. ej. v2, v3)")
    args = parser.parse_args()

    ev = con_sufijo(EVALUACIONES[args.perfil], args.sufijo)
    nombres = args.documentos or nombres_documentos(ev)
    if not args.solo_metricas:
        ejecutar(ev, nombres, args.repeticiones)
    escribir_resumen(ev, nombres, args.repeticiones)


if __name__ == "__main__":
    main()
