# Evaluación de la revisión de contratos de encargo (conjunto de control) — v2 (2026-11-30)

3 contratos, 35 cláusulas, 2 ejecuciones de cada una; modelo gpt-4o.

## Métricas

| Métrica | Ejecución 1 | Ejecución 2 | Media |
|---|---|---|---|
| Exactitud del estado | 60% | 66% | 63% |
| A revisión humana | 0% | 0% | 0% |
| Conforme/incompleto/contrario con cita válida | 100% | 100% | 100% |
| Artículo clave citado | 97% | 97% | 97% |
| Artículo y apartado clave citado | 90% | 90% | 90% |
| Omisiones: precisión | 90% | 90% | 90% |
| Omisiones: recall | 90% | 90% | 90% |

**Extracción:** ejecución 1: 0 cláusulas no extraídas y 0 de más · ejecución 2: 0 cláusulas no extraídas y 0 de más.

**Estabilidad entre ejecuciones:** el 94% de las cláusulas y el 100% de las obligaciones obtienen el mismo resultado.

## Por estado (ejecución 1)

| Estado | n | Precisión | Recall | F1 |
|---|---|---|---|---|
| conforme | 20 | 100% | 50% | 67% |
| incompleto | 5 | 24% | 80% | 36% |
| contrario | 4 | 75% | 75% | 75% |
| no_accionable | 3 | 100% | 33% | 50% |
| fuera_de_alcance | 3 | 100% | 100% | 100% |

## Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido)

| Esperado \ Obtenido | conforme | incompleto | contrario | no_accionable | fuera_de_alcance | revision_humana | no_extraido |
|---|---|---|---|---|---|---|---|
| **conforme** | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| **incompleto** | 0 | 4 | 1 | 0 | 0 | 0 | 0 |
| **contrario** | 0 | 1 | 3 | 0 | 0 | 0 | 0 |
| **no_accionable** | 0 | 2 | 0 | 1 | 0 | 0 | 0 |
| **fuera_de_alcance** | 0 | 0 | 0 | 0 | 3 | 0 | 0 |

## Por contrato (ejecución 1)

| Contrato | Cláusulas | Exactitud | Artículo clave | Apartado clave | Omisiones P / R |
|---|---|---|---|---|---|
| contrato_09_reservas_hotel | 12 | 50% | 100% | 100% | 100% / 100% |
| contrato_10_app_gimnasio | 11 | 73% | 90% | 80% | 80% / 100% |
| contrato_11_videovigilancia | 12 | 58% | 100% | 89% | 100% / 75% |

## Discrepancias (ejecución 1)

- **contrato_09_reservas_hotel #1** «PRIMERA.- Objeto.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 10 y los datos en la 2.
- **contrato_09_reservas_hotel #2** «SEGUNDA.- Datos.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos y categorías de interesados (huéspedes y acompañantes).
- **contrato_09_reservas_hotel #4** «CUARTA.- Reserva.»: esperado `no_accionable`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: «Valora la reserva de su plantilla»: no asume ningún compromiso verificable de confidencialidad (art. 28.3.b).
- **contrato_09_reservas_hotel #5** «QUINTA.- Seguridad.»: esperado `conforme`, obtenido `incompleto` (art. 28.2, letras a-f LOPDGDD, art. 32.1 RGPD). Debía señalar: Remite a las medidas del art. 32 en función del riesgo (art. 28.3.c).
- **contrato_09_reservas_hotel #10** «DÉCIMA.- Duración y fin del encargo.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Duración y supresión al terminar: fijar una de las opciones del art. 28.3.g es conforme.
- **contrato_09_reservas_hotel #11** «UNDÉCIMA.- Obligaciones del responsable.»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Obligaciones y derechos del responsable (art. 28.3, párrafo primero).
- **contrato_10_app_gimnasio #1** «1. Objeto y duración»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Objeto, duración, naturaleza y finalidad (art. 28.3, párrafo primero).
- **contrato_10_app_gimnasio #3** «3. Obligaciones del encargado (3.1)»: esperado `incompleto`, obtenido `contrario` (art. 28.3, letras a-f RGPD). Debía señalar: Instrucciones por teléfono: no excluye documentarlas, pero no constan documentadas (art. 28.3.a).
- **contrato_10_app_gimnasio #7** «4. Subencargados (4.1)»: esperado `conforme`, obtenido `incompleto` (art. 28.4 RGPD). Debía señalar: Autorización previa específica (art. 28.2); el traslado de obligaciones está en la 4.2.
- **contrato_11_videovigilancia #1** «1. Objeto»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD). Debía señalar: Objeto, naturaleza y finalidad; la duración está en la cláusula 9 y los interesados en la 2.
- **contrato_11_videovigilancia #2** «2. Imágenes tratadas»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras a-f RGPD, art. 28.3, letras a-f RGPD). Debía señalar: Tipo de datos (imágenes) y categorías de interesados (clientes, proveedores y empleados).
- **contrato_11_videovigilancia #4** «4. Custodia»: esperado `no_accionable`, obtenido `incompleto` (art. 28.1 LOPDGDD). Debía señalar: «Máxima diligencia en la custodia»: no asume ninguna obligación verificable.
- **contrato_11_videovigilancia #7** «7. Proveedor de almacenamiento»: esperado `contrario`, obtenido `incompleto` (art. 28.3, letras a-f RGPD). Debía señalar: Permite cambiar de subencargado y comunicarlo después; el art. 28.2 exige informar antes de los cambios para que el responsable pueda oponerse.
- **contrato_11_videovigilancia #9** «9. Duración y entrega final»: esperado `conforme`, obtenido `incompleto` (art. 28.3, letras g-h RGPD). Debía señalar: Duración y entrega de las grabaciones sin conservar copia: fijar una de las opciones del art. 28.3.g es conforme.
