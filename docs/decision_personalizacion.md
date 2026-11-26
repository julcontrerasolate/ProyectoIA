# Decisión de personalización: asistente de clima y calidad del aire

## 1. El problema

El asistente debe recomendar acciones sobre clima y calidad del aire para un punto del mapa, usando datos que cambian cada hora y citando la fuente de cada dato sin inventar. Además, debe analizar cuánto cambió el clima en 10 años y relacionarlo con El Niño y La Niña, con una base de datos que se actualiza cada día.

## 2. Resultado del método de decisión

- RAG: 5 puntos
- PEFT: 1 punto
- Fine-tuning completo: 0 puntos

Ganador claro, sin empate. Como el proyecto está en fase de idea, las respuestas se basan en las características del problema:

- Información cambia seguido: True (clima y aire se actualizan cada hora).
- Formato o tono: False (aún no hay respuestas que medir; evaluaré 20 respuestas en el Gate 2 y, si 3 o más incumplen, lo cambio a True).
- Dataset grande y de calidad: False (0 ejemplos etiquetados; umbral 200. Mi serie histórica es una fuente para consultar, no para entrenar).
- Presupuesto limitado o iterar rápido: True (proyecto de curso, sin presupuesto para entrenar; necesito ver cambios en menos de un día).
- Múltiples variantes: False (un solo comportamiento).

## 3. Técnica elegida y por qué

Elijo RAG con consulta a APIs y base de datos. Al modelo no le falla el estilo, le falta información: los valores del momento y los datos históricos. Se los entrego en cada consulta desde APIs públicas y desde mi base de datos, y así puedo citar la fuente de cada dato, lo que sostiene mi criterio de no inventar. Descarto fine-tuning y PEFT porque entrenar no enseña valores que cambian cada hora y tengo 0 de los 200 ejemplos necesarios. Para el análisis histórico, el modelo usará funciones que calculan promedios y anomalías sobre la base de datos y el índice ONI, y solo interpretará el resultado.

## 4. Qué necesitaría para ejecutarla

- Fuentes por API: 4 (clima en vivo, calidad del aire en vivo, clima histórico e índice ONI). Hoy tengo 0 integradas.
- Datos estructurados: serie diaria de 10 años para Santiago (≈3.650 filas) e índice ONI mensual (120 meses). Hoy tengo 0 filas cargadas; un job diario agregará los datos nuevos.
- Documentos a indexar: 0 por ahora; si más adelante necesito una fuente para interpretar los niveles de calidad del aire, sumaré 1 documento o una tabla de referencia.
- Evaluación: 10 preguntas para probar que las respuestas citan la fuente correcta.
- Ejemplos etiquetados: no se necesitan, no uso fine-tuning.
