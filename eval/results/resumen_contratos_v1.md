# Evaluación de la revisión de contratos de encargo (2026-11-30)

> **Versión 1 (línea base).** Prompt del veredicto sin el criterio de juzgar cada cláusula solo por lo que regula; se añadió en la versión 2 (ver `resumen_contratos.md`). Los informes de cada ejecución no se versionan.

5 contratos, 56 cláusulas, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 77% | 75% | 76% |
| A revisión humana | 0% | 4% | 2% |
| Conforme/incompleto/contrario con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 93% | 91% | 92% |
| Artículo y apartado clave citado | 84% | 82% | 83% |
| Omisiones: precisión | 100% | 100% | 100% |
| Omisiones: recall | 93% | 93% | 93% |

**Extracción:** ejecución 1: 0 cláusulas no extraídas y 0 de más · ejecución 2: 0 cláusulas no extraídas y 0 de más.

**Estabilidad entre ejecuciones:** el 91% de las cláusulas y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 24 | 100% | 62% | 77% |
| incompleto | 12 | 48% | 92% | 63% |
| contrario | 9 | 88% | 78% | 82% |
| no_accionable | 4 | 100% | 75% | 86% |
| fuera_de_alcance | 7 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | contrario | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|---|
| **conforme** | 15 | 9 | 0 | 0 | 0 | 0 | 0 |
| **incompleto** | 0 | 11 | 1 | 0 | 0 | 0 | 0 |
| **contrario** | 0 | 2 | 7 | 0 | 0 | 0 | 0 |
| **no_accionable** | 0 | 1 | 0 | 3 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 0 | 7 | 0 | 0 |

## Por contrato (ejecución 1)

| Contrato | Cláusulas | Exactitud | Artículo clave | Apartado clave | Omisiones P / R |
|---|---|---|---|---|---|
| contrato_01_nube | 10 | 70% | 88% | 75% | 100% / 100% |
| contrato_02_crm | 10 | 80% | 86% | 71% | 100% / 83% |
| contrato_03_nominas | 11 | 82% | 100% | 89% | 100% / 100% |
| contrato_04_call_center | 13 | 69% | 100% | 91% | 100% / 100% |
| contrato_05_seleccion_ia | 12 | 83% | 90% | 90% | 100% / 100% |

## Discrepancias (ejecución 1)

- **contrato_01_nube #1** «PRIMERA.- Objeto, naturaleza, finalidad y duración.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras g-h RGPD). Debía señalar: Recoge objeto, naturaleza, finalidad y duración del tratamiento (art. 28.3, párrafo primero).
- **contrato_01_nube #3** «TERCERA.- Obligaciones y derechos del responsable.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Recoge las obligaciones y derechos del responsable (art. 28.3, párrafo primero).
- **contrato_01_nube #4** «CUARTA.- Obligaciones del encargado.»: esperado `conforme`, obtenido `incompleto` (art. 28.2 RGPD, art. 28.2 RGPD). Debía señalar: Recoge las letras a), b), c), e) y f) del art. 28.3 y la notificación de brechas sin dilación indebida (art. 33.2). Lo que no regula esta cláusula (aviso de instrucciones ilícitas) es una omisión de la checklist, no un defecto de la cláusula.
- **contrato_02_crm #3** «Cláusula 3. Personal.»: esperado `no_accionable`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: No asume ninguna obligación verificable: no hay compromiso de confidencialidad del personal autorizado (art. 28.3.b).
- **contrato_02_crm #7** «Cláusula 7. Incidentes de seguridad.»: esperado `contrario`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Condiciona la notificación a que termine su investigación interna; el art. 33.2 exige notificar sin dilación indebida.
- **contrato_03_nominas #2** «2. Datos tratados»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categorías de interesados (trabajadores y familiares a cargo).
- **contrato_03_nominas #7** «3. Obligaciones del encargado (3.5)»: esperado `conforme`, obtenido `incompleto` (art. 33.3 RGPD). Debía señalar: Notificación de brechas al responsable sin dilación indebida (art. 33.2).
- **contrato_04_call_center #1** «1. Objeto y duración»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza, finalidad y duración del tratamiento.
- **contrato_04_call_center #3** «3. Instrucciones»: esperado `incompleto`, obtenido `contrario` (art. 28.3, letras a-f RGPD). Debía señalar: Las instrucciones deben constar documentadas (art. 28.3.a); también para las transferencias.
- **contrato_04_call_center #6** «6. Subencargados (6.1)»: esperado `conforme`, obtenido `incompleto` (art. 28.4 RGPD). Debía señalar: Autorización previa específica del subencargado (art. 28.2).
- **contrato_04_call_center #7** «6. Subencargados (6.2)»: esperado `contrario`, obtenido `incompleto` (art. 28.2 RGPD). Debía señalar: Permite sustituir al subencargado y comunicarlo después; con autorización general el encargado debe informar antes de los cambios para que el responsable pueda oponerse (art. 28.2).
- **contrato_05_seleccion_ia #1** «PRIMERA.- Objeto, duración y datos.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD, art. 28.3, letras g-h RGPD, art. 28.3, letras g-h RGPD). Debía señalar: Objeto, naturaleza, finalidad, duración, tipo de datos y categoría de interesados.
- **contrato_05_seleccion_ia #7** «SÉPTIMA.- Derechos de los candidatos.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Asistencia para atender los derechos de los interesados, incluido el del art. 22 (art. 28.3.e).
