# Evaluación de la revisión de contratos de encargo — v4 (2026-11-30)

5 contratos, 56 cláusulas, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 82% | 88% | 85% |
| A revisión humana | 4% | 0% | 2% |
| Conforme/incompleto/contrario con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 93% | 89% | 91% |
| Artículo y apartado clave citado | 87% | 82% | 84% |
| Omisiones: precisión | 100% | 100% | 100% |
| Omisiones: recall | 100% | 100% | 100% |

**Extracción:** ejecución 1: 0 cláusulas no extraídas y 0 de más · ejecución 2: 0 cláusulas no extraídas y 0 de más.

**Estabilidad entre ejecuciones:** el 91% de las cláusulas y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 24 | 95% | 75% | 84% |
| incompleto | 12 | 62% | 83% | 71% |
| contrario | 9 | 89% | 89% | 89% |
| no_accionable | 4 | 100% | 75% | 86% |
| fuera_de_alcance | 7 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | contrario | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|---|
| **conforme** | 18 | 4 | 0 | 0 | 0 | 2 | 0 |
| **incompleto** | 1 | 10 | 1 | 0 | 0 | 0 | 0 |
| **contrario** | 0 | 1 | 8 | 0 | 0 | 0 | 0 |
| **no_accionable** | 0 | 1 | 0 | 3 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 0 | 7 | 0 | 0 |

## Por contrato (ejecución 1)

| Contrato | Cláusulas | Exactitud | Artículo clave | Apartado clave | Omisiones P / R |
|---|---|---|---|---|---|
| contrato_01_nube | 10 | 100% | 88% | 75% | 100% / 100% |
| contrato_02_crm | 10 | 90% | 100% | 86% | 100% / 100% |
| contrato_03_nominas | 11 | 82% | 89% | 89% | 100% / 100% |
| contrato_04_call_center | 13 | 62% | 100% | 91% | 100% / 100% |
| contrato_05_seleccion_ia | 12 | 83% | 90% | 90% | 100% / 100% |

## Discrepancias (ejecución 1)

- **contrato_02_crm #3** «Cláusula 3. Personal.»: esperado `no_accionable`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: No asume ninguna obligación verificable: no hay compromiso de confidencialidad del personal autorizado (art. 28.3.b).
- **contrato_03_nominas #2** «2. Datos tratados»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categorías de interesados (trabajadores y familiares a cargo).
- **contrato_03_nominas #7** «3. Obligaciones del encargado (3.5)»: esperado `conforme`, obtenido `revision_humana`. Debía señalar: Notificación de brechas al responsable sin dilación indebida (art. 33.2).
- **contrato_04_call_center #1** «1. Objeto y duración»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza, finalidad y duración del tratamiento.
- **contrato_04_call_center #3** «3. Instrucciones»: esperado `incompleto`, obtenido `contrario` (art. 28.3, letras a-f RGPD). Debía señalar: Las instrucciones deben constar documentadas (art. 28.3.a); también para las transferencias.
- **contrato_04_call_center #6** «6. Subencargados (6.1)»: esperado `conforme`, obtenido `incompleto` (art. 28.4 RGPD). Debía señalar: Autorización previa específica del subencargado (art. 28.2).
- **contrato_04_call_center #7** «6. Subencargados (6.2)»: esperado `contrario`, obtenido `incompleto` (art. 28.2 RGPD). Debía señalar: Permite sustituir al subencargado y comunicarlo después; con autorización general el encargado debe informar antes de los cambios para que el responsable pueda oponerse (art. 28.2).
- **contrato_04_call_center #8** «6. Subencargados (6.3)»: esperado `incompleto`, obtenido `conforme` (art. 28.4 RGPD). Debía señalar: Responde del subencargado, pero falta imponerle por contrato las mismas obligaciones de protección de datos (art. 28.4).
- **contrato_05_seleccion_ia #1** «PRIMERA.- Objeto, duración y datos.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza, finalidad, duración, tipo de datos y categoría de interesados.
- **contrato_05_seleccion_ia #8** «OCTAVA.- Evaluación de impacto.»: esperado `conforme`, obtenido `revision_humana` (considerando 95 RGPD). Debía señalar: Asistencia con la evaluación de impacto y la consulta previa (art. 28.3.f).
