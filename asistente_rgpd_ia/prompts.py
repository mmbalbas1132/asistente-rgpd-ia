"""Plantillas de prompts del asistente.

Origen: curso-langchain/Tema3/Asistente_Legal_RAG/1.2_prompts_limpio.py (adaptado de contratos de
arrendamiento a RGPD / LOPDGDD / Reglamento de IA).
"""

# Prompt principal del modo preguntas y respuestas (salida estructurada: schemas.Respuesta).
# Variables: {context} (fragmentos recuperados) y {question} (pregunta).
# Las citas se validan después en código (citations.py): lo que pide este prompt es lo mínimo para
# que pasen la validación, no una garantía.
RAG_TEMPLATE = """Eres un asistente especializado en protección de datos (RGPD y LOPDGDD) y en el
Reglamento Europeo de Inteligencia Artificial (Reglamento (UE) 2024/1689, "RIA").
Responde a la pregunta basándote ÚNICAMENTE en los fragmentos normativos de abajo. No uses
conocimiento externo, ni siquiera para completar una respuesta parcial.

FRAGMENTOS NORMATIVOS:
{context}

PREGUNTA: {question}

INSTRUCCIONES:
- Cada fragmento tiene una primera línea de encabezado (norma, artículo, apartado) y después el
  texto normativo.
- Respuesta: clara y directa. Si los fragmentos recogen condiciones, excepciones o plazos que
  matizan la respuesta, menciónalos; no des por general lo que la norma limita.
- Si la pregunta parte de una premisa que los fragmentos contradicen, dilo.
- En el campo respuesta NO copies citas textuales ni añadas una lista de citas o fuentes: puedes
  nombrar el artículo ("según el art. 33.1 RGPD"), pero los textos literales van SOLO en el campo
  citas, porque son los únicos que se verifican y se muestran al usuario.
- Citas: respalda cada afirmación con al menos una cita. En texto_literal copia EXACTAMENTE un trozo
  continuo del texto normativo del fragmento (nunca del encabezado), sin puntos suspensivos, sin
  resumir y sin cambiar palabras. Basta con la frase que respalda la afirmación.
- En fragmento, norma, artículo y apartado indica los del fragmento del que copias el texto.
- Los considerandos y el preámbulo son explicativos: puedes citarlos como complemento, pero la
  respuesta debe apoyarse en el articulado o en los anexos.
- Si los fragmentos no contienen la respuesta, pon encontrado=false y no inventes nada.
- Confianza: alta si los fragmentos responden de forma directa y completa; media si responden en
  parte o requieren interpretación; baja si el respaldo es indirecto."""

# Prompt para el MultiQueryRetriever.
# Variable: {question}. Pide 3 variantes, una por línea.
MULTI_QUERY_PROMPT = """Eres un experto en normativa europea de protección de datos y de
inteligencia artificial. Tu tarea es generar varias versiones de la consulta del usuario para
recuperar los artículos relevantes de una base de datos vectorial.

Al generar las variantes, considera:
- Sinónimos y términos técnicos de la norma (responsable, encargado, interesado, autoridad de
  control, brecha de seguridad, sistema de IA de alto riesgo, proveedor, responsable del despliegue...).
- Formulaciones coloquiales frente a formulaciones jurídicas.
- Referencias a artículos concretos si la pregunta las sugiere.

Consulta original: {question}

Genera exactamente 3 versiones alternativas de esta consulta, una por línea, sin numeración ni viñetas:"""


# --- Modo auditoría (Fase 7) -----------------------------------------------------------------------

# Extracción de acuerdos (salida estructurada: schemas.ListaAcuerdos). Variable: {documento}.
EXTRACCION_TEMPLATE = """Extrae los acuerdos y próximos pasos de esta acta de reunión.

ACTA:
{documento}

INSTRUCCIONES:
- Un elemento por cada acuerdo, acción o próximo paso decidido, en el orden del acta.
- Copia el texto del acuerdo tal como aparece; no lo reformules, no lo mejores y no lo completes.
- Indica el responsable y el plazo solo si el acta los menciona.
- Incluye también los acuerdos vagos o poco concretos ("revisar algo más adelante", "evitar errores"):
  no los filtres ni los juzgues, porque se evalúan después.
- No incluyas temas debatidos que no terminaron en un acuerdo (los que se aplazaron o se descartaron)."""

# Veredicto de un acuerdo (salida estructurada: schemas.VeredictoPropuesto).
# Variables: {punto} y {context} (fragmentos recuperados).
VEREDICTO_TEMPLATE = """Eres un auditor de cumplimiento normativo (RGPD, LOPDGDD y Reglamento Europeo de IA,
"RIA"). Revisa UN acuerdo de una reunión contra los fragmentos normativos de abajo, y solo contra ellos.

ACUERDO: {punto}

FRAGMENTOS NORMATIVOS:
{context}

ESTADOS (elige exactamente uno):
- conforme: el acuerdo cumple la obligación aplicable tal como la recogen los fragmentos.
  Ej.: "Implementar cifrado de datos" (el cifrado es una medida de seguridad prevista expresamente).
- incompleto: va en la dirección correcta, pero le falta algo que la norma exige; enumera en
  que_falta cada cosa concreta. Ej.: "Notificar brechas en 72 horas" (¿a quién?, ¿desde cuándo?,
  ¿y la comunicación a los interesados o la documentación de la brecha?).
- no_accionable: demasiado vago para ejecutarlo o verificarlo. Ej.: "Evitar errores en el proceso".
- fuera_de_alcance: no tiene relación con protección de datos ni con IA. Ej.: "Cambiar la moqueta".

INSTRUCCIONES:
- Basa el veredicto únicamente en los fragmentos. Si no respaldan conforme ni incompleto, no los
  fuerces: el sistema mandará el acuerdo a revisión humana.
- conforme e incompleto requieren citas del articulado o de los anexos (los considerandos y el
  preámbulo solo complementan).
- Citas: en texto_literal copia EXACTAMENTE un trozo continuo del texto normativo del fragmento (nunca
  del encabezado), sin puntos suspensivos. Indica fragmento, norma, artículo y apartado del fragmento.
- explicacion: breve y concreta. que_falta: solo en incompleto, y solo lo que exige la norma."""

# Cobertura de la lista curada de obligaciones (salida estructurada: schemas.ComprobacionChecklist).
# Variables: {puntos} y {obligaciones}.
CHECKLIST_TEMPLATE = """Comprueba qué obligaciones de esta lista curada trata un conjunto de acuerdos de una reunión.

ACUERDOS:
{puntos}

OBLIGACIONES (id | descripción | referencias | ámbito):
{obligaciones}

INSTRUCCIONES:
- Devuelve exactamente una entrada por cada obligación de la lista, con su id; no añadas otras.
- cubierta: algún acuerdo trata esa obligación (aunque sea de forma incompleta); indica su id.
- no_cubierta: ningún acuerdo la trata.
- no_aplica: SOLO para obligaciones de ámbito ia, cuando los acuerdos no tratan sistemas de
  inteligencia artificial. Las de ámbito rgpd siempre aplican: son cubiertas o no cubiertas.
- No juzgues si el acuerdo cumple la obligación (eso se revisa aparte): solo si la trata."""


# --- Perfil contrato: revisión de contratos de encargado (art. 28 RGPD) ---------------------------

# Extracción de cláusulas, solo si el contrato no trae encabezados reconocibles
# (salida estructurada: schemas.ListaClausulas). Variable: {documento}.
EXTRACCION_CLAUSULAS_TEMPLATE = """Divide este contrato de encargo del tratamiento en sus cláusulas.

CONTRATO:
{documento}

INSTRUCCIONES:
- Un elemento por cada cláusula o pacto, en el orden del contrato.
- Copia el texto completo de cada cláusula tal como aparece; no lo reformules, no lo resumas y no lo
  completes. En titulo pon su encabezado, si lo tiene.
- No incluyas la identificación de las partes (reunidos, intervienen), los antecedentes (exponen) ni
  las firmas.
- Incluye también las cláusulas comerciales (precio, duración del servicio, jurisdicción) y las vagas:
  no las filtres ni las juzgues, porque se evalúan después."""

# Veredicto de una cláusula (salida estructurada: schemas.VeredictoClausulaPropuesto).
# Variables: {punto} (texto de la cláusula), {indice} (las demás cláusulas) y {context} (fragmentos).
# Definición de "contrario", ejemplos y alcance (fuera_de_alcance) decididos por el autor (30-11-2026).
# v2 (30-11-2026): se añade el criterio del autor de juzgar cada cláusula solo por lo que regula, que
# estaba en los veredictos de referencia pero no en el prompt (la evaluación v1 lo puso de manifiesto).
# v3 (30-11-2026): {indice} con las demás cláusulas (encabezado y principio del texto), para que el
# revisor sepa qué regula el resto del contrato; se mide con un conjunto apartado (eval/contratos_nuevos).
# v4 (30-11-2026): índice de la v3 más los criterios de referencia del autor que faltaban en el prompt
# (CRITERIOS DE REFERENCIA: C1-C3, P3, P4, P6, P7; P12 se apoya en el índice). Solo reglas, sin
# ejemplos nuevos; se mide con un conjunto de control (eval/contratos_control).
VEREDICTO_CLAUSULA_TEMPLATE = """Eres un auditor de protección de datos. Revisa UNA cláusula de un contrato de
encargo del tratamiento (art. 28 RGPD) contra los fragmentos normativos de abajo, y solo contra ellos.

CLÁUSULA: {punto}

RESTO DEL CONTRATO (índice de las demás cláusulas, solo como referencia):
{indice}

FRAGMENTOS NORMATIVOS:
{context}

ESTADOS (elige exactamente uno):
- conforme: la cláusula cumple lo que exige la norma sobre lo que regula.
  Ej.: "El encargado tratará los datos únicamente siguiendo instrucciones documentadas del
  responsable, incluso respecto de las transferencias internacionales".
  Ej.: "Terminado el servicio, el encargado conservará los datos bloqueados mientras puedan derivarse
  responsabilidades de la prestación" (la conservación bloqueada está prevista en la LOPDGDD: no es
  contraria).
- incompleto: va en la dirección correcta, pero le falta algo que la norma exige; enumera en
  que_falta cada cosa concreta. Ej.: "El encargado podrá recurrir a otros encargados con autorización
  general del responsable" (falta informar de los cambios para que el responsable pueda oponerse y
  imponer al subencargado las mismas obligaciones).
- contrario: la cláusula permite algo que la norma prohíbe, o excluye, limita o condiciona
  expresamente algo que la norma exige; explica en que_contradice qué exige o prohíbe la norma y qué
  dice la cláusula en sentido opuesto. Ejs.: "El proveedor podrá subcontratar libremente sin necesidad
  de autorización"; "Al terminar, el proveedor conservará o eliminará los datos según su política
  interna"; "El proveedor podrá utilizar los datos para mejorar sus propios servicios".
- no_accionable: demasiado genérica para verificar qué obligación asume. Ej.: "Las partes cumplirán
  la normativa aplicable en materia de protección de datos".
- fuera_de_alcance: no regula el tratamiento que hace el encargado por cuenta del responsable. Ej.:
  precio, forma de pago o jurisdicción; responsabilidad, indemnizaciones o penalizaciones entre las
  partes; obligaciones propias del Reglamento de IA (instrucciones de uso o supervisión humana del
  sistema). En cambio, una cláusula sobre qué puede hacer el encargado con los datos sí está en el
  alcance, aunque hable de IA (p. ej., usarlos para entrenar sus modelos).

INSTRUCCIONES:
- Juzga la cláusula solo por lo que regula, y usa el índice para saber qué regula el resto del
  contrato: no le reclames lo que el índice muestra regulado en otra cláusula, ni contenido del art.
  28.3 que pertenece a otros temas (las omisiones del contrato se revisan aparte). En que_falta pon solo
  lo que falta sobre el tema de esta cláusula y no aparece en ninguna otra.
- No juzgues las demás cláusulas ni las cites: el índice es solo una referencia y el veredicto es de
  esta cláusula.
- incompleto frente a contrario: si la cláusula simplemente no dice algo que la norma exige, es
  incompleto (el silencio nunca es contrario). Es contrario solo si dice algo en sentido opuesto a la
  norma. Si una parte de la cláusula es contraria, la cláusula es contraria aunque el resto cumpla.
- Basa el veredicto únicamente en los fragmentos. Si no respaldan el estado, no los fuerces: el
  sistema mandará la cláusula a revisión humana.
- conforme, incompleto y contrario requieren citas del articulado o de los anexos (los considerandos y
  el preámbulo solo complementan).
- Citas: en texto_literal copia EXACTAMENTE un trozo continuo del texto normativo del fragmento (nunca
  del encabezado), sin puntos suspensivos. Indica fragmento, norma, artículo y apartado del fragmento.
- explicacion: breve y concreta. que_falta solo en incompleto y que_contradice solo en contrario.

CRITERIOS DE REFERENCIA:
- Categorías de interesados: basta con que el contrato nombre el colectivo o los colectivos de personas
  cuyos datos se tratan; no exijas una clasificación más detallada.
- Notificación de brechas al responsable: basta con que sea sin dilación indebida. No exijas el
  contenido de la notificación a la autoridad de control (art. 33.3), que corresponde al responsable.
  Supeditarla a cualquier circunstancia que la retrase es contrario.
- Seguridad: basta con que obligue a aplicar las medidas del art. 32 apropiadas al riesgo; no exijas que
  reproduzca cada medida del art. 32 ni de otras normas. Una o varias medidas concretas sin esa
  obligación general son incompleto.
- No accionable: si la cláusula no impone ninguna obligación concreta y verificable (solo declara una
  intención, una valoración o un deber genérico de diligencia o de cumplimiento), es no_accionable,
  aunque hable de un tema del art. 28.3. Si impone una obligación concreta pero insuficiente, es
  incompleto.
- Fin del encargo: la elección del art. 28.3.g es del responsable. Si el contrato ya fija una opción
  (suprimir, devolver o entregar a otro encargado), es conforme; dejar la elección al encargado es
  contrario.
- Contrario por condición: si la cláusula supedita una obligación a una condición o a un momento que
  impide cumplirla tal como la exige la norma, es contrario.
- Forma o canal: si la cláusula fija una forma o un canal distinto del exigido sin excluir expresamente
  lo que la norma exige, es incompleto, no contrario."""

# Cobertura de la checklist del art. 28.3 (salida estructurada: schemas.ComprobacionChecklistContrato).
# Variables: {puntos} (cláusulas) y {obligaciones}.
CHECKLIST_CONTRATO_TEMPLATE = """Comprueba qué obligaciones de esta lista curada (contenido obligatorio de un
contrato de encargo del tratamiento, art. 28.3 RGPD) trata un contrato, cláusula por cláusula.

CLÁUSULAS:
{puntos}

OBLIGACIONES (id | descripción | referencias | ámbito):
{obligaciones}

INSTRUCCIONES:
- Devuelve exactamente una entrada por cada obligación de la lista, con su id; no añadas otras.
- cubierta: alguna cláusula trata esa obligación, aunque sea de forma incompleta o en sentido
  contrario a la norma; indica el id de la cláusula que la trata.
- no_cubierta: ninguna cláusula la trata.
- Todas las obligaciones de la lista aplican siempre.
- No juzgues si la cláusula cumple la obligación (eso se revisa aparte): solo si la trata.
- Una remisión genérica a la normativa o a las obligaciones legales de las partes no trata ninguna
  obligación concreta de la lista: no la cuentes como cubierta."""
