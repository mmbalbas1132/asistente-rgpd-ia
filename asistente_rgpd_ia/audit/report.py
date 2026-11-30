"""Informe de auditoría en JSON y Markdown (funciones puras, sin LLM).

construir_informe() reúne puntos (acuerdos o cláusulas), veredictos y obligaciones en un dict
serializable; informe_markdown() lo convierte en el informe legible: resumen, tabla de puntos y
veredictos, puntos para revisión humana, obligaciones de la lista curada y apéndice con todas las citas.
Las claves y los rótulos salen del perfil (audit/perfiles.py); por defecto, el de las actas.
"""
from collections import Counter
from datetime import date

from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA

ETIQUETA_ESTADO = {
    "conforme": "✅ Conforme",
    "incompleto": "🟠 Incompleto",
    "contrario": "⛔ Contrario",
    "no_accionable": "⚪ No accionable",
    "fuera_de_alcance": "➖ Fuera de alcance",
    None: "👤 Revisión humana",
}
FORMAS = {  # (singular, plural) en masculino y en femenino: "1 incompleto", "2 incompletas"
    "conforme": {"m": ("conforme", "conformes"), "f": ("conforme", "conformes")},
    "incompleto": {"m": ("incompleto", "incompletos"), "f": ("incompleta", "incompletas")},
    "contrario": {"m": ("contrario", "contrarios"), "f": ("contraria", "contrarias")},
    "no_accionable": {"m": ("no accionable", "no accionables"), "f": ("no accionable", "no accionables")},
    "fuera_de_alcance": {"m": ("fuera de alcance", "fuera de alcance"), "f": ("fuera de alcance", "fuera de alcance")},
}
AVISO_LEGAL = ("Informe orientativo generado automáticamente: no sustituye al asesoramiento jurídico profesional "
               "y está pensado para revisión humana.")


def contar(n, singular, plural):
    """ "1 cubierta", "3 cubiertas"."""
    return f"{n} {singular if n == 1 else plural}"


def contar_estado(n, estado, perfil=PERFIL_ACTA):
    return contar(n, *FORMAS[estado]["f" if perfil.femenino else "m"])


def filas_obligaciones(informe, perfil=PERFIL_ACTA):
    """Una fila por obligación de la lista curada con el punto que la trata y su veredicto.

    Es la tabla del contenido obligatorio del contrato (art. 28.3): de un vistazo se ve qué falta y
    qué está tratado pero mal (p. ej., auditorías -> cláusula 6 -> contrario).
    """
    puntos = {f["id"]: f for f in informe[perfil.clave_puntos]}
    filas = []
    for o in informe["obligaciones"]:
        punto = puntos.get(o.get(perfil.campo_id)) if o["estado"] == "cubierta" else None
        filas.append({
            "obligacion": o["descripcion"],
            "referencias": ", ".join(o["referencias"]),
            "punto": rotulo_punto(punto) if punto else None,
            "veredicto": ETIQUETA_ESTADO[None if punto["revision_humana"] else punto["estado"]] if punto else None,
        })
    return filas


def rotulo_punto(fila):
    """Cómo se nombra un punto: su encabezado si lo tiene ("TERCERA.- Subencargados"); si no, "N. texto"."""
    return _en_linea(fila["titulo"]) if fila.get("titulo") else f"{fila['id']}. {_en_linea(fila['texto'])}"


def _cita(c):
    return {"referencia": c.referencia, "url": c.url, "tipo": c.tipo, "texto_literal": c.cita.texto_literal,
            **{clave: c.metadata.get(clave, "") for clave in ("norma", "articulo", "apartado")}}


def construir_informe(acuerdos, veredictos, obligaciones, perfil=PERFIL_ACTA):
    por_acuerdo = {v.acuerdo.id: v for v in veredictos}
    con_contrario = "contrario" in perfil.estados
    filas = []
    for acuerdo in acuerdos:
        v = por_acuerdo.get(acuerdo.id)
        filas.append({
            **acuerdo.model_dump(),  # acta: id, texto, responsable, plazo; contrato: id, titulo, texto
            "estado": v.estado if v else None,
            "estado_propuesto": v.estado_propuesto if v else None,
            "revision_humana": v.revision_humana if v else True,
            "motivo_revision": v.motivo_revision if v else "No se revisó.",
            "explicacion": v.explicacion if v else "",
            "que_falta": v.que_falta if v else [],
            **({"que_contradice": v.que_contradice if v else ""} if con_contrario else {}),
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
            perfil.clave_puntos: len(filas),
            **{estado: conteo.get(estado, 0) for estado in (*perfil.estados, "revision_humana")},
            "obligaciones": len(obligaciones),
            **{f"obligaciones_{estado}": cobertura.get(estado, 0)
               for estado in ("cubierta", "no_cubierta", "no_aplica")},
        },
        perfil.clave_puntos: filas,
        "obligaciones": obligaciones,
    }


def _en_linea(texto):
    """Texto en una sola línea (las cláusulas de un contrato pueden tener varias)."""
    return " ".join(str(texto).splitlines())


def _celda(texto):
    """Texto seguro para una celda de tabla Markdown."""
    return str(texto).replace("|", "\\|").replace("\n", " ")


def informe_markdown(informe, perfil=PERFIL_ACTA):
    r = informe["resumen"]
    clave, punto = perfil.clave_puntos, perfil.punto
    puntos = informe[clave]
    estados = " · ".join(contar_estado(r[e], e, perfil) for e in perfil.estados)
    obligaciones = (f"- **Obligaciones de la lista curada ({r['obligaciones']}):** "
                    f"{contar(r['obligaciones_no_cubierta'], 'no cubierta', 'no cubiertas')} · "
                    f"{contar(r['obligaciones_cubierta'], 'cubierta', 'cubiertas')}")
    if any(o["ambito"] == "ia" for o in informe["obligaciones"]):  # no_aplica solo existe en el ámbito ia
        obligaciones += f" · {contar(r['obligaciones_no_aplica'], 'no aplica', 'no aplican')}"
    lineas = [
        f"# {perfil.titulo_informe}", "",
        f"> ⚖️ {informe['aviso']}", "",
        "## Resumen", "",
        f"- **{contar(r[clave], punto, punto + 's')}:** {estados} · {r['revision_humana']} para revisión humana",
        obligaciones, "",
        f"## {punto.capitalize()}s", "",
        f"| # | {punto.capitalize()} | Veredicto | Base legal | Observaciones |",
        "|---|---|---|---|---|",
    ]
    for f in puntos:
        veredicto = ETIQUETA_ESTADO[None if f["revision_humana"] else f["estado"]]
        if f["revision_humana"] and f["estado_propuesto"]:
            veredicto += f" (propuesto: {f['estado_propuesto']})"
        referencias = dict.fromkeys(c["referencia"] for c in f["citas"] if c["tipo"] in ("articulado", "anexo"))
        base = ", ".join(referencias) or "—"
        observaciones = f["explicacion"]
        if f["que_falta"]:
            observaciones += " **Falta:** " + "; ".join(f["que_falta"])
        if f.get("que_contradice"):
            observaciones += " **Contradice:** " + f["que_contradice"]
        lineas.append(f"| {f['id']} | {_celda(f['texto'])} | {veredicto} | {_celda(base)} | {_celda(observaciones)} |")

    revision = [f for f in puntos if f["revision_humana"]]
    if revision:
        lineas += ["", "## Requieren revisión humana", ""]
        lineas += [f"- **{punto.capitalize()} {f['id']}** ({_en_linea(f['texto'])}): {f['motivo_revision']}"
                   for f in revision]

    if perfil.documento == "contrato":  # una tabla por obligación del art. 28.3, con el veredicto de su cláusula
        lineas += ["", "## Contenido obligatorio del contrato (art. 28.3 RGPD)", "",
                   f"| Obligación | Referencias | {punto.capitalize()} que la trata | Veredicto de esa {punto} |",
                   "|---|---|---|---|"]
        lineas += [f"| {_celda(f['obligacion'])} | {f['referencias']} | {_celda(f['punto'] or '❌ No cubierta')} | "
                   f"{f['veredicto'] or '—'} |" for f in filas_obligaciones(informe, perfil)]
        return _apendice_citas(lineas, puntos, punto)

    obligaciones = informe["obligaciones"]
    grupos = {estado: [o for o in obligaciones if o["estado"] == estado]
              for estado in ("no_cubierta", "cubierta", "no_aplica")}
    lineas += ["", "## Obligaciones de la lista curada", "",
               f"### ❌ No cubiertas ({len(grupos['no_cubierta'])})", ""]
    lineas += [f"- **{o['descripcion']}** ({', '.join(o['referencias'])}): {o['justificacion']}"
               for o in grupos["no_cubierta"]] or ["- Ninguna."]
    lineas += ["", f"### ✔️ Cubiertas ({len(grupos['cubierta'])})", ""]
    lineas += [f"- {o['descripcion']} ({', '.join(o['referencias'])}) → {punto} {o[perfil.campo_id]}"
               for o in grupos["cubierta"]] or ["- Ninguna."]
    if grupos["no_aplica"]:
        lineas += ["", f"### No aplican ({len(grupos['no_aplica'])})", "",
                   "- " + " · ".join(o["descripcion"] for o in grupos["no_aplica"])]
    return _apendice_citas(lineas, puntos, punto)


def _apendice_citas(lineas, puntos, punto):
    """Añade el apéndice con todas las citas verificadas y devuelve el informe completo."""
    con_citas = [f for f in puntos if f["citas"]]
    if con_citas:
        lineas += ["", "## Citas verificadas", ""]
        for f in con_citas:
            lineas += [f"### {punto.capitalize()} {f['id']}: {_en_linea(f.get('titulo') or f['texto'])}", ""]
            for c in f["citas"]:
                enlace = f"[{c['referencia']}]({c['url']})" if c["url"] else c["referencia"]
                lineas += [f"- {enlace}", f"  > {c['texto_literal']}"]
            lineas.append("")
    return "\n".join(lineas).rstrip() + "\n"
