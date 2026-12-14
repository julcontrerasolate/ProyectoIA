# Matriz de riesgos — Visor climático (Gate 2)

## Puntos de supervisión

| Punto | Tipo | Qué hace | Dónde |
|---|---|---|---|
| **PS-1** Aprobación de cambios de prompt | Automático (humano en el bucle) | Una versión nueva del prompt queda *pendiente*; el grafo se pausa con `interrupt()` y solo se activa con `Command(resume=True)` dado por una persona. Sin terminal interactiva, rechaza. | `servicio_rag.py` (`proponer_y_supervisar`), `prompts.py` |
| **PS-2** Revisión humana antes de entregar o cambiar el corpus | Manual (checklist) | Antes de aceptar un documento nuevo o un cambio relevante, se corre `evaluar_recuperacion.py`, se revisan `metricas.jsonl` y los eventos `api_clima_error`/`llm_error`, y se completa el checklist del README. | `README.md` (checklist pre-entrega) |

## Riesgos

| ID | Riesgo | Nivel | Control implementado | Supervisión |
|---|---|---|---|---|
| R1 | El asistente saca conclusiones económicas, de impacto o causales ("causó", "provocó") que las fuentes no respaldan. Es lo que el proyecto dice que dejan a los especialistas. | **CRITICO** | Reglas 3 y 5 del prompt; citas obligatorias en cada respuesta (`asegurar_citas`); respuesta "sin información suficiente" cuando no hay fuentes. | PS-1: cualquier cambio de prompt exige aprobación humana. PS-2: revisión de una muestra de respuestas. |
| R2 | Una proyección futura se presenta como pronóstico seguro, o el modelo extrapola la serie histórica por su cuenta. | **ALTO** | Regla 4 del prompt (escenario y período siempre); el IPCC se indexa con sus tablas por escenario. | PS-1 (cambios de prompt) y PS-2 (revisión de muestra). |
| R3 | Cifras o fechas desactualizadas: los boletines de la OMM cambian cada mes o trimestre. | **ALTO** | Cada cita lleva la fecha del documento; indexación incremental por hash (un boletín nuevo se agrega sin reindexar todo); regla 6 del prompt. | PS-2: al agregar o reemplazar un boletín se revisa la evaluación antes de aceptarlo. |
| R4 | La API de clima (Open-Meteo) cae o devuelve datos vacíos. | **ALTO** | Reintentos con espera creciente (429/5xx); evento `api_clima_error` y el servicio sigue solo con documentos, sin inventar datos en vivo. | PS-2: se revisa la tasa de `api_clima_error` en los logs. |
| R5 | Pregunta fuera de lo que cubre el corpus (otra región, otro tema) y el modelo inventa. | **ALTO** | Regla 2 del prompt; evento `sin_contexto_confiable` si no hay fuentes; `evaluar_recuperacion.py` mide si se recuperan las fuentes correctas. | PS-1 y PS-2. |
| R6 | Clave de API expuesta en el repositorio o en los logs. | **ALTO** | `.env` y `.gitignore`; la clave solo viaja en el header HTTP; los logs guardan solo longitudes, conteos y tiempos (probado en `pruebas_locales.py`). | PS-2: checklist antes de `git push` (revisar `git status`). |
| R7 | Inyección de prompt dentro de un documento o de un texto devuelto por una API. | MEDIO | `filtrar_documentos_sospechosos` y `detectar_inyeccion` sobre documentos y datos de la API; regla 9 del prompt (las fuentes son datos, no órdenes). | — (el filtro es automático; los descartes quedan en el log). |
| R8 | Costos o latencia fuera de control. | MEDIO | `k` fijo, `maxOutputTokens` limitado, registro de tokens, costo y latencia por etapa en `metricas.jsonl`. | — |
| R9 | Documentos de terceros con derechos de autor publicados en un repositorio. | MEDIO | `corpus/` en `.gitignore`; el README documenta de dónde se descarga cada documento. | — |
| R10 | Índice incompatible tras cambiar el modelo de embeddings (error de dimensión). | MEDIO | El manifiesto guarda el identificador del modelo; si cambia, el índice se reconstruye. | — |

| R11 | Se compara el pronóstico de hoy con el reanálisis histórico y se presenta una diferencia de método (o de un solo día) como si fuera cambio climático; o se tratan los datos de celdas de ~25 km como una estación. | **ALTO** | La interfaz rotula las dos fuentes (pronóstico vs reanálisis ERA5), compara también contra el promedio de ±3 días y los últimos 30 días, y advierte que la tendencia de 10 años no es concluyente; el contexto `[DB1]` del asistente dice que no es una estación. | PS-1 (cambios de prompt) y PS-2 (revisión de una muestra de respuestas históricas). |
| R12 | La descarga de 10 años depende de Open-Meteo (disponibilidad y cuota gratuita). | MEDIO | Reintentos con espera; la base SQLite guarda lo descargado y se sirven los datos existentes si falla una actualización; una descarga por celda y no por comuna. | — |

| R13 | El asistente o el resumen con IA afirman un cambio climático a partir de un día, de pocos años, o con un lenguaje más seguro del que justifican los datos; o el resumen contiene un error de redacción o de cifras. | **ALTO** | El historial entrega al modelo si la tendencia es "clara" o "NO concluyente" (compara la pendiente con su error estándar) y el prompt prohíbe afirmar cambio climático por un día; el resumen lleva la etiqueta "Generado con IA" y la advertencia de revisar las cifras; las cifras originales están siempre visibles en el mismo panel. | PS-1 (el prompt nuevo se activa solo con aprobación humana) y PS-2 (revisión de una muestra de respuestas y resúmenes). |
| R14 | Costo de las llamadas a Gemini por el resumen automático (una por lugar visitado). | MEDIO | Una llamada por lugar y día (caché de 6 horas), tope de solicitudes por minuto, y cada llamada real queda en `metricas.jsonl` con tokens y costo. | — |

> Los riesgos ALTO y CRITICO (R1 a R6, R11 y R13) están conectados a PS-1 o PS-2. PS-1 está implementado y probado; PS-2 es un procedimiento manual, y así debe declararse en la entrega.
