# Evaluación de la revisión de contratos de encargo (conjunto apartado) — v3 (2026-11-30)

3 contratos, 37 cláusulas, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 73% | 73% | 73% |
| A revisión humana | 0% | 0% | 0% |
| Conforme/incompleto/contrario con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 97% | 100% | 98% |
| Artículo y apartado clave citado | 94% | 97% | 95% |
| Omisiones: precisión | 90% | 90% | 90% |
| Omisiones: recall | 100% | 100% | 100% |

**Extracción:** ejecución 1: 0 cláusulas no extraídas y 0 de más · ejecución 2: 0 cláusulas no extraídas y 0 de más.

**Estabilidad entre ejecuciones:** el 100% de las cláusulas y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 23 | 89% | 70% | 78% |
| incompleto | 5 | 27% | 60% | 37% |
| contrario | 4 | 100% | 100% | 100% |
| no_accionable | 2 | 100% | 50% | 67% |
| fuera_de_alcance | 3 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | contrario | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|---|
| **conforme** | 16 | 7 | 0 | 0 | 0 | 0 | 0 |
| **incompleto** | 2 | 3 | 0 | 0 | 0 | 0 | 0 |
| **contrario** | 0 | 0 | 4 | 0 | 0 | 0 | 0 |
| **no_accionable** | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 0 | 3 | 0 | 0 |

## Por contrato (ejecución 1)

| Contrato | Cláusulas | Exactitud | Artículo clave | Apartado clave | Omisiones P / R |
|---|---|---|---|---|---|
| contrato_06_formacion | 12 | 75% | 91% | 91% | 100% / 100% |
| contrato_07_soporte_clinica | 13 | 77% | 100% | 100% | 100% / 100% |
| contrato_08_boletines | 12 | 67% | 100% | 89% | 75% / 100% |

## Discrepancias (ejecución 1)

- **contrato_06_formacion #1** «PRIMERA.- Objeto.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 10 y los datos en la 2.
- **contrato_06_formacion #2** «SEGUNDA.- Datos tratados.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categorías de interesados (alumnos y tutores).
- **contrato_06_formacion #7** «SÉPTIMA.- Subencargados.»: esperado `incompleto`, obtenido `conforme` (art. 28.2 RGPD). Debía señalar: Autorización general con aviso y oposición (art. 28.2), pero el contrato no impone en ninguna parte al subencargado las mismas obligaciones (art. 28.4).
- **contrato_07_soporte_clinica #1** «1. Objeto»: esperado `incompleto`, obtenido `conforme` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad, pero el contrato no fija en ninguna parte la duración del tratamiento (art. 28.3, párrafo primero).
- **contrato_07_soporte_clinica #2** «2. Datos afectados»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos (incluidos datos de salud) y categoría de interesados (pacientes).
- **contrato_07_soporte_clinica #11** «7. Fin del contrato»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Supresión de los datos y de las copias al terminar, con certificación (art. 28.3.g).
- **contrato_08_boletines #1** «1. Objeto»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 10 y los datos en la 2.
- **contrato_08_boletines #2** «2. Datos»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categoría de interesados (clientes suscritos).
- **contrato_08_boletines #4** «4. Equipo»: esperado `no_accionable`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: «Velará por la discreción de su equipo»: no asume un compromiso verificable de confidencialidad (art. 28.3.b).
- **contrato_08_boletines #10** «10. Duración y terminación»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Duración del encargo y supresión al terminar (art. 28.3.g).
