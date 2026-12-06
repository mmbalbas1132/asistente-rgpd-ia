# Cómo arrancar la aplicación

Guía rápida para abrir la interfaz web del asistente. La instalación completa está en el
[README](../README.md#instalación).

## La primera vez (solo una vez)

1. Crea el entorno e instala las dependencias (unos 3 GB):

   ```bash
   python3.14 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Crea el fichero `.env` con tus claves. El proyecto trae una **plantilla**, `.env.example`, con
   todas las variables que necesita la aplicación, comentadas y con valores de ejemplo. Cópiala con el
   nombre `.env`:

   ```bash
   cp .env.example .env
   ```

   Después abre `.env` y sustituye cada valor de ejemplo (`your-...`, `sk-your-...`) por tu clave, sin
   comillas ni espacios:

   | Variable | ¿Obligatoria? | Para qué sirve |
   |---|---|---|
   | `OPENAI_API_KEY` | Sí | Embeddings, respuestas y veredictos |
   | `TAVILY_API_KEY` | No | Respaldo web en dominios oficiales |
   | `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | No | Trazas en LangSmith: pon `LANGSMITH_TRACING=true` solo si tienes clave |
   | `LANGSMITH_ENDPOINT` | No | Región de tu cuenta de LangSmith (viene la de la UE; la plantilla explica cómo cambiarla) |

   Por ejemplo: `OPENAI_API_KEY=sk-proj-...` (tu clave real). Las variables opcionales que no uses
   pueden quedarse con el valor de ejemplo.

   - `.env.example` sí está en el repositorio y no debe contener claves: es solo el modelo.
   - `.env` guarda tus claves reales y **nunca se sube** a GitHub (está en `.gitignore`).
   - Los nombres que empiezan por punto son ficheros ocultos: si no los ves, usa `ls -a` o activa los
     ficheros ocultos en tu editor.

3. Construye el índice de la normativa (tarda unos minutos y cuesta unos céntimos de OpenAI):

   ```bash
   python -m asistente_rgpd_ia.ingest
   ```

## Cada vez que quieras usarla

Desde la carpeta del proyecto:

```bash
source .venv/bin/activate
streamlit run app.py
```

Cuando la terminal muestre `Local URL: http://localhost:8501`, abre esa dirección en el navegador.

- Al arrancar verás `Loading weights: 100%`: es el modelo que ordena los fragmentos por relevancia.
  La primera vez se descarga (unos 2 GB) y tarda más.
- Mientras uses la aplicación, deja abierta la terminal. Para pararla, pulsa `Ctrl+C`.
- Los avisos sobre WSL o sobre `streamlit skills` son informativos y se pueden ignorar.

## Qué encontrarás

| Pestaña | Para qué sirve |
|---|---|
| 💬 Preguntas | Preguntas sobre el RGPD, la LOPDGDD y el Reglamento de IA, con citas verificadas o "No consta" |
| 📝 Auditoría de actas | Revisa los acuerdos de un acta (.md, .txt o PDF con texto) |
| 📑 Revisión de contratos | Revisa un contrato de encargo del tratamiento frente al art. 28 RGPD |

Cada pestaña tiene un botón para cargar un ejemplo. Una pregunta tarda unos 10 segundos; un acta,
alrededor de un minuto, y un contrato, unos 2 minutos.

## Si algo falla

| Problema | Solución |
|---|---|
| `streamlit: command not found` | Falta activar el entorno: `source .venv/bin/activate` |
| Error de clave de OpenAI | Revisa `OPENAI_API_KEY` en el fichero `.env` |
| Error de que no encuentra `data/chunks.jsonl`, o no recupera ningún fragmento | Falta el índice: ejecuta la ingesta (paso 3 de la primera vez) |
| `Port 8501 is already in use` | Ya hay otra copia abierta: ciérrala con `Ctrl+C` o usa `streamlit run app.py --server.port 8502` |
| En WSL, el navegador no se abre solo | Copia `http://localhost:8501` en el navegador de Windows |
