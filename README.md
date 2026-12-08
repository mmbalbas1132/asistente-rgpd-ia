# 🛡️ Asistente RGPD + Reglamento de IA

[![CI](https://github.com/mmbalbas1132/asistente-rgpd-ia/actions/workflows/ci.yml/badge.svg)](https://github.com/mmbalbas1132/asistente-rgpd-ia/actions/workflows/ci.yml)

**RAG con citas verificables, auditoría de actas y revisión de contratos de encargo sobre el RGPD, la LOPDGDD y
el Reglamento Europeo de IA.**

> ⚠️ Herramienta de apoyo. No sustituye al asesoramiento jurídico profesional.

El valor del proyecto es demostrar que el sistema **no alucina**: cada afirmación va respaldada por un
texto literal de la norma **comprobado en código**, y si no hay respaldo, no hay respuesta.

## En resumen

- **0 citas inventadas** llegaron a una respuesta en la evaluación: las 158 citas propuestas en las tres
  configuraciones aparecían literalmente en el fragmento y el artículo que decían citar.
- **Recuperación híbrida + re-ranking**: el artículo esperado está entre los 5 fragmentos en el 100 % de
  las preguntas (95 % solo con embeddings) y nunca se abstiene cuando hay respuesta.
- **Sabe decir "no consta"**: abstención correcta en 7 de 8 preguntas sin respuesta en el corpus.
- **Auditoría de actas con veredictos cerrados**: ~80 % de exactitud en 36 acuerdos; los que no puede
  respaldar con una cita del articulado van a revisión humana en lugar de inventar un estado.
- **Revisión de contratos de encargo (art. 28 RGPD) con el mismo grafo**: 78 % de exactitud en 56
  cláusulas, con un quinto estado `contrario` que también exige cita; acierta las 7 cláusulas fuera de
  alcance y 7 de las 9 contrarias. Su error principal está medido y explicado: es demasiado estricto con
  las cláusulas correctas.
- **Actas y contratos se pueden subir en PDF** (con texto seleccionable): los 17 documentos de evaluación
  impresos a PDF se dividen en los mismos acuerdos y cláusulas que su Markdown.
- 258 tests sin llamadas a APIs (93 % de cobertura), lint con ruff e integración continua.

## Capturas

| Respuesta con citas verificadas y texto resaltado | Abstención |
|---|---|
| ![Respuesta](docs/capturas/preguntas_respuesta.png) | ![Abstención](docs/capturas/preguntas_abstencion.png) |

| Auditoría de un acta | Respaldo web aparte (pregunta sobre fechas de aplicación) |
|---|---|
| ![Auditoría](docs/capturas/auditoria_informe.png) | ![Respaldo web](docs/capturas/preguntas_respaldo_web.png) |

| Revisión de un contrato de encargo subido en PDF: veredicto por cláusula y contenido obligatorio del art. 28.3 |
|---|
| ![Revisión de contrato](docs/capturas/contratos_informe.png) |

---

## El problema

Las empresas que adoptan IA para temas legales chocan con lo mismo: **el modelo se inventa cosas con
total seguridad**. En cumplimiento normativo, una cita inventada es peor que no tener respuesta.

## Qué hace

| Modo | Entrada | Salida |
|---|---|---|
| **Preguntas y respuestas** | "¿En cuánto tiempo hay que notificar una brecha de seguridad?" | Respuesta + citas validadas (*art. 33.1 RGPD*, con el texto literal resaltado en el fragmento) + nivel de confianza, o "No consta en la normativa consultada". |
| **Auditoría de actas** | Un acta de reunión (texto, Markdown o PDF con texto; o audio/vídeo, que se transcribe) | Un veredicto por acuerdo (`conforme`, `incompleto`, `no_accionable`, `fuera_de_alcance`) con citas y qué falta, y las obligaciones de una lista curada que no se han tratado. |
| **Revisión de contratos de encargo** | Un contrato de encargo del tratamiento (texto, Markdown o PDF con texto) | Un veredicto por cláusula con los mismos estados más `contrario` (exige cita y decir qué contradice), y una tabla con cada obligación del art. 28.3 RGPD: la cláusula que la trata y su veredicto, o que falta. |

### Ejemplo de auditoría

Acta [`acta_01_proveedores.md`](eval/actas/acta_01_proveedores.md): salida real del grafo frente a los
veredictos esperados ([`esperado.json`](eval/actas/acta_01_proveedores.esperado.json)).

| # | Acuerdo | Veredicto | Base citada | Esperado |
|---|---|---|---|---|
| 1 | Borrar automáticamente los datos viejos | `incompleto` | art. 17.1 RGPD | `incompleto` · art. 5.1.e |
| 2 | Elaborar una lista de subencargados | `incompleto` | art. 28.3 RGPD | `incompleto` · art. 28.2 |
| 3 | Firmar acuerdos de tratamiento con cada proveedor | `incompleto` | art. 28.3 RGPD | `incompleto` · art. 28.3 |
| 4 | Usar cláusulas aprobadas para transferencias fuera de la UE | `incompleto` | art. 42.1 LOPDGDD | `incompleto` · art. 46.2.c |
| 5 | Implementar cifrado de datos | `conforme` | art. 32.1 RGPD | `conforme` · art. 32.1.a |
| 6 | Notificar las brechas en un plazo no mayor a 72 horas | `incompleto` | art. 33.1 RGPD | `incompleto` · art. 33.1 |
| 7 | Asegurarse de evitar errores en el proceso | `no_accionable` | — | `no_accionable` |

Los 7 estados coinciden; el artículo clave, en 3 de 7 (en los demás cita otro artículo pertinente).
Obligaciones no cubiertas: base jurídica (art. 6), información (arts. 13-14), registro de actividades
(art. 30), EIPD (art. 35) y otras cinco; las seis del Reglamento de IA, `no_aplica`.

### Ejemplo de revisión de contrato

Contrato [`contrato_02_crm.md`](eval/contratos/contrato_02_crm.md), una plantilla de proveedor muy
favorable al encargado: salida real frente a los veredictos esperados
([`esperado.json`](eval/contratos/contrato_02_crm.esperado.json)).

| # | Cláusula | Veredicto | Base citada | Esperado |
|---|---|---|---|---|
| 1 | Objeto (sin duración) | `incompleto` | art. 28.3 RGPD | `incompleto` · art. 28.3 |
| 2 | Transferencias a cualquier país sin instrucción del cliente | `contrario` | art. 28.3 RGPD | `contrario` · art. 28.3.a |
| 3 | «El personal conoce la importancia de la confidencialidad» | `incompleto` | art. 28.3 RGPD | `no_accionable` |
| 4 | Medidas de seguridad «que considere oportunas» | `incompleto` | art. 28.3 RGPD | `incompleto` · art. 28.3.c |
| 5 | Encargar partes del servicio a terceros a su discreción | `contrario` | art. 28.4 RGPD | `contrario` · art. 28.2 |
| 6 | Usar la información del cliente para estudios de mercado | `contrario` | art. 28.3 RGPD | `contrario` · art. 28.10 |
| 7 | Brechas «desde que concluya su investigación interna» | `incompleto` | art. 28.3 RGPD | `contrario` · art. 33.2 |
| 8 | El proveedor decide si conserva o destruye los datos | `contrario` | art. 28.3 RGPD, art. 33.3 LOPDGDD | `contrario` · art. 28.3.g |
| 9 | Remisión genérica a «las disposiciones legales vigentes» | `no_accionable` | — | `no_accionable` |
| 10 | Limitación de responsabilidad | `fuera_de_alcance` | — | `fuera_de_alcance` |

Coinciden 8 de 10 estados. De las seis omisiones esperadas, cinco salen como no cubiertas (datos e
interesados, asistencia con los derechos y con los arts. 32-36, auditorías y aviso de instrucciones
ilícitas); la sexta, las obligaciones del responsable, sale cubierta por la remisión genérica de la
cláusula 9, que es el único fallo de omisiones de todo el conjunto de contratos.

---

## Arquitectura

```mermaid
flowchart LR
    subgraph Ingesta["📥 Ingesta (offline)"]
        A["EUR-Lex (API Cellar) y BOE<br/>textos consolidados"] --> B["Parseo HTML/XML<br/>artículo → apartado → letra"]
        B --> C["1784 chunks<br/>con metadatos"]
        C --> D[("Chroma<br/>text-embedding-3-large")]
        C --> E[("chunks.jsonl<br/>BM25 + tokens de referencia")]
    end

    subgraph Recuperacion["🔍 Recuperación"]
        Q[Pregunta] --> MQ["MultiQuery<br/>pregunta + 3 variantes"]
        MQ --> K[BM25 · k=20]
        MQ --> V[Vectorial · k=20]
        E -.-> K
        D -.-> V
        K & V --> RRF[Fusión RRF]
        RRF --> RR["Cross-encoder local<br/>bge-reranker-v2-m3 · 20 → 5"]
    end

    subgraph Generacion["🧠 Generación verificada"]
        RR --> G["gpt-4o · salida estructurada<br/>Respuesta + Cita[]"]
        G --> VAL{"¿Texto literal en el fragmento<br/>y del artículo que dice?"}
        VAL -- "sí (articulado o anexo)" --> OK[Respuesta + citas]
        VAL -- ninguna --> ABS[No consta]
    end

    OK --> UI[🖥️ Streamlit]
    ABS --> UI
    T["🌐 Tavily<br/>solo dominios oficiales"] -. bloque aparte, sin verificar .-> UI
```

### Flujo de una pregunta

```mermaid
sequenceDiagram
    actor U as Usuario
    participant UI as Streamlit
    participant R as Retriever híbrido
    participant L as LLM (gpt-4o)
    participant V as Validador de citas
    participant W as Tavily (opcional)

    U->>UI: Pregunta
    UI->>R: consulta
    R-->>UI: 5 fragmentos (tras re-ranking)
    UI->>L: fragmentos + pregunta
    L-->>UI: Respuesta {respuesta, encontrado, confianza, citas[]}
    UI->>V: citas + fragmentos
    alt hay citas válidas de articulado
        V-->>UI: citas verificadas (las demás, descartadas y registradas)
        UI-->>U: Respuesta + citas resaltadas + confianza
    else ninguna cita válida
        UI-->>U: "No consta en la normativa consultada"
    end
    opt respaldo web activado y (abstención o pregunta sobre fechas de aplicación)
        UI->>W: búsqueda en eur-lex, aepd, edpb, digital-strategy
        W-->>UI: resultados con URL
        UI-->>U: bloque aparte "Fuente web oficial (no verificada contra el corpus)"
    end
```

### Grafo de auditoría (LangGraph): actas y contratos

```mermaid
flowchart TD
    IN[Acta o contrato: texto] --> X{¿Trae los puntos escritos?<br/>lista de acuerdos · encabezados de cláusula}
    AU[Audio/vídeo] -. procesador_reuniones<br/>Whisper .-> IN
    X -- sí --> L[La usa tal cual]
    X -- no --> E[extraer_acuerdos<br/>salida estructurada]
    L & E --> S((Send))
    S --> R1[revisar_acuerdo 1]
    S --> RN[revisar_acuerdo N]
    S --> CK[comprobar_checklist<br/>lista curada del perfil]
    R1 & RN & CK --> INF[generar_informe<br/>Markdown + JSON]

    subgraph rev["Cada revisar_acuerdo (en paralelo)"]
        direction LR
        H[Recuperación híbrida<br/>+ re-ranking] --> VE[VeredictoPropuesto]
        VE --> VC{¿Cita válida de<br/>articulado o anexo?}
        VC -- sí --> OK[estado]
        VC -- no --> HUM[revision_humana = true]
    end
```

El grafo es el mismo para los dos tipos de documento; lo que cambia es un **perfil**
([`audit/perfiles.py`](asistente_rgpd_ia/audit/perfiles.py)), un dataclass sin jerarquías de clases:

| | Acta | Contrato de encargo |
|---|---|---|
| Puntos | acuerdos (lista numerada tras «Acuerdos») | cláusulas («PRIMERA.», «Cláusula 3», «3.», subapartados «3.1», anexos) |
| Estados | 4 | 5: añade `contrario` |
| Exigen cita del articulado | `conforme`, `incompleto` | `conforme`, `incompleto`, `contrario` (que además exige decir qué contradice) |
| Lista curada | 21 obligaciones del RGPD, la LOPDGDD y el RIA | 13 obligaciones del art. 28.3 RGPD ([`checklist_contrato.yaml`](asistente_rgpd_ia/audit/checklist_contrato.yaml)) |
| Consulta al retriever | obligaciones relacionadas con el acuerdo | obligaciones del encargado (art. 28 RGPD, art. 33 LOPDGDD) relacionadas con la cláusula |
| Informe | obligaciones cubiertas y no cubiertas | tabla por obligación con la cláusula que la trata y su veredicto |

---

## Decisiones de diseño

1. **Citas validadas en código, no en el prompt.** Pedirle al modelo que "no se invente nada" no basta.
   El modelo responde con salida estructurada y [`citations.py`](asistente_rgpd_ia/citations.py)
   comprueba cada `Cita(fragmento, norma, articulo, apartado, texto_literal)`: el texto tiene que estar
   en el cuerpo del fragmento indicado (sin distinguir espacios, mayúsculas ni comillas, y sin puntos
   suspensivos) y la norma, el artículo y el apartado tienen que coincidir con los metadatos del
   fragmento. Así se caza tanto el texto inventado como el texto real atribuido a otro artículo.
   *Resultado: 0 citas inventadas de 158 en la evaluación; en pruebas manuales se descartaron citas
   recortadas con "...".*
2. **Abstención decidida en código.** Si el modelo dice que no encontró la respuesta o no queda ninguna
   cita válida del articulado o los anexos (los considerandos solo complementan), la respuesta es "No
   consta en la normativa consultada" y el texto del modelo se descarta. *Resultado: 7/8 abstenciones
   correctas y ninguna indebida con la configuración por defecto.*
3. **Veredictos cerrados con regla en código.** Estados fijos (cuatro en actas; en contratos, además,
   `contrario`) hacen que la auditoría se pueda medir (matriz de confusión). `conforme`, `incompleto` y
   `contrario` exigen una cita válida del articulado; `incompleto` exige decir qué falta y `contrario`,
   qué contradice. Si no se cumple, el acuerdo va a revisión humana en lugar de
   inventar un estado. *Resultado: ~80 % de exactitud; los fallos sin respaldo van a revisión humana.*
4. **Omisiones a partir de una lista curada.** Generar "lo que falta" libremente es donde más alucina un
   LLM; aquí el modelo solo marca si cada obligación de
   [`checklist.yaml`](asistente_rgpd_ia/audit/checklist.yaml) (verificada contra el corpus por un test)
   está cubierta, y el código corrige lo que no respete la lista (por ejemplo, si el acta trata IA,
   ninguna obligación de IA puede quedar como "no aplica"). *Resultado: precisión del 97 % y recall del 96 %.*
5. **Fuentes separadas.** El respaldo web (Tavily, desactivado por defecto) solo actúa si hay abstención
   o si la pregunta trata de fechas de aplicación o del estado de la norma (patrón de palabras: sin
   coste ni aleatoriedad). Busca solo en dominios oficiales (y descarta en código cualquier otro) y
   muestra los resultados tal cual, con su URL, en un bloque "no verificado": nunca entra en el prompt
   ni entre las citas.
6. **Aviso legal visible** en la interfaz, en el informe de auditoría y aquí.

Y las decisiones técnicas que las hacen posibles:

- **Corpus oficial y con fecha.** Textos consolidados en HTML/XML (EUR-Lex vía la API Cellar, porque
  la web tiene un reto anti-bot; BOE vía su API de datos abiertos), versionados en git. El original del
  RGPD tenía erratas en 26 artículos, y el Reglamento de IA se modificó en 2026: una cita literal sobre un
  texto desfasado no vale. Ver [`data/README.md`](data/README.md).
- **Chunking por artículo y apartado.** Un chunk nunca mezcla artículos; los apartados largos se parten
  por letras repitiendo la frase de entrada. Así una cita puede llegar a "art. 33.1" y no a "página 52".
- **Recuperación híbrida medida, no supuesta.** Los embeddings fallan con referencias exactas ("art.
  28.3", "72 horas"); BM25, con un tokenizador propio que añade tokens de referencia ("28.3",
  "rgpd:28.3"), las encuentra. Pero la evaluación mostró que **el híbrido sin re-ranking es peor que el
  vectorial**: el cross-encoder es quien pone arriba el candidato correcto.
- **Un grafo, dos perfiles.** Actas y contratos comparten el grafo, la recuperación, la validación de
  citas y la regla de revisión humana; un perfil reúne lo que cambia (segmentación, prompts, esquemas,
  consulta, lista curada y estados). La generalización se hizo sin cambiar el comportamiento de las
  actas: se comprobó que sus prompts, esquemas e informes salían idénticos.
- **`contrario` solo en contratos.** En un contrato es el defecto más frecuente y el que más importa
  (subcontratar sin autorización, suprimir los datos a criterio del encargado). Se define como
  contradicción expresa: la cláusula permite lo que la norma prohíbe, o excluye, limita o condiciona lo
  que exige; el silencio nunca es contrario (es `incompleto` o una omisión de la lista curada). Las actas
  mantienen sus cuatro estados para que sus métricas sigan siendo comparables. El alcance es estrecho:
  responsabilidad, indemnizaciones y obligaciones propias del Reglamento de IA son `fuera_de_alcance`.
- **PDF del usuario: se recomponen los párrafos, no se toca la segmentación.** Un PDF no guarda
  párrafos, sino líneas cortadas al ancho de la página, y la segmentación trabaja por líneas (en la
  primera prueba, un acta en PDF perdía la mitad de sus acuerdos). [`documentos.py`](asistente_rgpd_ia/documentos.py)
  extrae el texto con `pypdf` y une las líneas de cada párrafo sin unir encabezados, puntos de lista ni
  firmas. Así el Markdown y el texto siguen dando exactamente lo mismo, y los 17 documentos de evaluación
  impresos a PDF con dos maquetaciones se segmentan igual que su Markdown. En la prueba real, un contrato
  subido en PDF dio las mismas cláusulas y los mismos veredictos erróneos que su Markdown. Para el corpus
  normativo se sigue usando HTML/XML, que marca artículos y apartados.
- **Menos dependencias en retirada.** BM25 (sobre `rank-bm25`) y el re-ranker (sobre
  `sentence-transformers`) son unas pocas líneas propias en lugar de las clases de `langchain-community`.

---

## Evaluación

### Preguntas y respuestas

30 preguntas ([`eval/qa_dataset.jsonl`](eval/qa_dataset.jsonl)): 22 con respuesta en el corpus
(referencias literales, conceptuales, que combinan normas, del Reglamento de IA y con premisa falsa) y
**8 sin respuesta** (fuera de ámbito, como la fianza de un alquiler, y trampas cercanas, como las
cookies o la conservación de currículums). Respuestas con `gpt-4o`, juez de Ragas `gpt-4o`, 5
fragmentos por pregunta y MultiQuery en las tres configuraciones. Resultados completos en
[`eval/results/resumen.md`](eval/results/resumen.md).

| Configuración | Hit@5 | Context precision | Context recall | Faithfulness | Answer relevancy | Abstención correcta | Abstención indebida | Citas válidas | Artículo citado correcto | Latencia |
|---|---|---|---|---|---|---|---|---|---|---|
| Solo vectorial | 95 % | 0.86 | 0.89 | 0.97 | 0.85 | 7/8 | 1/22 | 100 % | 100 % | 4 s |
| Híbrido (BM25 + vectorial) | 91 % | 0.81 | 0.89 | 0.96 | 0.83 | 7/8 | 2/22 | 100 % | 100 % | 4 s |
| **Híbrido + re-ranking** | **100 %** | **0.97** | **1.00** | **0.98** | 0.84 | 7/8 | **0/22** | 100 % | 100 % | 12 s |

*Hit@5*: el artículo esperado está entre los 5 fragmentos. *Abstención correcta*: "No consta" en las
preguntas sin respuesta. *Abstención indebida*: "No consta" en preguntas que sí la tienen. *Artículo
citado correcto*: alguna cita validada es de un artículo esperado (en las respondidas).

**Lectura:**

- **El re-ranking es lo que marca la diferencia**: único con hit@5 del 100 %, context precision 0.97
  y ninguna abstención indebida. El precio es la latencia (~12 s en CPU frente a ~4 s).
- **El híbrido sin re-ranking es algo peor que el vectorial**: al fusionar con RRF, BM25 también aporta
  ruido. Ejemplo: "¿Qué dice el artículo 34 de la LOPDGDD?" se llena de fragmentos del art. 34 *del
  RGPD*, y el sistema se abstiene.
- **Las abstenciones indebidas son "fallos seguros"**: cuando no se recupera el artículo, el sistema
  dice "No consta" en lugar de inventar.
- **El fallo de abstención es siempre el mismo (cookies)**: responde con las condiciones generales del
  consentimiento del RGPD, con citas válidas, sin advertir que la regla específica (la LSSI) no está en
  el corpus. La validación comprueba que cada afirmación tiene respaldo literal, no que el corpus
  contenga la norma *específica* que se pregunta.
- **Sobre Ragas**: *answer relevancy* baja en las referencias literales ("72 horas" no es una pregunta)
  y en las premisas falsas (la respuesta corrige la pregunta). Con 22 preguntas con respuesta, cada una
  son 4,5 puntos: las diferencias pequeñas no son significativas.

### Auditoría de actas

6 actas ([`eval/actas/`](eval/actas/)) con 36 acuerdos y fallos puestos a propósito (12 conformes, 12
incompletos, 7 no accionables y 5 fuera de alcance); dos tratan sistemas de IA y una es narrativa, sin
lista de acuerdos. Cada acta tiene su `esperado.json` con el estado de cada acuerdo, los artículos clave
y la clasificación de las 21 obligaciones (las discutibles se marcan como dudosas y no puntúan); los
veredictos discutibles se revisaron a mano y la revisión queda anotada en cada fichero. Cada
acta se auditó **dos veces**. Resultados completos en
[`eval/results/resumen_auditoria.md`](eval/results/resumen_auditoria.md).

| Métrica | Ejecución 1 | Ejecución 2 |
|---|---|---|
| Exactitud del estado (36 acuerdos) | 83 % | 78 % |
| A revisión humana | 8 % | 8 % |
| Veredictos conforme/incompleto con cita válida | 100 % | 100 % |
| Artículo clave citado | 71 % | 75 % |
| Omisiones: precisión / recall | 97 % / 96 % | 97 % / 96 % |
| Obligaciones de IA marcadas `no_aplica` cuando no aplican | 100 % | 100 % |
| Estabilidad entre ejecuciones | 95 % de los acuerdos · 100 % de las obligaciones | |

Matriz de confusión (ejecución 1; filas: esperado, columnas: obtenido):

| Esperado \ Obtenido | conforme | incompleto | no accionable | fuera de alcance | revisión humana |
|---|---|---|---|---|---|
| **conforme** (12) | 9 | 2 | 0 | 0 | 1 |
| **incompleto** (12) | 1 | 9 | 0 | 0 | 2 |
| **no accionable** (7) | 0 | 0 | 7 | 0 | 0 |
| **fuera de alcance** (5) | 0 | 0 | 0 | 5 | 0 |

**Lectura:**

- **Los estados "fáciles" son perfectos** (no accionable y fuera de alcance: 12/12). Los errores están
  en la frontera conforme / incompleto, que es donde el criterio jurídico es más fino.
- **Tiende a ser más exigente de lo esperado** (2 conformes marcados como incompletos): una formación
  en IA, a la que pide obligaciones del art. 26 que no son del art. 4 (que tras la modificación de 2026
  solo obliga a "apoyar la promoción" de la alfabetización), y una EIPD a la que pide el contenido mínimo
  del art. 35.7, que es el de la propia evaluación. Ambos esperados se revisaron a mano y se mantienen.
- **Cuando no tiene respaldo, no inventa**: los dos incompletos que fallan van a revisión humana porque
  el modelo solo encontró considerandos, y lo mismo un registro de actividades que sí era conforme. El único error "silencioso" es la información por capas: cita
  el art. 11.2 LOPDGDD y da por conforme un acuerdo al que le falta el enlace al resto de la información
  que exige el 11.1.
- **Las omisiones salen de la lista curada con precisión del 97 % y recall del 96 %.** La revisión de los
  esperados destapó que el modelo marcaba como `no_aplica` obligaciones del Reglamento de IA en actas que
  sí tratan IA (por ejemplo, un chatbot que también decide créditos, uso de alto riesgo del anexo III,
  punto 5). Ahora una regla en código lo impide (`coherencia_ia`); el único fallo que queda a la vista son
  dos obligaciones de IA que sí cubre el cribado de CV con IA (acta 02) y salen como no cubiertas.
- Con 36 acuerdos, cada uno son casi 3 puntos de exactitud: las cifras son orientativas.

### Revisión de contratos de encargo

5 contratos sintéticos con empresas ficticias ([`eval/contratos/`](eval/contratos/)): alojamiento en la
nube casi conforme, plantilla de CRM favorable al proveedor, gestoría de nóminas, atención telefónica con
subencargado y cribado de candidaturas con IA. Son 56 cláusulas (24 conformes, 12 incompletas, 9
contrarias, 4 no accionables y 7 fuera de alcance) con estilos de encabezado distintos. Los veredictos
esperados se fijaron antes de ejecutar nada, y el criterio de cada caso frontera queda anotado en su
`esperado.json`. Las cláusulas se compararon con los ejemplos del prompt y las cuatro que eran casi
paráfrasis (65-79 % de parecido) se reescribieron con el mismo defecto, para medir criterio y no memoria. Cada contrato se revisó
**dos veces** con cada una de dos versiones del prompt: resultados en
[`resumen_contratos.md`](eval/results/resumen_contratos.md) (v2) y
[`resumen_contratos_v1.md`](eval/results/resumen_contratos_v1.md).

| Métrica (media de 2 ejecuciones) | v1 | v2 |
|---|---|---|
| Exactitud del estado (56 cláusulas) | 76 % | 78 % |
| A revisión humana | 2 % | 1 % |
| Conforme/incompleto/contrario con cita válida | 100 % | 100 % |
| Artículo clave citado | 92 % | 94 % |
| Artículo y apartado clave citado | 83 % | 86 % |
| Omisiones: precisión / recall | 100 % / 93 % | 100 % / 93 % |
| Estabilidad entre ejecuciones (cláusulas) | 91 % | 98 % |

Matriz de confusión (v2, ejecución 1; filas: esperado, columnas: obtenido):

| Esperado \ Obtenido | conforme | incompleto | contrario | no accionable | fuera de alcance | revisión humana |
|---|---|---|---|---|---|---|
| **conforme** (24) | 15 | 8 | 0 | 0 | 0 | 1 |
| **incompleto** (12) | 0 | 11 | 1 | 0 | 0 | 0 |
| **contrario** (9) | 0 | 2 | 7 | 0 | 0 | 0 |
| **no accionable** (4) | 0 | 1 | 0 | 3 | 0 | 0 |
| **fuera de alcance** (7) | 0 | 0 | 0 | 0 | 7 | 0 |

**Lectura:**

- **`fuera_de_alcance` y `contrario` funcionan**: 7 de 7 fuera de alcance (incluidas una limitación de
  responsabilidad, una indemnidad y las instrucciones de uso del RIA) y 7 de 9 contrarias, también las de
  redacción sutil («la información podrá servir al Proveedor para elaborar estudios de mercado»), con una
  precisión del 88 %.
- **El error principal es sistemático y tiene causa conocida: 8 de 24 conformes salen incompletas.** El
  revisor ve una cláusula y el art. 28.3 entero, pero no el resto del contrato, así que reclama a cada
  cláusula lo que el contrato regula en otra (a la de objeto, por ejemplo, los datos y las obligaciones
  del responsable). La v2 añadió al prompt el criterio de juzgar cada cláusula solo por lo que regula,
  que estaba en los veredictos esperados pero no en el prompt: las listas de «qué falta» se acortan y la
  estabilidad sube del 91 % al 98 %, pero el estado apenas cambia. Es un error conservador: ninguna
  cláusula incompleta, contraria, no accionable o fuera de alcance salió como conforme en ninguna de las
  dos ejecuciones. Se probó una solución de diseño, pasar al revisor el índice del contrato, y no superó
  el criterio fijado de antemano (ver el experimento más abajo).
- **La frontera entre incompleto y contrario es inestable en los dos sentidos**: una notificación de
  brechas condicionada a terminar una investigación interna sale incompleta, y unas instrucciones
  «verbales», que el criterio de referencia considera incompletas, salen contrarias.
- **La v2 se midió sobre el mismo conjunto que destapó el fallo**, así que su mejora es optimista; no se
  ajustó el prompt a casos concretos. Con 56 cláusulas, cada una son casi 2 puntos de exactitud.
- En las omisiones, el único fallo (en las dos ejecuciones) es una remisión genérica a la normativa que
  se toma como cobertura de las obligaciones del responsable.

### Experimento: el índice del contrato (no se adoptó)

**Hipótesis:** si el revisor de cada cláusula recibe un índice del resto del contrato (el encabezado y el
principio del texto de cada cláusula), dejará de reclamarle lo que el contrato regula en otra parte.

**Método:** para no medir sobre el conjunto que destapó el error, se escribió un **conjunto apartado** de
3 contratos y 37 cláusulas ([`eval/contratos_nuevos/`](eval/contratos_nuevos/)) con veredictos fijados
antes de ejecutar nada. Incluye 5 conformes cuyo complemento está en otra cláusula (las que debía
arreglar el índice) y 5 **trampas**: incompletas a las que les falta algo que no está en ninguna parte
del contrato (las que el índice no debía volver indulgentes). La línea base (v2) se ejecutó antes de
tocar el código, y el criterio de adopción también se fijó antes: no más falsos conformes que la línea
base, al menos 15 puntos más de recall de `conforme` y una exactitud que no baje.

| Conjunto apartado (media de 2 ejecuciones) | v2 (línea base) | v3 (índice) | Criterio |
|---|---|---|---|
| Falsos conformes por ejecución | 1 | 2 | ≤ 1 ❌ |
| Recall de `conforme` | 63 % | 70 % | ≥ 78 % ❌ |
| Exactitud del estado | 72 % | 73 % | ≥ 72 % ✅ |
| Trampas acertadas por el motivo correcto | 2,5 de 5 | 3 de 5 | — |

En el conjunto original, un dato optimista, la exactitud pasa del 78 % al 79 %.

**Resultado: no se adoptó**, y el cambio se revirtió (queda en el historial). Lectura:

- El índice acorta mucho las listas de «qué falta», pero casi siempre queda algo y el estado no cambia.
- Parte de lo que falla no es falta de contexto: en las tres cláusulas de datos el modelo dice que faltan
  las «categorías de interesados», aunque nombran a los alumnos, los pacientes o los suscriptores; y
  exige poder devolver los datos donde el contrato solo prevé suprimirlos, contra el criterio de
  referencia.
- El falso conforme nuevo, una cláusula de objeto sin duración en ninguna parte, es el riesgo que
  buscaban las trampas. Con un matiz: en la v2 esa trampa salía incompleta por un motivo equivocado
  (reclamaba otros temas), y contando solo los aciertos por el motivo correcto la v3 no empeora. El
  criterio se aplicó tal como se había fijado.
- Siguientes candidatos, que se medirían igual: llevar al prompt los criterios de referencia que aún no
  están en él y usar el mapa «obligación → cláusula» de la lista curada en lugar del índice.

Resúmenes: [`resumen_contratos_nuevos_v2.md`](eval/results/resumen_contratos_nuevos_v2.md),
[`resumen_contratos_nuevos_v3.md`](eval/results/resumen_contratos_nuevos_v3.md) y
[`resumen_contratos_v3.md`](eval/results/resumen_contratos_v3.md).

### Experimento: los criterios de referencia en el prompt (no se adoptó)

**Hipótesis:** varios errores no son de contexto, sino criterios de referencia del autor que el modelo
no conoce. Si el prompt los recoge como reglas (sin ejemplos) junto con el índice del contrato, que
hace falta para no reclamar a una cláusula lo que regula otra, el revisor acertará más sin volverse
indulgente. Las reglas son siete: nombrar el colectivo basta como categorías de interesados; al
encargado le basta notificar las brechas sin dilación indebida; remitir al art. 32 según el riesgo
basta; una declaración sin obligación verificable es no accionable; fijar una de las opciones del
28.3.g es conforme; condicionar lo exigido es contrario; y un canal distinto del escrito es incompleto.
A la lista curada se le añadió que una remisión genérica a la normativa no cubre ninguna obligación.

**Método:** un **conjunto de control** de 3 contratos y 35 cláusulas
([`eval/contratos_control/`](eval/contratos_control/)), con veredictos fijados antes de ejecutar y,
para cada criterio, **casos** (donde la regla debía cambiar el veredicto) y **contracasos** (donde no
debía volverlo indulgente). La línea base (v2) se ejecutó antes de tocar el código y el criterio de
adopción se fijó también antes: exactitud al menos 10 puntos mayor, ningún falso conforme más y que el
recall de `contrario` y de `incompleto` no baje más de una cláusula.

| Media de 2 ejecuciones | v2 (sistema actual) | v4 (índice + reglas) |
|---|---|---|
| **Control:** exactitud del estado | 63 % | 77 % ✅ |
| **Control:** falsos conformes por ejecución | 0 | 0 ✅ |
| **Control:** recall de `contrario` / `incompleto` | 3 de 4 / 4 de 5 | 4 de 4 / 4 de 5 ✅ |
| Apartado: exactitud · falsos conformes por ejecución | 72 % · 1 | 73 % · **2** |
| Original (dato optimista): exactitud · falsos conformes por ejecución | 78 % · 0 | 85 % · **0,5** |

Por criterio, en el control, funcionan la de no accionable (de 0 a 4 de 4 casos), la de contrario por
condición (de 0 a 2 de 2) y la del art. 32 (de 3 a 4 de 4), y a medias la del complemento en otra
cláusula (de 0 a 2 de 6) y la del fin del encargo (de 1 a 2 de 4). No funcionan la de las categorías de
interesados (0 de 4: el modelo sigue diciendo que falta el colectivo cuando está nombrado), la del canal
(0 de 2: sale contrario) ni la de la remisión genérica en la lista curada (0 de 2).

**Resultado: no se adoptó, aunque cumplía el criterio fijado**, y el cambio se revirtió (queda en el
historial). Es la única vez que la decisión se aparta del criterio pre-registrado, y el motivo es una
prueba que el control no podía dar: en el conjunto apartado aparece un falso conforme nuevo, en las dos
ejecuciones, y es del peor tipo. Una cláusula que solo dice que el encargado «comunicará al responsable
las violaciones de la seguridad de los datos», sin plazo, sale conforme con la explicación de que
cumple la exigencia de notificar «sin dilación indebida». **El modelo atribuye a la cláusula algo que no
dice**, con toda probabilidad inducido por la regla de las brechas. El control no tenía ese contracaso
(una notificación sin plazo), solo el de una notificación condicionada, así que el criterio de adopción
no podía detectarlo; fue un fallo de diseño del conjunto. Además aparece, en una de las dos ejecuciones
del conjunto original, un falso conforme en una cláusula de subencargo que no traslada las obligaciones.

Siguiente paso: precisar la regla de las brechas (si la cláusula no exige notificar sin dilación
indebida, o algo equivalente, es incompleta) y medirla con un control nuevo que incluya la notificación
sin plazo como contracaso.

Resúmenes: [`resumen_contratos_control_v2.md`](eval/results/resumen_contratos_control_v2.md),
[`resumen_contratos_control_v4.md`](eval/results/resumen_contratos_control_v4.md),
[`resumen_contratos_nuevos_v4.md`](eval/results/resumen_contratos_nuevos_v4.md) y
[`resumen_contratos_v4.md`](eval/results/resumen_contratos_v4.md).

---

## Instalación

> Guía rápida para arrancar la interfaz paso a paso: [`docs/ARRANQUE.md`](docs/ARRANQUE.md).

Requisitos: Python 3.14, una clave de OpenAI (Tavily es opcional) y unos 3 GB de disco: PyTorch para
CPU (se instala desde su índice, ya indicado en `requirements.txt`) y el modelo de re-ranking
`BAAI/bge-reranker-v2-m3`, que se descarga la primera vez que se usa. El corpus ya viene en
`data/corpus/`.

```bash
git clone <url-del-repo> asistente-rgpd-ia
cd asistente-rgpd-ia
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # y rellena OPENAI_API_KEY (y TAVILY_API_KEY si usas el respaldo web)
python -m asistente_rgpd_ia.ingest   # construye el índice (embeddings: unos céntimos)
```

En CPU, cada pregunta tarda unos 10 s (unos 6 s son del re-ranking) y la auditoría de un acta de 7
acuerdos, alrededor de un minuto; la revisión de un contrato de 10 cláusulas, entre 1,5 y 2 minutos.
`MODO_RECUPERACION` y `CANDIDATOS_RERANK` en
[`config.py`](asistente_rgpd_ia/config.py) permiten prescindir del re-ranking o aligerarlo.

## Uso

```bash
streamlit run app.py                                     # interfaz: preguntas, actas y contratos (.md, .txt o PDF)

python -m asistente_rgpd_ia.audit.graph eval/actas/acta_01_proveedores.md --salida informe.md
python -m asistente_rgpd_ia.audit.graph eval/contratos/contrato_02_crm.md --perfil contrato
python -m asistente_rgpd_ia.audit.graph contrato.pdf --perfil contrato   # también PDF con texto
python -m asistente_rgpd_ia.audit.procesador_reuniones reunion.mp4   # transcribe y extrae acuerdos

python eval/run_eval.py          # evaluación de preguntas (≈25 min, ≈4-5 $); --solo-metricas sin API
python eval/run_auditoria.py     # evaluación de la auditoría (≈13 min, <1 $); --solo-metricas sin API
python eval/run_auditoria.py --perfil contrato   # evaluación de los contratos (≈17 min); ídem
python eval/run_auditoria.py --perfil contrato_nuevo --sufijo v2   # conjunto apartado, resultados etiquetados

python scripts/descargar_corpus.py   # vuelve a descargar el corpus (después, rehacer la ingesta)
```

## Calidad

```bash
pytest                                        # 258 tests, sin llamadas a APIs ni al modelo de re-ranking
pytest --cov=asistente_rgpd_ia --cov=app      # 93 % de cobertura
ruff check .
```

Los tests usan el corpus real (parseo, chunking, BM25, referencias de las dos listas curadas y de los
conjuntos de evaluación, segmentación de los contratos de evaluación y de un acta y un contrato
sintéticos en PDF) y dobles para todo lo que llama a un modelo (cadena, grafo de auditoría, interfaz con
`streamlit.testing`). [`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta lint y tests en cada
push sin necesidad de secretos.

---

## Estructura del proyecto

```
asistente-rgpd-ia/
├── app.py                         # Interfaz Streamlit (pestañas: Preguntas | Actas | Contratos)
├── asistente_rgpd_ia/
│   ├── config.py                  # Fuentes del corpus, modelos y parámetros
│   ├── prompts.py                 # Plantillas de prompts (preguntas, MultiQuery, auditoría)
│   ├── parseo.py                  # Parseo del HTML de EUR-Lex y del XML del BOE
│   ├── ingest.py                  # Chunking por artículo y apartado, chunks.jsonl e indexación
│   ├── retrieval.py               # BM25 + vectorial (RRF), MultiQuery y re-ranking con cross-encoder
│   ├── cola.py                    # Turnos entre usuarios: re-ranker y revisión de documentos
│   ├── chain.py                   # Cadena RAG: recuperación única, salida estructurada y validación
│   ├── schemas.py                 # Modelos Pydantic y resultados validados
│   ├── citations.py               # Validación de citas literales y abstención (reglas 1 y 2)
│   ├── presentacion.py            # Resaltado de citas, confianza y motivos (sin Streamlit)
│   ├── web_fallback.py            # Respaldo web (Tavily) en dominios oficiales, en un bloque aparte
│   ├── evaluacion.py              # Métricas propias de evaluación (funciones puras)
│   ├── documentos.py              # Texto de los ficheros subidos (.md, .txt y PDF con texto)
│   └── audit/
│       ├── graph.py               # Grafo de auditoría: extracción, revisión en paralelo, checklist (reglas 3 y 4)
│       ├── perfiles.py            # Perfiles acta y contrato; segmentación de acuerdos y de cláusulas
│       ├── report.py              # Informe de auditoría en Markdown y JSON
│       ├── checklist.yaml         # 21 obligaciones curadas con su artículo (actas)
│       ├── checklist_contrato.yaml  # 13 obligaciones del art. 28.3 RGPD (contratos)
│       └── procesador_reuniones.py  # Transcripción y extracción de acuerdos de una reunión
├── data/
│   ├── README.md                  # Fuentes oficiales, versiones y por qué
│   └── corpus/                    # HTML/XML oficiales (versionados) + fuentes.json
├── eval/
│   ├── qa_dataset.jsonl           # 30 preguntas con referencias
│   ├── actas/                     # 6 actas sintéticas + veredictos esperados
│   ├── contratos/                 # 5 contratos sintéticos + veredictos esperados
│   ├── contratos_nuevos/          # 3 contratos apartados para medir cambios (no se usan para ajustar)
│   ├── contratos_control/         # 3 contratos de control con casos y contracasos de cada criterio
│   ├── run_eval.py                # Evaluación de preguntas (Ragas + métricas propias)
│   ├── run_auditoria.py           # Evaluación de la auditoría (--perfil, --sufijo)
│   └── results/                   # Resúmenes versionados (resumen*.md / .json)
├── scripts/descargar_corpus.py    # Descarga del corpus (API Cellar y BOE)
├── tests/                         # 258 tests
├── docs/                          # Guía de arranque (ARRANQUE.md) y capturas
├── pyproject.toml                 # Configuración de ruff y pytest
└── .github/workflows/ci.yml       # Lint + tests
```

---

## Limitaciones

- Solo cubre tres normas. No incluye guías de la AEPD ni del CEPD, ni jurisprudencia.
- El calendario de aplicación del Reglamento de IA es escalonado y puede cambiar: la fecha de la versión
  del corpus importa. El corpus usa el texto consolidado del 27-07-2026 (ver [data/README.md](data/README.md)).
- Los considerandos se toman del texto original publicado en el Diario Oficial (los consolidados no los
  incluyen): no reflejan las correcciones de errores ni los considerandos del reglamento modificador.
  Solo tienen valor explicativo y nunca sirven como base de un veredicto.
- La validación comprueba que cada afirmación tiene respaldo literal, no que el corpus contenga la norma
  específica que se pregunta: a una pregunta sobre cookies (LSSI, fuera del corpus) responde con las
  reglas generales del consentimiento del RGPD en lugar de abstenerse.
- La validación comprueba que la cita existe y está bien atribuida, no que respalde exactamente lo que
  se afirma; eso lo mide la *faithfulness* de Ragas en la evaluación.
- Los veredictos de auditoría son orientativos y están pensados para revisión humana (exactitud en torno
  al 80 %). Los veredictos esperados de las actas sintéticas son criterio del autor y son revisables.
- Los cuatro estados de la auditoría de actas no contemplan un acuerdo **contrario** a la norma (por
  ejemplo, usar casillas premarcadas para el consentimiento): `incompleto` supone ir en la dirección
  correcta. El estado `contrario` existe solo en la revisión de contratos, a propósito, para que las
  métricas de las actas sigan siendo comparables.
- **Varios usuarios a la vez:** el re-ranker ocupa toda la CPU y atiende las peticiones de una en una. Las
  preguntas pasan delante de los documentos: con 4 CPU, una pregunta hecha durante la auditoría de un acta
  de 7 acuerdos tarda 24 s (antes, 114 s); con 2 CPU, 32 s (antes, 123 s). Es una medición por
  configuración. Solo se revisa un documento a la vez: los demás esperan con un aviso.
- **Documentos subidos:** la interfaz y la línea de comandos leen texto, Markdown y PDF con texto
  seleccionable; no leen DOCX ni PDF escaneados (no hay OCR: lo avisan y no revisan nada). La
  recomposición de párrafos se ha probado con maquetaciones sencillas: dos columnas, tablas o números de
  página pueden colar texto en un acuerdo o una cláusula (el informe muestra el texto de cada uno, así
  que se ve).
- **Revisión de contratos:**
  - Da por hecho que el contrato consta por escrito (art. 28.9 RGPD).
  - Revisa el contenido del art. 28 RGPD y del art. 33 LOPDGDD; no revisa responsabilidad,
    indemnizaciones, penalizaciones ni obligaciones propias del Reglamento de IA.
  - El revisor de cada cláusula no ve el resto del contrato, y por eso le reclama lo que el contrato
    regula en otra cláusula (el error principal de la evaluación). Pasarle el índice del contrato no
    superó el criterio de adopción en un conjunto apartado (ver Evaluación); queda abierto.
  - La evaluación son 5 contratos sintéticos con un único criterio de referencia, el del autor.
  - Una cita de la letra h) o del párrafo final del art. 28.3 se muestra como «letras g-h», porque esa es
    la granularidad del fragmento: el texto citado sí se comprueba literalmente.
- La extracción de acuerdos de un acta narrativa puede incluir temas que se aplazaron.
- Los resultados web son de dominios oficiales pero pueden estar desfasados (por ejemplo, una propuesta
  de modificación ya superada): por eso se muestran aparte y sin verificar.
- El re-ranking en CPU añade unos 6 s por consulta.

## Stack

Python 3.14 · LangChain 1.x · LangGraph · OpenAI (gpt-4o, gpt-4o-mini, text-embedding-3-large, Whisper) ·
Chroma · BM25 (rank-bm25) · Cross-encoder (sentence-transformers, bge-reranker-v2-m3) · Pydantic ·
Streamlit · Tavily · Ragas · pytest · ruff · GitHub Actions

## Desarrollo y licencia

Se construyó en diez fases, cada una con su plan y su verificación.

Código bajo licencia [MIT](LICENSE). Los textos normativos de `data/corpus/` son documentos públicos
oficiales (EUR-Lex y BOE) y conservan sus propias condiciones de reutilización.
