# Evaluación de la revisión de contratos de encargo (conjunto apartado) — v2 (2026-11-30)

3 contratos, 37 cláusulas, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 70% | 73% | 72% |
| A revisión humana | 0% | 0% | 0% |
| Conforme/incompleto/contrario con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 100% | 100% | 100% |
| Artículo y apartado clave citado | 97% | 97% | 97% |
| Omisiones: precisión | 90% | 90% | 90% |
| Omisiones: recall | 100% | 100% | 100% |

**Extracción:** ejecución 1: 0 cláusulas no extraídas y 0 de más · ejecución 2: 0 cláusulas no extraídas y 0 de más.

**Estabilidad entre ejecuciones:** el 97% de las cláusulas y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 23 | 93% | 61% | 74% |
| incompleto | 5 | 29% | 80% | 42% |
| contrario | 4 | 100% | 100% | 100% |
| no_accionable | 2 | 100% | 50% | 67% |
| fuera_de_alcance | 3 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | contrario | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|---|
| **conforme** | 14 | 9 | 0 | 0 | 0 | 0 | 0 |
| **incompleto** | 1 | 4 | 0 | 0 | 0 | 0 | 0 |
| **contrario** | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| **no_accionable** | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 0 | 3 | 0 | 0 |

## Por contrato (ejecución 1)

| Contrato | Cláusulas | Exactitud | Artículo clave | Apartado clave | Omisiones P / R |
|---|---|---|---|---|---|
| contrato_06_formacion | 12 | 67% | 100% | 100% | 100% / 100% |
| contrato_07_soporte_clinica | 13 | 77% | 100% | 100% | 100% / 100% |
| contrato_08_boletines | 12 | 67% | 100% | 89% | 75% / 100% |

## Discrepancias (ejecución 1)

- **contrato_06_formacion #1** «PRIMERA.- Objeto.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 10 y los datos en la 2.
- **contrato_06_formacion #2** «SEGUNDA.- Datos tratados.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categorías de interesados (alumnos y tutores).
- **contrato_06_formacion #3** «TERCERA.- Instrucciones.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras g-h RGPD). Debía señalar: Instrucciones documentadas (art. 28.3.a); las transferencias se regulan en la cláusula 4.
- **contrato_06_formacion #7** «SÉPTIMA.- Subencargados.»: esperado `incompleto`, obtenido `conforme` (art. 28.2 RGPD). Debía señalar: Autorización general con aviso y oposición (art. 28.2), pero el contrato no impone en ninguna parte al subencargado las mismas obligaciones (art. 28.4).
- **contrato_07_soporte_clinica #2** «2. Datos afectados»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos (incluidos datos de salud) y categoría de interesados (pacientes).
- **contrato_07_soporte_clinica #7** «4. Seguridad»: esperado `conforme`, obtenido `incompleto` (art. 32.1 RGPD). Debía señalar: Medidas concretas y remisión a las apropiadas al riesgo del art. 32 (art. 28.3.c).
- **contrato_07_soporte_clinica #11** «7. Fin del contrato»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Supresión de los datos y de las copias al terminar, con certificación (art. 28.3.g).
- **contrato_08_boletines #1** «1. Objeto»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 10 y los datos en la 2.
- **contrato_08_boletines #2** «2. Datos»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categoría de interesados (clientes suscritos).
- **contrato_08_boletines #4** «4. Equipo»: esperado `no_accionable`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: «Velará por la discreción de su equipo»: no asume un compromiso verificable de confidencialidad (art. 28.3.b).
- **contrato_08_boletines #10** «10. Duración y terminación»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Duración del encargo y supresión al terminar (art. 28.3.g).
