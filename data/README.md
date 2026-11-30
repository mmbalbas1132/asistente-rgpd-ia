# Corpus normativo

Textos oficiales en español, guardados **sin modificar** en `data/corpus/`. El registro de qué se
descargó, de dónde, cuándo y con qué huella (sha256) está en [`corpus/fuentes.json`](corpus/fuentes.json).

| Norma | Fichero | Versión | Qué se usa |
|---|---|---|---|
| RGPD — Reglamento (UE) 2016/679 | `rgpd_consolidado.html` | Consolidado [02016R0679-20160504](https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:02016R0679-20160504) (incluye las correcciones de errores C1 y C2) | Articulado |
| | `rgpd_original.html` | DO L 119 de 4.5.2016 — [32016R0679](https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32016R0679) | Considerandos |
| Reglamento de IA — Reglamento (UE) 2024/1689 | `ria_consolidado.html` | Consolidado [02024R1689-20260727](https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:02024R1689-20260727) (incluye la modificación del Reglamento (UE) 2026/1744 y dos correcciones de errores) | Articulado y anexos |
| | `ria_original.html` | DO L de 12.7.2024 — [32024R1689](https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32024R1689) | Considerandos |
| LOPDGDD — Ley Orgánica 3/2018 | `lopdgdd.xml` | [BOE-A-2018-16673](https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673), texto consolidado (última modificación: 28-12-2025) | Articulado, disposiciones y preámbulo |

Descargado el 29-11-2026. Para actualizarlo:

    python scripts/descargar_corpus.py
    python -m asistente_rgpd_ia.ingest

## Por qué estas fuentes

- **HTML/XML en lugar de PDF.** Los textos de EUR-Lex traen identificadores ELI por artículo
  (`art_33`), considerando (`rct_85`), capítulo (`cpt_IV`) y anexo (`anx_III`); el XML del BOE viene
  por bloques (artículos y disposiciones). Partir por artículo y apartado es así fiable, cosa que con un
  PDF no lo es.
- **Textos consolidados para el articulado.** El texto original del RGPD publicado en el Diario
  Oficial tiene erratas que se corrigieron después: 26 artículos difieren de la versión consolidada (por
  ejemplo, el art. 3.2 decía «residan» donde ahora dice «se encuentren»). Como el proyecto valida citas
  literales, la versión del texto importa.
- **Considerandos del texto original.** Los textos consolidados no incluyen los considerandos, así que se
  toman del Diario Oficial. Limitación asumida: no reflejan las correcciones de errores ni los
  considerandos propios del reglamento modificador. Los considerandos se indexan con `tipo="considerando"`
  y nunca sirven como base legal de un veredicto.
- **LOPDGDD desde la API de datos abiertos del BOE.** Cada bloque trae todas sus versiones; se usa la
  última (la vigente). Las notas del BOE («Se modifica por…») se descartan.

## Cómo se descarga

La web `eur-lex.europa.eu` tiene un reto anti-bot (AWS WAF) que exige JavaScript, así que no sirve para
descargas automáticas. Se usa la API REST oficial de la Oficina de Publicaciones (Cellar), negociando
formato e idioma con cabeceras:

    curl -L -H "Accept: application/xhtml+xml" -H "Accept-Language: spa" \
         https://publications.europa.eu/resource/celex/02016R0679-20160504

Las versiones consolidadas disponibles de un acto se pueden consultar en el punto SPARQL de la Oficina
de Publicaciones (`https://publications.europa.eu/webapi/rdf/sparql`, propiedad
`cdm:act_consolidated_based_on_resource_legal`).

## Por qué el corpus va en git

Son unos 4 MB de texto público. Versionarlo:
- **fija la versión exacta de la norma** con la que se miden la ingesta, los tests y la evaluación (las
  normas cambian: el Reglamento de IA se modificó en 2026);
- permite ejecutar los tests de parseo y troceado **sin red** (también en CI);
- deja el proyecto reproducible aunque las fuentes cambien de URL o de formato.

## Archivos generados (no se suben a git)

- `data/chunks.jsonl`: chunks con su texto y metadatos (lo usa BM25).
- `data/chroma_db/`: base vectorial.

Ambos se regeneran con `python -m asistente_rgpd_ia.ingest` (`--sin-embeddings` para generar solo el
JSONL sin llamar a la API).
