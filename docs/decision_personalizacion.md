# Decisión de personalización: asistente de clima y calidad del aire

## 1. El problema

El asistente debe recomendar acciones sobre clima y calidad del aire para un punto del mapa, usando datos que cambian cada hora y documentos de referencia sobre salud y episodios críticos, citando la fuente de cada dato sin inventar. Además, debe analizar cuánto cambió el clima en 10 años y relacionarlo con El Niño y La Niña, con una base de datos que se actualiza cada día.

## 2. Resultado del método de decisión

- RAG: 5 puntos
- PEFT: 1 punto
- Fine-tuning completo: 0 puntos

Ganador claro, sin empate. Como el proyecto está en fase de idea, las respuestas se basan en las características del problema:

- Información cambia seguido: True (clima y aire se actualizan cada hora).
- Formato o tono: False (aún no hay respuestas que medir; evaluaré 20 respuestas y, si 3 o más incumplen, lo cambio a True).
- Dataset grande y de calidad: False (0 ejemplos etiquetados; umbral 200. Mi serie histórica es una fuente para consultar, no para entrenar).
- Presupuesto limitado o iterar rápido: True (proyecto de curso, sin presupuesto para entrenar; necesito ver cambios en menos de un día).
- Múltiples variantes: False (un solo comportamiento).

## 3. Técnica elegida y por qué

Elijo RAG con tres tipos de fuente. Al modelo no le falla el estilo, le falta información: los valores del momento, los datos históricos y qué hacer con ellos. Se los entrego en cada consulta desde (1) APIs públicas, (2) mi base de datos histórica y (3) un corpus pequeño de documentos indexados con normativa y recomendaciones de salud. Así puedo citar la fuente de cada dato y no invento cuando falta información. Descarto fine-tuning y PEFT porque entrenar no enseña valores que cambian cada hora y tengo 0 de los 200 ejemplos necesarios. Para el análisis histórico, el modelo usará funciones que calculan promedios y anomalías sobre la base de datos y el índice ONI, y solo interpretará el resultado.

## 4. Qué necesitaría para ejecutarla

- Documentos a indexar: hoy tengo 0. Meta inicial: 4, así que me faltan 4:
  1. Normativa de episodios críticos de la Región Metropolitana.
  2. Recomendaciones de salud por nivel de calidad del aire.
  3. Guía para poblaciones sensibles y actividad física.
  4. Nota metodológica del índice ONI (El Niño/La Niña).
- Fuentes por API: 4 (clima en vivo, calidad del aire en vivo, clima histórico e índice ONI). Hoy tengo 0 integradas.
- Datos estructurados: serie diaria de 10 años para Santiago (≈3.650 filas) e índice ONI mensual (120 meses). Hoy tengo 0 filas cargadas; un job diario agregará los datos nuevos.
- Evaluación: 10 preguntas con respuesta esperada para medir precisión y exhaustividad de la recuperación sobre este corpus.
- Ejemplos etiquetados: no se necesitan, no uso fine-tuning.
