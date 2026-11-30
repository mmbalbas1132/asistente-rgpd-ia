"""Informe de auditoría en JSON y Markdown (funciones puras, sin LLM).

construir_informe() reúne acuerdos, veredictos y obligaciones en un dict serializable;
informe_markdown() lo convierte en el informe legible: resumen, tabla de acuerdos y veredictos,
acuerdos para revisión humana, obligaciones de la lista curada y apéndice con todas las citas.
"""
from collections import Counter
from datetime import date

ETIQUETA_ESTADO = {
    "conforme": "✅ Conforme",
    "incompleto": "🟠 Incompleto",
    "no_accionable": "⚪ No accionable",
    "fuera_de_alcance": "➖ Fuera de alcance",
    None: "👤 Revisión humana",
}
AVISO_LEGAL = ("Informe orientativo generado automáticamente: no sustituye al asesoramiento jurídico profesional "
               "y está pensado para revisión humana.")


def _cita(c):
    return {"referencia": c.referencia, "url": c.url, "tipo": c.tipo, "texto_literal": c.cita.texto_literal,
            **{clave: c.metadata.get(clave, "") for clave in ("norma", "articulo", "apartado")}}


def construir_informe(acuerdos, veredictos, obligaciones):
    por_acuerdo = {v.acuerdo.id: v for v in veredictos}
    filas = []
    for acuerdo in acuerdos:
        v = por_acuerdo.get(acuerdo.id)
        filas.append({
            "id": acuerdo.id,
            "texto": acuerdo.texto,
            "responsable": acuerdo.responsable,
            "plazo": acuerdo.plazo,
            "estado": v.estado if v else None,
            "estado_propuesto": v.estado_propuesto if v else None,
            "revision_humana": v.revision_humana if v else True,
            "motivo_revision": v.motivo_revision if v else "No se revisó.",
            "explicacion": v.explicacion if v else "",
            "que_falta": v.que_falta if v else [],
            "citas": [_cita(c) for c in v.citas_validas] if v else [],
            "citas_descartadas": [{"referencia": f"{c.cita.norma} {c.cita.articulo}.{c.cita.apartado}".rstrip("."),
                                   "motivo": c.motivo, "texto_literal": c.cita.texto_literal}
                                  for c in v.citas_descartadas] if v else [],
        })

    conteo = Counter(f["estado"] if not f["revision_humana"] else "revision_humana" for f in filas)
    cobertura = Counter(o["estado"] for o in obligaciones)
    return {
        "fecha": date.today().isoformat(),
        "aviso": AVISO_LEGAL,
        "resumen": {
            "acuerdos": len(filas),
            **{estado: conteo.get(estado, 0) for estado in
               ("conforme", "incompleto", "no_accionable", "fuera_de_alcance", "revision_humana")},
            "obligaciones": len(obligaciones),
            **{f"obligaciones_{estado}": cobertura.get(estado, 0)
               for estado in ("cubierta", "no_cubierta", "no_aplica")},
        },
        "acuerdos": filas,
        "obligaciones": obligaciones,
    }


def _celda(texto):
    """Texto seguro para una celda de tabla Markdown."""
    return str(texto).replace("|", "\\|").replace("\n", " ")


def informe_markdown(informe):
    r = informe["resumen"]
    lineas = [
        "# Informe de auditoría del acta", "",
        f"> ⚖️ {informe['aviso']}", "",
        "## Resumen", "",
        f"- **{r['acuerdos']} acuerdos:** {r['conforme']} conformes · {r['incompleto']} incompletos · "
        f"{r['no_accionable']} no accionables · {r['fuera_de_alcance']} fuera de alcance · "
        f"{r['revision_humana']} para revisión humana",
        f"- **Obligaciones de la lista curada ({r['obligaciones']}):** {r['obligaciones_no_cubierta']} no cubiertas · "
        f"{r['obligaciones_cubierta']} cubiertas · {r['obligaciones_no_aplica']} no aplican", "",
        "## Acuerdos", "",
        "| # | Acuerdo | Veredicto | Base legal | Observaciones |",
        "|---|---|---|---|---|",
    ]
    for f in informe["acuerdos"]:
        veredicto = ETIQUETA_ESTADO[None if f["revision_humana"] else f["estado"]]
        if f["revision_humana"] and f["estado_propuesto"]:
            veredicto += f" (propuesto: {f['estado_propuesto']})"
        referencias = dict.fromkeys(c["referencia"] for c in f["citas"] if c["tipo"] in ("articulado", "anexo"))
        base = ", ".join(referencias) or "—"
        observaciones = f["explicacion"]
        if f["que_falta"]:
            observaciones += " **Falta:** " + "; ".join(f["que_falta"])
        lineas.append(f"| {f['id']} | {_celda(f['texto'])} | {veredicto} | {_celda(base)} | {_celda(observaciones)} |")

    revision = [f for f in informe["acuerdos"] if f["revision_humana"]]
    if revision:
        lineas += ["", "## Requieren revisión humana", ""]
        lineas += [f"- **Acuerdo {f['id']}** ({f['texto']}): {f['motivo_revision']}" for f in revision]

    obligaciones = informe["obligaciones"]
    grupos = {estado: [o for o in obligaciones if o["estado"] == estado]
              for estado in ("no_cubierta", "cubierta", "no_aplica")}
    lineas += ["", "## Obligaciones de la lista curada", "",
               f"### ❌ No cubiertas ({len(grupos['no_cubierta'])})", ""]
    lineas += [f"- **{o['descripcion']}** ({', '.join(o['referencias'])}): {o['justificacion']}"
               for o in grupos["no_cubierta"]] or ["- Ninguna."]
    lineas += ["", f"### ✔️ Cubiertas ({len(grupos['cubierta'])})", ""]
    lineas += [f"- {o['descripcion']} ({', '.join(o['referencias'])}) → acuerdo {o['acuerdo_id']}"
               for o in grupos["cubierta"]] or ["- Ninguna."]
    if grupos["no_aplica"]:
        lineas += ["", f"### No aplican ({len(grupos['no_aplica'])})", "",
                   "- " + " · ".join(o["descripcion"] for o in grupos["no_aplica"])]

    con_citas = [f for f in informe["acuerdos"] if f["citas"]]
    if con_citas:
        lineas += ["", "## Citas verificadas", ""]
        for f in con_citas:
            lineas += [f"### Acuerdo {f['id']}: {f['texto']}", ""]
            for c in f["citas"]:
                enlace = f"[{c['referencia']}]({c['url']})" if c["url"] else c["referencia"]
                lineas += [f"- {enlace}", f"  > {c['texto_literal']}"]
            lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"
