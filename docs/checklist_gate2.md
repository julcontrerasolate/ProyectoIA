# GATE 2 - CHECKLIST DE ENTREGA PROYECTO

**NOMBRE PROYECTO:** ProyectoIA — Visor climático con IA generativa (Julio Contreras)

> Estado al 2026-11-30. Las casillas pendientes dicen qué comando falta ejecutar.

## 1. Pipeline RAG Funcional - 25%

- [x] El corpus se indexa y el índice queda guardado para reutilizarlo.
  - Evidencia: primera corrida `indice_creado: nuevos=4`; las siguientes `indice_reutilizado: sin_cambios=4`. El índice vive en `proyecto/indice_gate2/` y el manifiesto guarda el hash de cada documento (actualización incremental).
- [x] El sistema recupera fragmentos del índice y genera una respuesta de punta a punta.
  - Evidencia: corrida real con `gemini-3.5-flash-lite`; la traza muestra `datos_api_obtenidos`, `documentos_recuperados` (n = 4), `consumo_llm` y `citas_verificadas`, y termina con "Proceso terminado sin errores".

## 2. Seguridad, versionado y gobernanza - 20%

- [ ] Probé el filtro contra prompt injection y guardé el resultado.
  - Hecho: 8 ataques detectados, 5 textos normales sin marcar, 171 fragmentos del corpus sin falsos positivos, y un documento envenenado que se descarta antes de llegar al modelo.
  - **Pendiente:** ejecutar `py pruebas_locales.py` con la versión nueva; guarda el resultado en `resultados_pruebas_locales.json`. Luego marcar esta casilla.
- [x] Tengo un registro de las versiones del prompt y puedo identificar cuál está activa.
  - Evidencia: `proyecto/prompts/registro.json` (versión, huella, estado). Cada consulta registra `prompt_version` con la versión y la huella activas (en la corrida: `v2`, `2cc18226334b`).
- [x] Tengo una matriz de riesgos PROPIA con sus controles.
  - Evidencia: `proyecto/riesgos.md` (10 riesgos con nivel, control y punto de supervisión). Revísala y ajusta lo que no refleje tu proyecto: tiene que ser tuya.

## 3. Calidad de recuperación y citación - 15%

- [x] Medí precisión y exhaustividad con preguntas de mi propio corpus.
  - Evidencia: `py evaluar_recuperacion.py`, 12 preguntas sobre el IPCC y la OMM. Precisión@4 = 0,35; exhaustividad de fuentes = 1,00; acierto@4 = 1,00. Detalle en `eval/resultados.json`.
  - Nota: la precisión tiene un techo de 0,25 por pregunta cuando hay un solo fragmento relevante (explicado en el README).
- [ ] Las respuestas citan sus fuentes y puedo abrirlas para comprobar que respaldan lo que se afirma.
  - Hecho: cada fuente trae título, institución, fecha, URL, sección y número de fragmento.
  - **Pendiente:** en tu corrida el modelo citó `[F1, F2, F3]` (formato que no se leía) y `[Regla 10]` (una regla, no una fuente). Ya está corregido; vuelve a ejecutar `py servicio_rag.py` y confirma que la respuesta trae `"citas"` con etiquetas válidas y sin "Fuentes recuperadas (el modelo no las citó...)". Luego abre una URL de `fuentes` y comprueba que respalda la afirmación.

## 4. Personalización justificada - 15%

- [x] Expliqué por qué elegí RAG para mi caso y comparé esa decisión con fine-tuning y PEFT.
  - Evidencia: `decision_personalizacion.md` (RAG 5 puntos, PEFT 1, fine-tuning completo 0; ganador claro, con la justificación de cada respuesta del método).

## 5. Observabilidad y trazabilidad - 15%

- [x] El sistema genera logs estructurados en JSON y evita registrar datos sensibles.
  - Evidencia: un JSON por etapa; solo longitudes, conteos y tiempos. Una prueba automática comprueba que no aparece la pregunta ni el texto de los documentos. Los logs también quedan en `logs_servicio.jsonl`.
- [x] Puedo seguir las etapas de una consulta con el mismo "trace_id".
  - Evidencia: en la corrida, todos los eventos comparten `trace-5a103c7e` (y `trace-eebd1830` en la demo).
- [ ] Registré el consumo de tokens según el modo de ejecución.
  - Hecho: `metricas.jsonl` guarda tokens de entrada y salida con `"simulado": false` para las corridas reales.
  - **Pendiente:** ejecutar una vez `py servicio_rag.py --simulado` para que quede también una fila con `"simulado": true`. Esa corrida usa su propio índice (`indice_gate2_simulado/`) y no toca el real.

## 6. Costo, latencia y checklist operativo - 10%

- [x] Registré la latencia y el costo por consulta.
  - Evidencia: consulta del clima: 1.868 tokens de entrada, 135 de salida, $0,0008979, generación 1,70 s. Demo: 1.972 / 165, $0,0010041, generación 1,23 s. Tabla completa en el README.
- [x] El README explica cómo instalar, indexar y ejecutar una consulta para comprobar el flujo.
  - Evidencia: `README.md` (instalación, corpus, comandos, problemas frecuentes y checklist de entrega).

## Opcionales

- [ ] Integración con un agente con memoria.
- [x] Uso de LangGraph.
  - Evidencia: punto de supervisión humana con `interrupt()` y `Command(resume=...)`: la corrida pausó, pidió aprobación ("¿Aprobar la versión v2? [s/N]") y activó la versión tras la respuesta.

---

## Antes de entregar: comandos que faltan

```
py pruebas_locales.py            # guarda resultados_pruebas_locales.json (cierra 2.1)
py servicio_rag.py               # confirma las citas (cierra 3.2); aprueba la v3 cuando lo pida
py servicio_rag.py --simulado    # deja la fila simulada en metricas.jsonl (cierra 5.3)
py verificar_criterios_gate2.py  # los 4 criterios no compensables; guarda resultados_criterios_gate2.json
py verificar_criterios_gate2.py --real
```

Si tienes el `test_gate2.py` oficial de la primera lección de la unidad, córrelo también: el verificador anterior es propio y no lo reemplaza.
