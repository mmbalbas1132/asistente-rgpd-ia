# Evaluación de la auditoría de actas (2026-11-29)

6 actas, 36 acuerdos, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 83% | 78% | 81% |
| A revisión humana | 8% | 8% | 8% |
| Conforme/incompleto con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 71% | 75% | 73% |
| Omisiones: precisión | 97% | 97% | 97% |
| Omisiones: recall | 96% | 96% | 96% |
| No aplica correcto | 100% | 100% | 100% |

**Extracción:** ejecución 1: 0 acuerdos no extraídos y 1 de más · ejecución 2: 0 acuerdos no extraídos y 1 de más.

**Estabilidad entre ejecuciones:** el 95% de los acuerdos y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 12 | 90% | 75% | 82% |
| incompleto | 12 | 82% | 75% | 78% |
| no_accionable | 7 | 100% | 100% | 100% |
| fuera_de_alcance | 5 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|
| **conforme** | 9 | 2 | 0 | 0 | 1 | 0 |
| **incompleto** | 1 | 9 | 0 | 0 | 2 | 0 |
| **no_accionable** | 0 | 0 | 7 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 5 | 0 | 0 |

## Por acta (ejecución 1)

| Acta | Acuerdos | Exactitud | Artículo clave | Omisiones P / R |
|---|---|---|---|---|
| acta_01_proveedores | 7 | 100% | 67% | 100% / 100% |
| acta_02_rrhh_ia | 6 | 83% | 100% | 88% / 100% |
| acta_03_brecha | 7 | 86% | 75% | 100% / 92% |
| acta_04_dpo_eipd | 6 | 67% | 50% | 100% / 100% |
| acta_05_chatbot | 6 | 83% | 50% | 100% / 87% |
| acta_06_marketing_narrativa | 4 | 75% | 100% | 100% / 100% |

## Discrepancias (ejecución 1)

- **acta_02_rrhh_ia #6** «Impartir al personal de RR. HH. que use la herramienta de selección una formación en IA adaptada a sus conocimientos y al contexto de uso.»: esperado `conforme`, obtenido `incompleto` (art. 4.1 Reglamento de IA, considerando 91 Reglamento de IA). Debía señalar: Medida de alfabetización en IA del art. 4.
- **acta_03_brecha #4** «Comunicar la brecha a los clientes afectados.»: esperado `incompleto`, obtenido `revision_humana` (considerando 86 RGPD). Debía señalar: Solo es obligatoria si hay alto riesgo; debe hacerse sin dilación indebida, en lenguaje claro y con el contenido mínimo (art. 34.2); valorar las excepciones del 34.3.
- **acta_04_dpo_eipd #2** «Realizar una evaluación de impacto relativa a la protección de datos antes de implantar el control de acceso por huella dactilar de los empleados.»: esperado `conforme`, obtenido `incompleto` (art. 35.1 RGPD, art. 35.7 RGPD). Debía señalar: La evaluación se hace antes del tratamiento, como exige el art. 35.1.
- **acta_04_dpo_eipd #4** «Elaborar el registro de actividades de tratamiento con los datos de contacto del responsable y del delegado de protección de datos, los fines, las categorías de interesados y de datos, los destinatarios, las transferencias internacionales, los plazos de supresión y las medidas de seguridad.»: esperado `conforme`, obtenido `revision_humana`. Debía señalar: Incluye el contenido del art. 30.1.
- **acta_05_chatbot #3** «Usar el chatbot también para decidir automáticamente qué clientes reciben un crédito.»: esperado `incompleto`, obtenido `revision_humana` (considerando 71 RGPD, considerando 71 RGPD). Debía señalar: La evaluación de solvencia es de alto riesgo (anexo III, punto 5); hay que cumplir las obligaciones del despliegue y las garantías frente a decisiones automatizadas (art. 22 RGPD).
- **acta_06_marketing_narrativa #3** «Incluir en el formulario quién es el responsable, para qué se usarán los datos y cómo ejercer los derechos.»: esperado `incompleto`, obtenido `conforme` (art. 11.2 LOPDGDD). Debía señalar: Con la información por capas (art. 11 LOPDGDD) el acuerdo cubre la información básica, pero falta indicar una dirección electrónica u otro medio para acceder al resto de la información del art. 13 RGPD (base jurídica, plazo de conservación, derecho a reclamar...).
