# Evaluación de preguntas y respuestas (2026-11-29)

30 preguntas (22 con respuesta en el corpus y 8 sin ella). Respuestas: gpt-4o; juez de Ragas: gpt-4o; 5 fragmentos por pregunta.

## Por configuración

| Configuración | Hit@5 (artículo) | Context precision | Context recall | Faithfulness | Answer relevancy | Abstención correcta | Abstención indebida | Citas válidas | Artículo citado correcto | Latencia (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| vectorial | 95% | 0.86 | 0.89 | 0.97 | 0.85 | 88% | 5% | 100% | 100% | 4.15 |
| hibrido | 91% | 0.81 | 0.89 | 0.96 | 0.83 | 88% | 9% | 100% | 100% | 4.00 |
| hibrido_rerank | 100% | 0.97 | 1.00 | 0.98 | 0.84 | 88% | 0% | 100% | 100% | 12.20 |

## Por categoría (hibrido_rerank)

| Categoría | Hit@5 (artículo) | Context precision | Context recall | Faithfulness | Answer relevancy | Abstención correcta | Abstención indebida | Citas válidas | Artículo citado correcto | Latencia (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| conceptual | 100% | 0.97 | 1.00 | 1.00 | 0.89 | — | 0% | 100% | 100% | 12.37 |
| literal | 100% | 0.95 | 1.00 | 0.98 | 0.66 | — | 0% | 100% | 100% | 12.42 |
| multinorma | 100% | 0.92 | 1.00 | 1.00 | 0.98 | — | 0% | 100% | 100% | 12.17 |
| premisa_falsa | 100% | 1.00 | 1.00 | 0.79 | 0.66 | — | 0% | 100% | 100% | 11.67 |
| ria | 100% | 1.00 | 1.00 | 1.00 | 0.87 | — | 0% | 100% | 100% | 14.51 |
| sin_respuesta | — | — | — | — | — | 88% | — | 100% | — | 10.92 |
