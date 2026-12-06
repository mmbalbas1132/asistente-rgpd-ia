"""Métricas propias de la evaluación de preguntas y respuestas (funciones puras, sin APIs).

Las usa eval/run_eval.py. Cada pregunta evaluada se guarda como un "registro" (dict) con la respuesta,
las citas válidas y descartadas y los fragmentos recuperados (con sus metadatos); estas funciones
solo leen registros, de modo que las métricas se pueden recalcular sin volver a llamar al modelo.

Métricas:
- hit@k de recuperación: algún fragmento recuperado es de un artículo esperado (mide el retriever).
- abstención correcta: se abstiene en las preguntas sin respuesta en el corpus.
- abstención indebida: se abstiene en preguntas que sí tienen respuesta.
- % de citas válidas: citas válidas / citas propuestas por el modelo.
- acierto del artículo (y del apartado) citado: alguna cita válida es de una referencia esperada.
"""
from statistics import mean

from asistente_rgpd_ia.audit.perfiles import PERFIL_ACTA
from asistente_rgpd_ia.citations import apartados_de


def coincide(referencia, metadata, nivel="articulo"):
    """¿El chunk (por sus metadatos) corresponde a la referencia esperada {norma, articulo, apartado}?

    nivel="articulo": basta con la norma y el artículo.
    nivel="apartado": además, el apartado esperado debe estar entre los del chunk (si la referencia
    no indica apartado, o el chunk no tiene apartados, vale cualquiera).
    """
    if metadata.get("norma") != referencia["norma"] or metadata.get("articulo") != referencia["articulo"]:
        return False
    if nivel == "articulo" or not referencia.get("apartado"):
        return True
    cubiertos = apartados_de(metadata)
    return not cubiertos or referencia["apartado"].replace(" ", "") in cubiertos


def coincide_alguna(referencias, metadatos, nivel="articulo"):
    return any(coincide(r, m, nivel) for r in referencias for m in metadatos)


def hit_recuperacion(registro, nivel="articulo"):
    return coincide_alguna(registro["referencias_esperadas"], [d["metadata"] for d in registro["docs"]], nivel)


def acierto_cita(registro, nivel="articulo"):
    """Alguna cita válida procede de un fragmento de una referencia esperada."""
    citados = [registro["docs"][c["fragmento"] - 1]["metadata"] for c in registro["citas_validas"]]
    return coincide_alguna(registro["referencias_esperadas"], citados, nivel)


def proporcion(valores):
    valores = list(valores)
    return sum(valores) / len(valores) if valores else None


def media(valores):
    valores = [v for v in valores if v is not None]
    return mean(valores) if valores else None


def resumir(registros, ragas=None):
    """Métricas agregadas de una lista de registros (de una configuración o de una categoría).

    ragas: {id_pregunta: {metrica: valor}} con las puntuaciones de Ragas, si se calcularon.
    """
    ragas = ragas or {}
    validos = [r for r in registros if not r.get("error")]
    con_respuesta = [r for r in validos if r["tiene_respuesta"]]
    sin_respuesta = [r for r in validos if not r["tiene_respuesta"]]
    respondidas = [r for r in con_respuesta if not r["abstencion"]]
    n_validas = sum(len(r["citas_validas"]) for r in validos)
    n_propuestas = n_validas + sum(len(r["citas_descartadas"]) for r in validos)

    resumen = {
        "preguntas": len(registros),
        "errores": len(registros) - len(validos),
        "hit@5_articulo": proporcion(hit_recuperacion(r) for r in con_respuesta),
        "hit@5_apartado": proporcion(hit_recuperacion(r, "apartado") for r in con_respuesta),
        "abstencion_correcta": proporcion(r["abstencion"] for r in sin_respuesta),
        "abstencion_indebida": proporcion(r["abstencion"] for r in con_respuesta),
        "citas_validas": n_validas / n_propuestas if n_propuestas else None,
        "acierto_articulo": proporcion(acierto_cita(r) for r in respondidas),
        "acierto_apartado": proporcion(acierto_cita(r, "apartado") for r in respondidas),
        "latencia_s": media(r["latencia"] for r in validos),
    }
    for metrica in ("faithfulness", "answer_relevancy", "context_precision", "context_recall"):
        resumen[metrica] = media(ragas.get(r["id"], {}).get(metrica) for r in con_respuesta)
    return resumen


# --- Auditoría de actas (Fase 8) y de contratos ----------------------------------------------------
# Las funciones reciben el perfil (audit/perfiles.py): estados, clave de los puntos ("acuerdos",
# "clausulas") y estados que exigen cita. Por defecto, el de las actas.

ESTADOS = list(PERFIL_ACTA.estados)
ESTADOS_OBTENIDOS = ESTADOS + ["revision_humana"]
COBERTURAS = ["cubierta", "no_cubierta", "no_aplica"]


def estado_obtenido(fila):
    """Estado de un acuerdo del informe; la revisión humana cuenta como un estado más."""
    return "revision_humana" if fila["revision_humana"] else fila["estado"]


def alinear(esperados, obtenidos, umbral=0.5):
    """Empareja los acuerdos esperados con los del informe.

    Si hay el mismo número, por orden. Si no (extracción con el modelo), por similitud de texto.
    Devuelve (pares [(esperado, obtenido | None)], obtenidos sin pareja).
    """
    from difflib import SequenceMatcher

    if len(esperados) == len(obtenidos):
        return list(zip(esperados, obtenidos, strict=True)), []
    libres = list(obtenidos)
    pares = []
    for esperado in esperados:
        texto = esperado["texto"].lower()
        candidatos = [(SequenceMatcher(None, texto, o["texto"].lower()).ratio(), i) for i, o in enumerate(libres)]
        similitud, posicion = max(candidatos, default=(0, None))
        if posicion is not None and similitud >= umbral:
            pares.append((esperado, libres.pop(posicion)))
        else:
            pares.append((esperado, None))
    return pares, libres


def estados_obtenidos(perfil=PERFIL_ACTA):
    return [*perfil.estados, "revision_humana"]


def matriz_confusion(pares, perfil=PERFIL_ACTA):
    """{esperado: {obtenido: n}}; un acuerdo no extraído cuenta como "no_extraido"."""
    matriz = {e: {o: 0 for o in estados_obtenidos(perfil) + ["no_extraido"]} for e in perfil.estados}
    for esperado, obtenido in pares:
        matriz[esperado["estado"]][estado_obtenido(obtenido) if obtenido else "no_extraido"] += 1
    return matriz


def metricas_por_estado(matriz):
    """Precisión, recall y F1 de cada estado a partir de la matriz de confusión."""
    resultado = {}
    for estado in matriz:
        aciertos = matriz[estado][estado]
        predichos = sum(matriz[e][estado] for e in matriz)
        reales = sum(matriz[estado].values())
        precision = aciertos / predichos if predichos else None
        recall = aciertos / reales if reales else None
        f1 = (2 * precision * recall / (precision + recall)) if precision and recall else 0.0 if reales else None
        resultado[estado] = {"precision": precision, "recall": recall, "f1": f1, "n": reales}
    return resultado


def acierto_articulo_auditoria(esperado, obtenido, nivel="articulo"):
    """Alguna cita del veredicto es de un artículo clave esperado (None si no se espera artículo).

    nivel="apartado": además, el apartado esperado debe estar entre los del fragmento citado.
    """
    if not esperado["articulos_clave"]:
        return None
    if obtenido is None:
        return False
    return any(coincide(ref, cita, nivel) for ref in esperado["articulos_clave"] for cita in obtenido["citas"])


def comparar_obligaciones(esperadas, obtenidas):
    """Pares (estado esperado, estado obtenido) de las obligaciones no dudosas de un acta."""
    esperado_de = {o: "cubierta" for o in esperadas["cubiertas"]}
    esperado_de |= {o: "no_cubierta" for o in esperadas["no_cubiertas"]}
    esperado_de |= {o: "no_aplica" for o in esperadas.get("no_aplica", [])}  # los contratos no tienen
    return [(esperado_de[o["id"]], o["estado"]) for o in obtenidas if o["id"] in esperado_de]


def resumir_auditoria(actas, perfil=PERFIL_ACTA, apartado=False):
    """Métricas agregadas. actas: lista de (esperado, informe) de una ejecución (actas o contratos).

    apartado=True añade "acierto_apartado" (artículo y apartado clave citados); se usa en los
    contratos, donde casi todo es art. 28 y el acierto por artículo sale alto por construcción.
    """
    clave = perfil.clave_puntos
    pares, sobrantes, pares_obligaciones = [], 0, []
    for esperado, informe in actas:
        p, libres = alinear(esperado[clave], informe[clave])
        pares += p
        sobrantes += len(libres)
        pares_obligaciones += comparar_obligaciones(esperado["obligaciones"], informe["obligaciones"])

    extraidos = [(e, o) for e, o in pares if o is not None]
    matriz = matriz_confusion(pares, perfil)
    con_estado_citado = [o for _, o in extraidos
                         if not o["revision_humana"] and o["estado"] in perfil.estados_con_cita]
    articulos = [a for a in (acierto_articulo_auditoria(e, o) for e, o in pares) if a is not None]
    no_cub_pred = [esp for esp, obt in pares_obligaciones if obt == "no_cubierta"]
    no_cub_real = [obt for esp, obt in pares_obligaciones if esp == "no_cubierta"]
    resumen = {
        clave: len(pares),
        "no_extraidos": len(pares) - len(extraidos),
        "extraidos_de_mas": sobrantes,
        "exactitud": proporcion(o is not None and estado_obtenido(o) == e["estado"] for e, o in pares),
        "revision_humana": proporcion(o["revision_humana"] for _, o in extraidos),
        "por_estado": metricas_por_estado(matriz),
        "matriz": matriz,
        "veredictos_con_cita_valida": proporcion(
            any(c["tipo"] in ("articulado", "anexo") for c in o["citas"]) for o in con_estado_citado),
        "acierto_articulo": proporcion(articulos),
        "omisiones_precision": proporcion(esp == "no_cubierta" for esp in no_cub_pred),
        "omisiones_recall": proporcion(obt == "no_cubierta" for obt in no_cub_real),
        "obligaciones_exactitud": proporcion(esp == obt for esp, obt in pares_obligaciones),
        "no_aplica_exactitud": proporcion(obt == "no_aplica" for esp, obt in pares_obligaciones if esp == "no_aplica"),
    }
    if apartado:
        resumen["acierto_apartado"] = proporcion(
            a for a in (acierto_articulo_auditoria(e, o, "apartado") for e, o in pares) if a is not None)
    return resumen


def estabilidad(informe_a, informe_b, perfil=PERFIL_ACTA):
    """Proporción de puntos y de obligaciones con el mismo resultado en dos ejecuciones de un documento."""
    pares, _ = alinear(informe_a[perfil.clave_puntos], informe_b[perfil.clave_puntos])
    puntos = [o is not None and estado_obtenido(a) == estado_obtenido(o) for a, o in pares]
    estado_b = {o["id"]: o["estado"] for o in informe_b["obligaciones"]}
    obligaciones = [o["estado"] == estado_b.get(o["id"]) for o in informe_a["obligaciones"]]
    return {perfil.clave_puntos: proporcion(puntos), "obligaciones": proporcion(obligaciones)}
