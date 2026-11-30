# Defensa técnica — Asistente RGPD + Reglamento de IA

> Guía para explicar y defender el proyecto en una entrevista técnica: qué hace, cómo está construido,
> por qué se tomó cada decisión, qué dicen las métricas, dónde falla y qué haría después.
> Las cifras están sacadas de `eval/results/` y del propio código; cada sección indica dónde mirar.
>
> **Nota:** las secciones 1 a 15 son el documento de la defensa del 30-11-2026 y se conservan tal como se
> presentaron (dos modos, 178 tests, 92 % de cobertura). La ampliación posterior, la revisión de
> contratos de encargo y la carga de documentos en PDF, está en la
> [sección 16](#16-ampliación-posterior-revisión-de-contratos-de-encargo).

---

## Índice

1. [El proyecto en 30 segundos, 2 minutos y 5 minutos](#1-el-proyecto-en-30-segundos-2-minutos-y-5-minutos)
2. [El problema y la tesis](#2-el-problema-y-la-tesis)
3. [Qué hace (los dos modos)](#3-qué-hace-los-dos-modos)
4. [Arquitectura de punta a punta](#4-arquitectura-de-punta-a-punta)
5. [Componente a componente](#5-componente-a-componente)
6. [Las seis reglas de diseño](#6-las-seis-reglas-de-diseño)
7. [Evaluación: cómo se mide y qué sale](#7-evaluación-cómo-se-mide-y-qué-sale)
8. [Calidad de ingeniería](#8-calidad-de-ingeniería)
9. [Cómo se construyó](#9-cómo-se-construyó)
10. [Limitaciones (dichas antes de que las pregunten)](#10-limitaciones-dichas-antes-de-que-las-pregunten)
11. [Qué haría a continuación](#11-qué-haría-a-continuación)
12. [Preguntas probables y cómo responderlas](#12-preguntas-probables-y-cómo-responderlas)
13. [Chuleta de cifras](#13-chuleta-de-cifras)
14. [Glosario](#14-glosario)
15. [Guion de demo](#15-guion-de-demo)
16. [Ampliación posterior: revisión de contratos de encargo](#16-ampliación-posterior-revisión-de-contratos-de-encargo)

---

## 1. El proyecto en 30 segundos, 2 minutos y 5 minutos

### 30 segundos (el *pitch*)

> "Es un asistente de cumplimiento normativo sobre el RGPD, la LOPDGDD y el Reglamento Europeo de IA.
> Responde preguntas con citas literales de la norma y audita actas de reuniones. Lo importante no es
> que use RAG, sino que **no alucina de forma demostrable**: cada cita se comprueba en código contra el
> texto oficial, y si no hay respaldo, el sistema dice 'no consta'. En la evaluación, de 158 citas
> propuestas por el modelo, ninguna inventada llegó al usuario."

### 2 minutos

Añade al *pitch*:

- **Corpus oficial y versionado**: textos consolidados de EUR-Lex (API Cellar) y del BOE (API de datos
  abiertos), troceados por artículo y apartado (1784 fragmentos). Así una cita llega a "art. 33.1 RGPD",
  no a "página 52".
- **Recuperación híbrida medida**: MultiQuery + BM25 propio + vectorial, fusión RRF y re-ranking con un
  cross-encoder local. El re-ranking sube el *hit@5* del 95 % al 100 %.
- **Salida estructurada + validación en código**: el LLM devuelve un objeto Pydantic con citas; un
  validador comprueba que el texto existe literalmente en el fragmento y que el artículo y el apartado
  coinciden con los metadatos. La abstención también se decide en código.
- **Auditoría de actas con LangGraph**: revisa cada acuerdo en paralelo con cuatro veredictos cerrados,
  manda a revisión humana lo que no puede respaldar y comprueba 21 obligaciones de una lista curada.
- **Evaluación propia + Ragas**, 178 tests sin llamadas a APIs, 92 % de cobertura y CI.

### 5 minutos

Lo anterior + una demo (sección 15) + **una limitación honesta** (la de las cookies, sección 10): es lo
que más credibilidad da.

---

## 2. El problema y la tesis

**Problema.** Los LLM se inventan cosas con total seguridad. En un dominio legal, una cita inventada es
peor que no tener respuesta: alguien puede tomar una decisión de cumplimiento basándose en un artículo
que no dice eso.

**Tesis del proyecto.** No basta con pedirle al modelo en el prompt que "no se invente nada". Hay que:

1. Darle **solo** texto oficial, bien troceado y bien recuperado.
2. Obligarle a devolver una **estructura** (respuesta + citas con fragmento, norma, artículo, apartado y
   texto literal).
3. **Verificar en código** cada cita y **decidir en código** cuándo abstenerse.
4. **Medirlo** con un conjunto de evaluación que incluya preguntas sin respuesta.

La frase para la entrevista: *"El prompt pide; el código garantiza."*

---

## 3. Qué hace (los dos modos)

| Modo | Entrada | Salida |
|---|---|---|
| **Preguntas y respuestas** | "¿En cuánto tiempo hay que notificar una brecha?" | Respuesta + citas validadas (art. 33.1 RGPD, con el texto resaltado dentro del fragmento) + confianza, o "No consta en la normativa consultada". |
| **Auditoría de actas** | Acta en texto (o audio/vídeo que se transcribe con Whisper) | Un veredicto por acuerdo (`conforme`, `incompleto`, `no_accionable`, `fuera_de_alcance`) con citas y "qué falta", más el estado de 21 obligaciones curadas (`cubierta`, `no_cubierta`, `no_aplica`). |

Opcional en el modo preguntas: **respaldo web** con Tavily, limitado a dominios oficiales y mostrado en
un bloque aparte "no verificado".

Interfaz en Streamlit (`app.py`) con dos pestañas; también hay CLI para la auditoría.

---

## 4. Arquitectura de punta a punta

```
OFFLINE (ingesta)
  EUR-Lex (API Cellar) + BOE (API) ──► parseo HTML/XML (artículo → apartado → letra)
      ──► 1784 chunks con metadatos ──┬─► Chroma (text-embedding-3-large)
                                      └─► chunks.jsonl (para BM25, con tokens de referencia)

ONLINE (pregunta)
  pregunta ──► MultiQuery (original + 3 variantes, gpt-4o-mini)
           ──► por cada variante: BM25 k=20 + vectorial k=20 ──► EnsembleRetriever (RRF)
           ──► fusión RRF entre variantes ──► 20 candidatos
           ──► cross-encoder bge-reranker-v2-m3 con la pregunta ORIGINAL ──► 5 fragmentos
           ──► gpt-4o con salida estructurada ──► Respuesta{respuesta, encontrado, confianza, citas[]}
           ──► citations.validar_respuesta ──► ResultadoConsulta (respuesta + citas válidas, o abstención)
           ──► (opcional) Tavily en dominios oficiales, bloque aparte

AUDITORÍA (LangGraph)
  acta ──► extraer_acuerdos (lista numerada tal cual, o extracción estructurada)
       ──► Send: revisar_acuerdo × N  ‖  comprobar_checklist        (en paralelo)
       ──► generar_informe (Markdown + JSON)
```

Mapa de módulos (`asistente_rgpd_ia/`):

| Módulo | Responsabilidad |
|---|---|
| `config.py` | Fuentes, modelos y todos los parámetros (k, top-n, tamaños de chunk...). |
| `parseo.py` | HTML de EUR-Lex y XML del BOE → estructura común `Articulo / apartados / Segmento`. |
| `ingest.py` | Troceado por artículo y apartado, `chunks.jsonl` e indexación en Chroma. |
| `retrieval.py` | BM25 propio, tokenizador, RRF, MultiQuery con RRF, re-ranker, composición por modos. |
| `prompts.py` | Plantillas (RAG, MultiQuery, extracción, veredicto, checklist). |
| `schemas.py` | Modelos Pydantic (lo que genera el LLM) y dataclasses (lo que genera el código). |
| `chain.py` | Cadena LCEL: recuperación única → generación estructurada → validación. |
| `citations.py` | Validación de citas y decisión de abstención. |
| `web_fallback.py` | Cuándo y cómo consultar Tavily; filtro de dominios en código. |
| `presentacion.py` | Resaltado y textos de la UI, sin depender de Streamlit (testeable). |
| `evaluacion.py` | Métricas propias como funciones puras. |
| `audit/graph.py` | Grafo de auditoría y reglas 3 y 4 en código. |
| `audit/report.py` | Informe Markdown/JSON. |
| `audit/checklist.yaml` | 21 obligaciones con su artículo (verificadas contra el corpus por un test). |
| `audit/procesador_reuniones.py` | Transcripción con Whisper y extracción de acuerdos. |

---

## 5. Componente a componente

### 5.1 Corpus (`data/`, `scripts/descargar_corpus.py`)

- **Fuentes**: RGPD consolidado (incluye correcciones de errores), Reglamento de IA consolidado a
  27-07-2026 (incluye la modificación del Reglamento (UE) 2026/1744), LOPDGDD consolidada del BOE.
  Los considerandos se toman de los textos originales del Diario Oficial porque los consolidados no los
  traen.
- **Por qué HTML/XML y no PDF**: EUR-Lex trae identificadores ELI (`art_33`, `rct_85`, `anx_III`) y el
  BOE viene por bloques. Trocear por estructura es fiable; con PDF no.
- **Por qué consolidados**: el RGPD original tiene erratas corregidas después — **26 artículos difieren**
  (p. ej. el art. 3.2 decía "residan" y ahora "se encuentren"). Si validas citas literales, la versión
  del texto importa.
- **Por qué la API Cellar**: la web de EUR-Lex tiene un reto anti-bot (AWS WAF) que exige JavaScript.
  La API REST oficial de la Oficina de Publicaciones permite negociar formato e idioma con cabeceras.
- **Trazabilidad**: `data/corpus/fuentes.json` registra origen, fecha y huella sha256 de cada fichero;
  el corpus va versionado en git sin modificar.

### 5.2 Parseo y troceado (`parseo.py`, `ingest.py`)

- Cada parser devuelve `Articulo`s: unidades que **nunca se mezclan** (artículo, disposición, anexo,
  considerando, preámbulo), con sus apartados y segmentos ("a)", "b)").
- Reglas de troceado (`config.py`):
  - La unidad base es el **apartado**.
  - Si un apartado supera 2000 caracteres, se parte por letras (o párrafos) y **se repite la frase de
    entrada** ("...estipulará, en particular, que el encargado:") en cada trozo, para que no pierda el
    sentido.
  - Apartados consecutivos de menos de 150 caracteres se agrupan dentro del mismo artículo
    (metadato `apartado: "1-3"`).
  - Cada chunk empieza con una línea de encabezado ("RGPD · Artículo 33. Notificación... · Apartado 1")
    que ayuda a la búsqueda, pero **no se puede citar**: la validación busca solo en el cuerpo.
- Metadatos: `norma`, `articulo`, `apartado`, `letras`, `tipo` (articulado / anexo / considerando /
  preámbulo), `url`. Son la base de la validación de citas.
- Ids estables en Chroma: reindexar no duplica.

**Pregunta típica:** *¿por qué no RecursiveCharacterTextSplitter?* → Porque corta por caracteres sin
respetar la estructura: un chunk podría mezclar el final del art. 32 con el principio del 33 y entonces
no puedes atribuir una cita a un artículo concreto. El troceado estructural es lo que hace posible la
validación por metadatos.

### 5.3 Recuperación (`retrieval.py`)

Tres modos comparables (`vectorial`, `hibrido`, `hibrido_rerank`), todos entregan **5 fragmentos** al
modelo para que la comparación sea justa.

1. **MultiQuery con RRF** (`MultiQueryRRF`): `gpt-4o-mini` genera 3 variantes (sinónimos jurídicos,
   coloquial vs. técnico); se busca con ellas y con la original. La clase de LangChain une las listas sin
   orden; la mía las **fusiona con RRF**, así tiene sentido quedarse con los 20 primeros antes del
   re-ranking.
2. **BM25 propio** sobre `rank-bm25`:
   - Tokenizador propio: minúsculas, sin tildes, palabras vacías propias (incluidas "artículo",
     "apartado"...) y un patrón que conserva referencias como `28.3`, `5.1.e` o `4a`.
   - **Tokens de referencia** en cada chunk: `28`, `28.3`, `28.3.a`, `rgpd:28.3`... Las letras se sacan
     del propio texto. Si la consulta nombra una norma ("art. 28.3 RGPD"), se añade `rgpd:28.3` para
     preferir el RGPD frente al Reglamento de IA, que también tiene un art. 28.
   - Por qué propio: `BM25Retriever` vive en `langchain-community` (en retirada) y no permitía este
     tokenizador.
3. **Vectorial**: Chroma con `text-embedding-3-large`, k=20.
4. **Fusión**: `EnsembleRetriever` (RRF ponderado 0.5/0.5). RRF: cada documento suma `1/(c + posición)`
   en cada lista, con `c = 60`. Ventaja: no hay que normalizar puntuaciones de escalas distintas (BM25 vs.
   coseno).
5. **Re-ranking**: cross-encoder `BAAI/bge-reranker-v2-m3` local en CPU, puntúa los 20 pares
   (pregunta **original**, fragmento) y se queda con 5.
   - Lotes de 4 pares: con lotes grandes cada par se rellena hasta el más largo; medido ~6 s frente a
     ~10 s para 20 pares.
   - Un `threading.Lock` serializa el cross-encoder: en la auditoría hay revisiones en paralelo, y que
     compitan por los núcleos de la CPU es más lento que hacerlas en serie.
   - Se carga una vez (`@cache`) y primero intenta la caché local sin red.

**Por qué híbrido**: los embeddings fallan con referencias exactas ("art. 28.3", "72 horas"); BM25 las
encuentra. **Pero** la evaluación mostró que el híbrido *sin* re-ranking es peor que el vectorial (91 %
vs 95 % de hit@5): BM25 aporta ruido (p. ej. "art. 34 LOPDGDD" se llena de fragmentos del art. 34 del
RGPD). El cross-encoder es quien pone arriba el candidato correcto. **Esto es un buen momento de
entrevista: la intuición decía "híbrido mejor", los datos dijeron "solo con re-ranking".**

### 5.4 Generación con salida estructurada (`chain.py`, `schemas.py`, `prompts.py`)

- `ChatOpenAI(gpt-4o, temperature=0).with_structured_output(Respuesta)` (JSON Schema estricto).
- `Respuesta = {respuesta, encontrado, confianza: alta|media|baja, citas: [Cita]}`;
  `Cita = {fragmento, norma, articulo, apartado, texto_literal}`.
- Las descripciones de los campos Pydantic **son instrucciones** (forman parte del esquema que ve el
  modelo).
- Cadena LCEL:
  `RunnableParallel(docs=retriever, question=passthrough).assign(respuesta=generar) | validar`.
  **Una sola recuperación**: los fragmentos que se validan y se muestran son exactamente los que vio el
  modelo. En el proyecto base del curso se recuperaba dos veces con retrievers distintos (y MultiQuery se
  ejecutaba dos veces) — un bug sutil de trazabilidad que corregí.
- `consultar()` captura cualquier excepción y devuelve un resultado con `error`: nunca una respuesta
  inventada ni una app rota.
- Separación de tipos: **lo que genera el modelo es Pydantic** (`Cita`, `Respuesta`); **lo que genera el
  código son dataclasses** (`CitaValidada`, `ResultadoConsulta`). El modelo nunca puede producir un
  "resultado validado".

### 5.5 Validación de citas y abstención (`citations.py`) — el corazón del proyecto

Una cita es válida solo si:

1. El fragmento citado existe entre los recuperados.
2. Su `texto_literal` aparece en el **cuerpo** del fragmento (sin el encabezado), comparando tras
   normalizar: NFKC, minúsculas, sin comillas, espacios colapsados.
3. La **norma** y el **artículo** coinciden con los metadatos → detecta **texto real atribuido a otro
   artículo**, no solo texto inventado.
4. El **apartado** coincide (o está dentro del rango, si el chunk agrupa "1-3").
5. Tiene al menos 20 caracteres y **no usa puntos suspensivos** (no vale recortar y pegar trozos).

Detalles finos que se pueden contar:

- `normalizar_con_posiciones` guarda, para cada carácter normalizado, su posición en el original: así se
  puede **resaltar** el texto exacto en la interfaz aunque la comparación sea normalizada.
- `articulo_coincide` acepta "85" o "Considerando 85", "III" o "Anexo III".

**Abstención (decidida en código):** si `encontrado = false`, o no queda ninguna cita válida, o solo
quedan citas de considerandos/preámbulo (no son base legal), la respuesta es *"No consta en la normativa
consultada"* y **el texto del modelo se descarta**.

**Confianza:** si se descartó alguna cita, la confianza baja un nivel (parte de lo afirmado ya no tiene
respaldo).

**Qué NO garantiza (decirlo):** que la cita respalde *exactamente* lo que se afirma. Comprueba que la cita
existe y está bien atribuida; la fidelidad semántica se mide aparte con la *faithfulness* de Ragas (0.98).

### 5.6 Respaldo web (`web_fallback.py`)

- Desactivado por defecto. Solo actúa si hay **abstención** o si la pregunta trata de **fechas de
  aplicación o estado de la norma** (detectado con patrones regex: sin coste, determinista y testeable).
  Lo segundo existe porque el corpus es una versión con fecha y el calendario del Reglamento de IA cambia.
- Tavily con `include_domains` (eur-lex, aepd, edpb, digital-strategy) **y además** filtro de dominio en
  código (defensa en profundidad: no fiarse de que el proveedor respete el parámetro).
- Los resultados **nunca entran en el prompt ni en las citas**: se muestran tal cual (título, extracto,
  URL) en un bloque "Fuente web oficial (no verificada contra el corpus)".

### 5.7 Auditoría de actas (`audit/graph.py`)

Grafo LangGraph con estado `TypedDict`:

- `extraer_acuerdos`: si el acta trae una lista numerada tras una línea con "acuerdo", se usa **tal
  cual** (no se reformula lo ya escrito); si no, extracción estructurada con `ListaAcuerdos`.
- `repartir`: fan-out con **`Send`** — un `revisar_acuerdo` por acuerdo + un `comprobar_checklist`, todos
  en paralelo. `veredictos` es `Annotated[list, operator.add]`: cada rama paralela añade el suyo (reducer).
- `revisar_acuerdo`: recupera con el mismo retriever, el modelo propone un `VeredictoPropuesto` y
  **`aplicar_regla()` decide en código**:
  - `conforme` / `incompleto` exigen una cita válida del articulado o anexos;
  - `incompleto` exige una lista de "qué falta";
  - todos exigen explicación;
  - si no se cumple → `estado = None`, `revision_humana = True`, con el motivo.
  - Si una revisión lanza una excepción, ese acuerdo va a revisión humana y **la auditoría sigue**.
- `comprobar_checklist` + `normalizar_checklist()`: el modelo solo marca cada obligación de la lista
  curada; el código ignora ids inventados y duplicados, marca como `no_cubierta` las que falten, exige
  un acuerdo existente para `cubierta`, prohíbe `no_aplica` en obligaciones del RGPD (siempre aplican) y
  aplica **`coherencia_ia`**: si alguna obligación de IA está cubierta, el acta trata IA, así que ninguna
  de IA puede quedar `no_aplica`.
- `generar_informe`: ordena por id y produce Markdown + JSON.

**Por qué estados cerrados:** con cuatro estados fijos la auditoría **se puede medir** (matriz de
confusión). Un texto libre no.

**Por qué lista curada para omisiones:** pedir libremente "¿qué falta?" es donde más alucina un LLM. Con
una lista cerrada, el modelo clasifica en lugar de generar, y un test comprueba que todas las referencias
de la lista existen en el corpus.

### 5.8 Interfaz (`app.py`, `presentacion.py`)

- Streamlit, dos pestañas. Cadena y grafo cacheados con `@st.cache_resource`.
- Muestra respuesta, nivel de confianza, citas con el texto **resaltado dentro del fragmento**, citas
  descartadas con su motivo, los 5 fragmentos y el aviso legal.
- La lógica de presentación está en `presentacion.py` sin importar Streamlit → se testea con funciones
  puras; la app se prueba con `streamlit.testing`.

---

## 6. Las seis reglas de diseño

| # | Regla | Dónde se aplica | Evidencia |
|---|---|---|---|
| 1 | Citas validadas en código, no en el prompt | `citations.validar_cita` | 0 inventadas de 158 |
| 2 | Abstención decidida en código | `citations.validar_respuesta` | 7/8 correctas, 0 indebidas (con re-ranking) |
| 3 | Veredictos cerrados; sin cita válida → revisión humana | `graph.aplicar_regla` | 100 % de conforme/incompleto con cita válida |
| 4 | Omisiones desde lista curada, corregidas en código | `graph.normalizar_checklist`, `coherencia_ia` | Precisión 97 %, recall 96 % |
| 5 | Fuentes separadas: la web nunca se mezcla con el corpus | `web_fallback.py` | Bloque aparte, filtro de dominio en código |
| 6 | Aviso legal visible | UI, informe, README | — |

Patrón común: **el LLM propone, el código dispone.** El modelo hace lo que hace bien (entender lenguaje,
redactar, clasificar); las garantías las da código determinista y testeable.

---

## 7. Evaluación: cómo se mide y qué sale

### 7.1 Preguntas y respuestas (`eval/run_eval.py`, `eval/qa_dataset.jsonl`)

30 preguntas: **22 con respuesta** (referencias literales, conceptuales, que combinan normas, del
Reglamento de IA y con **premisa falsa**) y **8 sin respuesta** (fuera de ámbito, como la fianza de un
alquiler, y trampas cercanas, como cookies o conservación de currículums). Juez de Ragas: `gpt-4o`.

| Configuración | Hit@5 | Ctx precision | Ctx recall | Faithfulness | Abst. correcta | Abst. indebida | Latencia |
|---|---|---|---|---|---|---|---|
| Vectorial | 95 % | 0.86 | 0.89 | 0.97 | 7/8 | 1/22 | 4 s |
| Híbrido | 91 % | 0.81 | 0.89 | 0.96 | 7/8 | 2/22 | 4 s |
| **Híbrido + re-ranking** | **100 %** | **0.97** | **1.00** | **0.98** | 7/8 | **0/22** | 12 s |

En las tres: 100 % de citas válidas y 100 % de "artículo citado correcto".

Métricas propias (`evaluacion.py`, funciones puras y testeadas): *hit@5* por artículo, abstención
correcta/indebida, proporción de citas válidas, acierto del artículo citado. Ragas aporta context
precision/recall, faithfulness y answer relevancy.

**Cómo leerlo en voz alta:**

- El re-ranking es lo que marca la diferencia; el precio es la latencia (~6 s extra en CPU).
- Las abstenciones indebidas son **fallos seguros**: si no recupera el artículo, dice "no consta" en vez
  de inventar.
- *Answer relevancy* (~0.84) es baja por diseño del dataset: "72 horas" no es una pregunta y en las
  premisas falsas la respuesta corrige la pregunta.
- **Tamaño de muestra**: con 22 preguntas con respuesta, cada una vale 4,5 puntos. Las diferencias
  pequeñas no son significativas; lo digo antes de que lo pregunten.

### 7.2 Auditoría (`eval/run_auditoria.py`, `eval/actas/`)

6 actas sintéticas, **36 acuerdos** con fallos puestos a propósito (12 conformes, 12 incompletos,
7 no accionables, 5 fuera de alcance); dos tratan IA y una es narrativa (sin lista). Cada acta tiene un
`esperado.json` con estado, artículos clave y clasificación de las 21 obligaciones (las dudosas no
puntúan). Cada acta se auditó **dos veces** para medir estabilidad.

| Métrica | Ejec. 1 | Ejec. 2 |
|---|---|---|
| Exactitud del estado | 83 % | 78 % |
| A revisión humana | 8 % | 8 % |
| Conforme/incompleto con cita válida | 100 % | 100 % |
| Artículo clave citado | 71 % | 75 % |
| Omisiones precisión / recall | 97 % / 96 % | 97 % / 96 % |
| Estabilidad entre ejecuciones | 95 % acuerdos · 100 % obligaciones | |

Matriz de confusión (ejecución 1): los estados "fáciles" (no accionable, fuera de alcance) son 12/12;
los errores están en la frontera **conforme ↔ incompleto**, que es donde el criterio jurídico es más
fino. Tiende a ser **más exigente** de lo esperado.

**Rigor metodológico (buen punto de entrevista):** los veredictos esperados son criterio humano y se
revisaron a mano; la revisión queda anotada en cada fichero. **Nunca se cambió un esperado para que
cuadrara con lo que salía.** Al revisar los esperados se descubrió un fallo real (obligaciones de IA
marcadas `no_aplica` en actas que sí trataban IA) y se corrigió con una regla en código
(`coherencia_ia`), no tocando la métrica.

### 7.3 Coste y tiempo de la evaluación

- Preguntas: ≈25 min, ≈4-5 $. Auditoría: ≈13 min, < 1 $.
- Ambos scripts tienen `--solo-metricas` para recalcular sin llamar a la API.
- Resúmenes versionados en `eval/results/` (Markdown y JSON).

---

## 8. Calidad de ingeniería

- **178 tests** sin llamadas a OpenAI, Tavily ni al modelo de re-ranking; **92 % de cobertura**; ruff sin
  avisos.
- Los tests usan el **corpus real** para parseo, chunking, BM25 y para comprobar que todas las
  referencias de la checklist y de los conjuntos de evaluación existen.
- Todo lo que llama a un modelo admite **inyección de dependencias** (`crear_retriever(vectorstore=...,
  modelo_reranker=...)`, `crear_cadena(retriever, generador)`, `crear_grafo(retriever, extractor,
  revisor, comprobador)`) → dobles en los tests.
- **CI en GitHub Actions** (lint + tests) en cada push, sin secretos, porque el corpus está versionado y
  no hay llamadas externas.
- Dependencias fijadas en `requirements.txt`; PyTorch solo CPU.
- Configuración centralizada en `config.py`; nada mágico disperso.
- Errores controlados: la cadena devuelve un resultado con `error`, el grafo manda a revisión humana el
  acuerdo que falla.
- Se evitó `langchain-community` (en retirada) escribiendo BM25 y el re-ranker en pocas líneas.

---

## 9. Cómo se construyó

Evolución de dos prácticas de un curso de LangChain (un RAG sobre contratos de arrendamiento y un
procesador de reuniones con LangGraph). Se partió de una especificación escrita (no versionada) con
diez fases, cada una con su plan y su verificación:

| Fase | Qué |
|---|---|
| 1 | Port del RAG del curso, corrección de fallos heredados y primer arranque de punta a punta |
| 2 | Corpus oficial HTML/XML y troceado por artículo y apartado (+ checklist verificada contra el corpus) |
| 3 | Recuperación híbrida BM25 + vectorial con re-ranking |
| 4 | Salida estructurada, validación de citas y abstención |
| 5 | Interfaz con citas resaltadas, confianza y abstención |
| 6 | Evaluación con Ragas y métricas propias |
| 7 | Grafo de auditoría con LangGraph |
| 8 | Evaluación de la auditoría |
| 9 | Respaldo web con Tavily en dominios oficiales |
| 10 | Pulido para portfolio (README, capturas, CI) |

Después: revisión manual de los veredictos esperados y regla de coherencia de IA, con la evaluación
repetida.

**Fallos de la base que se corrigieron** (buenos ejemplos de "leer código ajeno con criterio"):
el "híbrido" eran dos búsquedas vectoriales (MMR + similarity) sin palabras clave; los fragmentos
mostrados se recuperaban con un retriever distinto al de la respuesta; se pasaba un
`similarity_threshold` a `EnsembleRetriever`, que no lo admite; imports de LangChain 0.x; solo 2
fragmentos de contexto; la extracción de acuerdos devolvía listas separadas por `|` en lugar de salida
estructurada.

---

## 10. Limitaciones (dichas antes de que las pregunten)

1. **Cookies (el fallo de abstención 1/8).** Responde con las condiciones generales del consentimiento
   del RGPD, con citas válidas, sin advertir que la norma específica (LSSI) no está en el corpus. La
   validación comprueba respaldo literal, no que el corpus contenga la norma *específica* que se pregunta.
2. **Validación sintáctica, no semántica.** Garantiza que la cita existe y está bien atribuida, no que
   respalde exactamente la afirmación (eso lo mide faithfulness).
3. **Auditoría orientativa (~80 %).** Pensada para revisión humana; los esperados son criterio del autor.
4. **No hay estado "contrario"**: un acuerdo que va contra la norma (casillas premarcadas) no tiene
   veredicto propio; `incompleto` supone ir en la dirección correcta. Se valoró añadir un quinto estado y
   se descartó por ahora.
5. **Revisiones humanas por considerandos**: algunos incompletos van a revisión porque la recuperación
   solo trae considerandos (comunicación de la brecha a clientes, decisión automatizada de créditos).
6. **Un fallo silencioso conocido**: información por capas (art. 11 LOPDGDD) marcada conforme cuando le
   falta el enlace al resto de la información.
7. **Acta narrativa**: la extracción puede incluir temas que se aplazaron.
8. **Corpus cerrado**: tres normas; sin guías de la AEPD/CEPD ni jurisprudencia. Considerandos del texto
   original (sin correcciones).
9. **Latencia**: ~10-12 s por pregunta en CPU, ~6 s del re-ranking; auditoría de 7 acuerdos ≈ 1 min.
10. **Muestras pequeñas** (22 + 8 preguntas, 36 acuerdos): cifras orientativas.
11. **Dependencia de OpenAI** para generación y embeddings.

---

## 11. Qué haría a continuación

Ordenado por impacto:

1. **Detección de "norma específica ausente"**: un paso que clasifique la pregunta contra un mapa de
   materias del corpus (cookies → LSSI, fuera) y fuerce abstención o aviso. Ataca el único fallo de
   abstención.
2. **Validación semántica de citas**: un juez NLI o un LLM barato que compruebe "¿esta cita implica esta
   afirmación?" por frase, con abstención parcial.
3. **Filtrar o rebajar considerandos en la auditoría** (o una segunda recuperación limitada al articulado)
   para reducir revisiones humanas.
4. **Quinto estado `contrario`** con actas de evaluación que lo cubran.
5. **Latencia**: re-ranker más pequeño o cuantizado, GPU, menos candidatos (`CANDIDATOS_RERANK`), caché
   de consultas, o *streaming* de la respuesta mientras se valida.
6. **Ampliar el dataset** (más preguntas y actas, idealmente etiquetadas por un jurista) e intervalos de
   confianza.
7. **Producción**: API (FastAPI) separada de la UI, observabilidad (LangSmith / OpenTelemetry), registro
   de citas descartadas como señal de calidad, Chroma → base vectorial gestionada, actualización
   programada del corpus con detección de cambios por sha256 y reindexado incremental.
8. **Proveedor intercambiable**: probar modelos abiertos para embeddings/generación (soberanía de datos,
   coste).

---

## 12. Preguntas probables y cómo responderlas

### Sobre el enfoque

**¿Por qué RAG y no fine-tuning?**
Porque necesito **citas literales y trazables** a una versión concreta de la norma, y que se puedan
actualizar cuando la norma cambia (el Reglamento de IA cambió en 2026). El fine-tuning mete conocimiento
en los pesos sin trazabilidad y no garantiza literalidad.

**¿Cómo sabes que no alucina?**
No lo "sé" del modelo: lo **compruebo**. Cada cita pasa por un validador determinista (texto literal +
norma + artículo + apartado). Si no queda ninguna válida del articulado, no hay respuesta. En la
evaluación, 158 citas propuestas, 0 inventadas llegaron al usuario. Y lo que no cubre la validación
(fidelidad semántica) lo mido con faithfulness (0.98) y lo declaro como limitación.

**¿Qué pasa si el modelo cita texto real pero de otro artículo?**
Lo caza la comprobación de metadatos: el texto tiene que estar en *ese* fragmento y la norma/artículo/
apartado declarados tienen que coincidir con los del fragmento.

**¿Por qué temperatura 0?**
Reproducibilidad y estabilidad (95 % de acuerdos estables entre ejecuciones). No elimina la variabilidad
del todo, por eso se mide.

### Sobre recuperación

**¿Por qué RRF y no combinar puntuaciones?**
BM25 y coseno están en escalas distintas e incomparables; RRF solo usa posiciones, no necesita
normalizar y es robusto. `c = 60` es el valor estándar de la literatura y suaviza el peso de la primera
posición.

**¿Por qué el re-ranker usa la pregunta original y no las variantes?**
Las variantes sirven para ampliar el recall; para ordenar por relevancia la referencia debe ser lo que
el usuario preguntó.

**¿Por qué un cross-encoder además de embeddings?**
Un bi-encoder codifica pregunta y documento por separado (rápido, aproximado); un cross-encoder los lee
juntos con atención cruzada (lento, preciso). Se usa en dos etapas: recall barato sobre todo el corpus,
precisión cara sobre 20 candidatos.

**¿Por qué 5 fragmentos?**
Equilibrio entre contexto y ruido; se mantiene igual en los tres modos para que la comparación sea justa.
Con re-ranking, el artículo esperado está entre los 5 en el 100 % de las preguntas.

**¿Cómo resuelves "art. 28" si existe en el RGPD y en el Reglamento de IA?**
Tokens de referencia con prefijo de norma (`rgpd:28.3`) en los chunks; si la consulta nombra la norma,
se añaden a la consulta y BM25 prefiere la correcta.

### Sobre LLM y LangChain/LangGraph

**¿Por qué salida estructurada?**
Porque necesito campos separados (fragmento, artículo, texto literal) para validarlos. Parsear texto
libre sería frágil. Además, el texto de la respuesta no puede contener citas: las únicas citas que ve el
usuario son las verificadas.

**¿Por qué LangGraph para la auditoría y no una cadena?**
Por el fan-out paralelo con `Send` (un nodo por acuerdo + la checklist a la vez), el estado compartido con
*reducers* (`operator.add` para acumular veredictos) y porque el flujo tiene una bifurcación (lista
numerada o extracción). Con una cadena lineal sería secuencial o habría que gestionar la concurrencia a
mano.

**¿Qué pasa si falla una llamada al LLM en mitad de una auditoría?**
Ese acuerdo va a revisión humana con el motivo del error; el resto de la auditoría continúa.

**¿Por qué gpt-4o-mini para MultiQuery y extracción y gpt-4o para respuesta y veredictos?**
Las tareas auxiliares toleran un modelo barato; la respuesta final y los veredictos necesitan el mejor
razonamiento. Está todo en `config.py` para cambiarlo.

### Sobre evaluación

**¿Por qué métricas propias además de Ragas?**
Ragas no mide lo que más me importa: si se abstiene cuando debe, si las citas son válidas y si el
artículo citado es el esperado. Y los juicios de Ragas los hace otro LLM, así que conviene tener métricas
deterministas al lado.

**¿No es circular usar gpt-4o como juez de gpt-4o?**
Es un riesgo conocido (sesgo de auto-preferencia). Lo mitigo con métricas deterministas que no dependen
de un juez (hit@5, validez de citas, abstención) y lo declararía; el siguiente paso sería un juez de otro
proveedor o etiquetado humano.

**¿Las actas sintéticas no sesgan la evaluación?**
Sí, son un límite: las escribí yo con fallos puestos a propósito. A cambio, cubren casos controlados
(cada estado, IA, acta narrativa). Los esperados se revisaron a mano y nunca se ajustaron para que
cuadraran; lo ideal sería un conjunto etiquetado por un jurista.

**¿Son significativas las diferencias?**
Las grandes sí (re-ranking: 0 abstenciones indebidas vs 1-2; context precision 0.97 vs 0.81-0.86). Las
pequeñas no: cada pregunta vale 4,5 puntos y cada acuerdo casi 3.

### Sobre ingeniería y producción

**¿Cómo testeas algo que depende de un LLM?**
Separando lo determinista (validación, reglas, BM25, parseo, métricas: funciones puras testeadas con el
corpus real) de lo no determinista (inyectado y sustituido por dobles). La calidad del LLM se mide en la
evaluación, no en los tests unitarios.

**¿Cómo lo llevarías a producción?**
API separada, colas para auditorías largas, observabilidad, caché, re-ranker en GPU o servicio dedicado,
base vectorial gestionada, pipeline de actualización del corpus con huellas sha256, control de acceso y
registro de auditoría. Y revisión humana integrada en el flujo para los acuerdos marcados.

**¿Coste por consulta?**
Del orden de céntimos: MultiQuery con gpt-4o-mini, embeddings de 4 consultas y una llamada a gpt-4o con
5 fragmentos; el re-ranking es local. La evaluación completa de 30 preguntas cuesta ≈4-5 $ porque incluye
tres configuraciones y el juez de Ragas.

**¿Y la privacidad de las actas?**
Ahora se envían a OpenAI. En un entorno real habría que valorar acuerdos de tratamiento con el proveedor,
residencia de datos en la UE o modelos autoalojados — irónicamente, lo mismo que auditaría la herramienta
(art. 28 RGPD).

### Preguntas "trampa"

**¿Qué es lo que peor funciona?**
La abstención ante materias cercanas pero fuera del corpus (cookies) y la frontera conforme/incompleto
en la auditoría.

**¿Qué cambiarías si empezaras de cero?**
Diseñaría antes el conjunto de evaluación (antes de la recuperación), y separaría desde el principio la
API de la interfaz.

**¿Qué parte escribiste tú y cuál es de librería?**
LangChain aporta la orquestación (LCEL, EnsembleRetriever, MultiQuery, ContextualCompression) y LangGraph
el grafo. Son propios: parseo y troceado estructural, tokenizador y BM25 con tokens de referencia, fusión
RRF entre variantes, re-ranker, validador de citas y abstención, reglas de auditoría, checklist y
métricas de evaluación.

---

## 13. Chuleta de cifras

| Dato | Valor |
|---|---|
| Normas | RGPD, LOPDGDD, Reglamento de IA (consolidado 27-07-2026) |
| Chunks | 1784 (máx. 2000 caracteres, agrupación < 150) |
| Recuperación | MultiQuery (1 + 3) · BM25 k=20 + vectorial k=20 · RRF (c=60, pesos 0.5/0.5) · rerank 20 → 5 |
| Modelos | gpt-4o (respuesta, veredictos, juez), gpt-4o-mini (MultiQuery, extracción), text-embedding-3-large, bge-reranker-v2-m3, Whisper |
| Cita mínima | 20 caracteres, sin "..." |
| Dataset preguntas | 30 (22 con respuesta + 8 sin respuesta) |
| Hit@5 | 95 % vectorial · 91 % híbrido · **100 % híbrido + rerank** |
| Citas inventadas | **0 de 158** |
| Abstención | 7/8 correctas, 0/22 indebidas (con rerank) |
| Faithfulness | 0.98 (con rerank) |
| Actas | 6 · 36 acuerdos · 21 obligaciones |
| Exactitud auditoría | 83 % / 78 % · revisión humana 8 % |
| Omisiones | precisión 97 % · recall 96 % |
| Estabilidad | 95 % acuerdos · 100 % obligaciones |
| Latencia | ~10-12 s/pregunta en CPU (~6 s rerank) · ~1 min/acta de 7 acuerdos |
| Tests | 178 · 92 % cobertura · ruff limpio · CI en GitHub Actions |
| Stack | Python 3.14, LangChain 1.x, LangGraph, Chroma, rank-bm25, sentence-transformers, Pydantic, Streamlit, Tavily, Ragas, pytest, ruff |

---

## 14. Glosario

- **RAG** (*Retrieval-Augmented Generation*): recuperar texto relevante y dárselo al LLM como contexto.
- **Chunk**: fragmento indexado. Aquí, un apartado (o parte de él) de un artículo, con metadatos.
- **BM25**: ranking clásico por palabras clave (frecuencia del término, rareza en el corpus, longitud).
- **Embeddings / búsqueda vectorial**: representación numérica del significado; se busca por similitud.
- **RRF** (*Reciprocal Rank Fusion*): fusiona listas sumando `1/(c + posición)`.
- **MultiQuery**: reformular la pregunta en varias variantes para mejorar el recall.
- **Cross-encoder / re-ranking**: modelo que lee pregunta y documento juntos y puntúa su relevancia.
- **Bi-encoder**: codifica por separado (los embeddings); rápido pero menos preciso.
- **Hit@k**: el documento esperado está entre los k primeros.
- **Context precision / recall** (Ragas): cuánto del contexto es relevante / cuánto de lo necesario se
  recuperó.
- **Faithfulness** (Ragas): proporción de afirmaciones de la respuesta respaldadas por el contexto.
- **Answer relevancy** (Ragas): cuánto responde la respuesta a la pregunta.
- **Salida estructurada**: el LLM devuelve un objeto que cumple un JSON Schema (aquí, Pydantic).
- **`Send` (LangGraph)**: lanza varias instancias de un nodo en paralelo con entradas distintas.
- **Reducer**: cómo se combina un campo del estado cuando varias ramas escriben en él.
- **Considerando**: texto explicativo previo al articulado de un reglamento; no es norma vinculante.
- **Texto consolidado**: versión que integra modificaciones y correcciones posteriores.
- **ELI / CELEX**: identificadores de legislación europea.

---

## 15. Guion de demo

Preparación: `streamlit run app.py` con el modelo de re-ranking ya descargado (la primera carga tarda).

1. **Respuesta con citas** — "¿En cuánto tiempo hay que notificar una brecha de seguridad?"
   Señalar: respuesta, confianza, cita *art. 33.1 RGPD* con el texto resaltado dentro del fragmento.
2. **Abstención** — una pregunta fuera de ámbito (p. ej. la fianza de un alquiler).
   Señalar: "No consta en la normativa consultada" y el motivo; el texto del modelo se descartó.
3. **Referencia exacta** — "¿Qué dice el art. 28.3 RGPD?" para explicar BM25 + tokens de referencia.
4. **Respaldo web** (si hay clave de Tavily) — una pregunta sobre fechas de aplicación del Reglamento de
   IA: el corpus responde y además aparece el bloque web aparte, "no verificado".
5. **Auditoría** — cargar `acta_01_proveedores.md`. Señalar: un veredicto por acuerdo, "qué falta" en
   los incompletos, el `no_accionable` ("asegurarse de evitar errores"), y las obligaciones no cubiertas
   (base jurídica, registro de actividades, EIPD...) con las de IA en `no_aplica`.
6. **Cerrar con la limitación** de las cookies y qué haría para resolverla (sección 11, punto 1).

Si no hay red o claves: enseñar las capturas de `docs/capturas/`, `eval/results/resumen.md`, y abrir
`citations.py` y `audit/graph.py` (`aplicar_regla`, `coherencia_ia`) — el código es corto y se lee bien
en directo.

---

## 16. Ampliación posterior: revisión de contratos de encargo

Un tercer modo, añadido después de la defensa: recibe un contrato de encargo del tratamiento y lo revisa
cláusula por cláusula frente al art. 28 RGPD y el art. 33 LOPDGDD, con las mismas garantías que el resto
(veredictos cerrados, citas validadas en código, revisión humana sin respaldo, omisiones a partir de una
lista curada y evaluación medida). Después se añadió la carga de actas y contratos en PDF (16.6).

### 16.1 Por qué se generalizó el grafo en lugar de duplicarlo

- El flujo es el mismo que en las actas: documento → puntos → veredicto por punto + lista curada →
  informe. Lo que cambia (segmentación, prompts, esquemas, consulta al retriever, lista curada y estados)
  cabe en un **perfil**: un dataclass en `audit/perfiles.py`, sin clases abstractas ni registros.
- El refactor se hizo primero y **sin cambio de comportamiento**: los tests de actas no se tocaron y una
  prueba de equivalencia comparó, para las 6 actas, todo lo que recibe el modelo (prompts ya rellenados,
  consultas al retriever y esquemas JSON) y los informes, antes y después. Salieron idénticos byte a byte,
  y esa comprobación se repitió en cada fase.
- Las claves que se ven fuera salen del perfil (`clausulas`, `clausula_id` en el JSON del contrato), para
  que el informe de un contrato no hable de «acuerdos».

### 16.2 Por qué `contrario` en contratos y no en actas

- En un contrato es el defecto más frecuente y el que más importa: subcontratar sin autorización, usar los
  datos para fines propios, decidir el encargado si conserva o destruye los datos.
- **Definición (criterio del autor):** contradicción expresa. La cláusula permite algo que la norma
  prohíbe, o excluye, limita o condiciona expresamente algo que la norma exige; si una parte es
  contraria, la cláusula entera lo es. **El silencio nunca es contrario**: es `incompleto`, o una omisión
  de la lista curada. Así la frontera se puede comprobar contra el texto.
- Exige lo mismo que `conforme` e `incompleto` (una cita válida del articulado) y, además, decir qué
  contradice; si no, va a revisión humana.
- Las actas mantienen sus cuatro estados para que sus métricas sigan siendo comparables con las de la
  defensa.
- **Alcance estrecho:** responsabilidad, indemnizaciones, penalizaciones y obligaciones propias del
  Reglamento de IA son `fuera_de_alcance`. Usar los datos para entrenar modelos sí está dentro, porque
  trata de qué hace el encargado con los datos.

### 16.3 Evaluación y lo que enseñó

- 5 contratos sintéticos (56 cláusulas) con veredictos de referencia fijados antes de ejecutar nada.
  Cuatro cláusulas se reescribieron porque eran casi paráfrasis de los ejemplos del prompt: con ellas se
  habría medido memoria, no criterio.
- **v1:** 76 % de exactitud del estado, 100 % de veredictos con cita válida, omisiones 100 % / 93 %. El
  error dominante (9 de 24 conformes salen incompletas) tenía una causa concreta: el criterio de «juzgar
  cada cláusula solo por lo que regula» estaba en los veredictos de referencia, pero no en el prompt.
- **v2:** se añadió ese criterio y nada más. La exactitud pasa al 78 % y la estabilidad del 91 % al 98 %,
  pero las conformes que salen incompletas apenas bajan (8 de 24). Leyendo qué reclama el modelo, la causa
  es de diseño: el revisor ve una cláusula y el art. 28.3 entero, pero no qué regulan las demás.
- **Decisión:** no seguir ajustando el prompt contra las mismas 56 cláusulas (sería ajustar al conjunto
  de evaluación) y dejar documentado el siguiente paso.

### 16.4 Experimento: el índice del contrato (resultado negativo)

- **Hipótesis:** si el revisor recibe un índice del resto del contrato (encabezado y principio del texto
  de cada cláusula), dejará de reclamar a una cláusula lo que el contrato regula en otra.
- **Método, pensado para no hacerse trampas:**
  - un **conjunto apartado** de 3 contratos y 37 cláusulas, con veredictos fijados antes de ejecutar;
  - 5 casos «repartidos» (lo que el índice debía arreglar) y 5 **trampas** (incompletas a las que les
    falta algo que no está en ninguna parte: lo que el índice no debía volver indulgente);
  - la línea base ejecutada **antes** de tocar el código;
  - el criterio de adopción fijado **antes** de ver nada: no más falsos conformes que la línea base,
    +15 puntos de recall de `conforme` y exactitud no menor.
- **Resultado:** falsos conformes de 1 a 2 por ejecución, recall de `conforme` del 63 % al 70 % y
  exactitud del 72 % al 73 %. No cumple dos de las tres condiciones, así que **no se adoptó** y el commit
  se revirtió (queda en el historial).
- **Lectura:** el índice acorta las listas de «qué falta», pero no cambia el estado; parte de lo que
  falla no es contexto (el modelo no reconoce «alumnos» o «pacientes» como categorías de interesados, y
  exige poder devolver los datos donde el contrato solo prevé suprimirlos). Matiz: en la línea base, la
  trampa que la v3 da por conforme salía incompleta por un motivo equivocado; por motivo correcto, la v3
  no empeora. Se aplicó el criterio tal como se fijó, sin reinterpretarlo.

### 16.5 Experimento: los criterios de referencia en el prompt (no se adoptó)

- **Hipótesis:** parte de los errores son criterios del autor que el modelo no conoce. Siete reglas en
  el prompt (sin ejemplos), más el índice del contrato, deberían subir la exactitud sin volverlo
  indulgente.
- **Método:** un **conjunto de control** de 3 contratos y 35 cláusulas con **casos** y **contracasos**
  de cada criterio; línea base y criterio de adopción fijados antes (+10 puntos de exactitud, ningún
  falso conforme más, recall de `contrario` e `incompleto` sin bajar más de una cláusula).
- **Resultado en el control:** exactitud del 63 % al 77 %, 0 falsos conformes, contrario 4 de 4 e
  incompleto 4 de 5: **cumple el criterio**. Funcionan las reglas de no accionable, contrario por
  condición y art. 32; no funcionan las de categorías de interesados, canal y remisión genérica.
- **Pero no se adoptó.** En el conjunto apartado los falsos conformes pasan de 1 a 2 por ejecución, y el
  nuevo es el peor error posible: una notificación de brechas **sin plazo** sale conforme porque el
  modelo dice que la cláusula exige notificar «sin dilación indebida», cosa que no dice. Lo induce, con
  toda probabilidad, la regla que dice que eso basta. El control solo tenía el contracaso de la
  notificación condicionada, no el de la notificación sin plazo: fallo de diseño del conjunto, no del
  criterio.
- **Por qué apartarse del criterio fijado:** el criterio existía para impedir justo los falsos
  conformes; ignorar una prueba directa de ese error porque llegó por otro conjunto sería cumplir la
  letra contra el propósito. Se documenta como excepción, con los números de las dos versiones.

### 16.6 Carga de documentos en PDF

- **Qué hace:** las pestañas de actas y de contratos, y la línea de comandos, aceptan, además de `.md` y
  `.txt`, un PDF con texto seleccionable (`asistente_rgpd_ia/documentos.py`, con `pypdf`: Python puro y
  sin dependencias).
- **El problema real no era leer el PDF, sino que un PDF no guarda párrafos:** guarda líneas cortadas
  al ancho de la página. La segmentación trabaja por líneas (un acuerdo numerado ocupa una línea), y en
  la primera prueba un acta en PDF perdía la mitad de sus acuerdos.
- **Decisión:** recomponer los párrafos al extraer el texto, sin tocar la segmentación. Así los `.md` y
  `.txt` siguen dando exactamente lo mismo y la evaluación existente sigue valiendo. Una línea se une a
  la siguiente si no termina en signo de cierre, la siguiente no abre un bloque (encabezado, punto de
  lista, firmas) y, además, la siguiente empieza en minúscula o la línea ocupa casi todo el ancho (un
  título corto como «1. Objeto» no se une con su párrafo). Las palabras partidas con guion se recomponen.
- **Verificación:**
  - los 17 documentos de evaluación (6 actas y 11 contratos), impresos a PDF con dos maquetaciones
    distintas, se segmentan **igual** que su Markdown, acuerdo por acuerdo y cláusula por cláusula;
  - prueba real en la app: un contrato del conjunto apartado subido en PDF da las mismas 12 cláusulas
    y **los mismos cuatro errores** que la v2 sobre su Markdown;
  - tests sin APIs con dos PDF sintéticos en `tests/fixtures/`, uno en blanco y otro dañado, y la subida
    en la app con `streamlit.testing`.
- **Límites, dichos de entrada:**
  - un PDF escaneado no tiene texto: la app lo avisa y no deja revisar (no hay OCR);
  - la recomposición es una heurística probada con maquetaciones sencillas; dos columnas, tablas o
    cabeceras y pies de página (números de página) pueden colar texto en una cláusula o romper un
    párrafo. El informe enseña el texto de cada cláusula, así que el error se ve.
- **En la demo:** subir `contrato_02_crm` en PDF en la pestaña de contratos (es la captura del README) y,
  si preguntan por los límites, un PDF en blanco para enseñar el aviso.

### 16.7 Qué haría a continuación

1. Precisar la regla de las brechas (sin la exigencia de notificar sin dilación indebida, o algo
   equivalente, es incompleta) y medirla con un control nuevo que incluya la notificación sin plazo.
   Las reglas que no funcionaron (categorías de interesados, canal) necesitan otro enfoque, no más texto.
2. Usar el mapa «obligación → cláusula» que ya produce la lista curada en lugar del índice textual
   (obliga a ejecutar la lista antes que los veredictos).
3. Lectura de DOCX y de PDF escaneados (OCR); la de PDF con texto ya está hecha (16.6).

### 16.8 Preguntas probables

- **«¿Por qué no un grafo nuevo para contratos?»** Porque el 90 % es igual y las garantías (validación
  de citas, revisión humana, lista curada) tienen que ser las mismas; duplicarlo habría hecho que
  divergieran. Un perfil de parámetros es la abstracción mínima.
- **«¿Cómo sabes que el refactor no cambió nada?»** Por la prueba de equivalencia: todo lo que recibe el
  modelo y los informes, comparados byte a byte con la versión anterior en las 6 actas.
- **«Un 78 % es poco para un contrato.»** Es orientativo y está pensado para revisión humana. El error
  principal es conservador (marca como incompleto algo correcto), está explicado y tiene solución de
  diseño. El fallo peligroso, dar por conforme una cláusula que no lo es, no ocurrió ni una vez en las
  dos ejecuciones (columna `conforme` de la matriz).
- **«¿La v2 no está ajustada al conjunto de evaluación?»** Su mejora es optimista por eso, y así se dice.
  El cambio fue un criterio general decidido antes de ver los resultados, no un ajuste a casos concretos;
  y el siguiente cambio se medirá con contratos nuevos.
- **«¿No es un fracaso que el índice no funcionara?»** Es un resultado: la hipótesis era razonable, se
  midió en un conjunto que no se había usado para ajustar nada, con la línea base y el criterio fijados
  antes, y no se adoptó. Además destapó errores que no son de contexto. Sin ese método habría parecido
  una mejora: en el conjunto original la exactitud sube un punto.
- **«La v4 cumplía tu criterio y no la adoptaste: ¿no es eso mover la portería?»** Lo sería si se
  hubiera hecho para adoptar algo. Aquí se rechaza una mejora de 14 puntos porque apareció, en otro
  conjunto, el error que el criterio quería impedir: dar por conforme lo que no lo es, y además
  describiendo mal la cláusula. Se dice abiertamente, con las cifras, y se señala el fallo de diseño del
  control que lo dejó pasar.
- **«En la sección 5 dices que el PDF no es fiable y ahora lo lees.»** Son dos usos distintos. Para el
  corpus normativo hay una alternativa mejor: HTML y XML oficiales con la estructura marcada (artículo,
  apartado), que es lo que permite citar «art. 33.1». Para el documento del usuario no hay alternativa:
  llega como llega. Y lo que necesita la segmentación (los encabezados de cláusula y los números de
  acuerdo) sobrevive a la conversión, como muestran los 17 documentos de evaluación.
- **«¿Por qué no OCR?»** Porque añade una dependencia pesada y un error nuevo (letras mal leídas en
  cláusulas que luego se citan) para un caso que nadie había pedido. La app lo detecta y lo dice.
- **«¿Por qué cinco estados en contratos y cuatro en actas?»** Porque en un acta el caso apenas aparece y
  añadirlo habría roto la comparabilidad de sus métricas; en un contrato es el caso central.

Cifras de esta ampliación: 250 tests sin llamadas a APIs (los de PDF, en `tests/test_documentos.py`),
93 % de cobertura; resultados en
`eval/results/resumen_contratos.md` (v2), `resumen_contratos_v1.md`; para el experimento del índice,
`resumen_contratos_nuevos_v2.md`, `resumen_contratos_nuevos_v3.md` y `resumen_contratos_v3.md`; y para
el de los criterios, `resumen_contratos_control_v2.md` y los `resumen_contratos*_v4.md`.
