# ProyectoIA: visor climático con IA generativa

Aplicación en Python que consulta el clima de una ciudad y responde preguntas sobre clima, El Niño/La Niña y cambio climático con un modelo de Gemini. Cada respuesta **cita sus fuentes**: documentos oficiales (IPCC, OMM) y datos en vivo (Open-Meteo).

Proyecto de Julio Contreras para la Especialización en Desarrollo con IA Generativa (Accenture).

## Estado del proyecto

> **Este proyecto está en desarrollo.** El contenido de este README cambia a medida que avanza el programa.

**Lo que hay por ahora:**

- **Gate 1:** consulta del clima de una ciudad (Open-Meteo) y respuesta en lenguaje natural con Gemini; comparación de modelos con datos reales de éxito, latencia y costo; decisión de arquitectura documentada (`gemini-3.6-flash`, no definitiva; el servicio del Gate 2 usa `gemini-3.5-flash-lite`); banco de prompts y pruebas básicas.
- **Gate 2:** servicio RAG sobre un corpus de documentos (índice persistido con actualización incremental), con citación de fuentes, métricas de recuperación, costo y latencia, logs con `trace_id`, filtro de inyección de prompt, registro de versiones del prompt, supervisión humana y matriz de riesgos.

**Lo que se planea a futuro (ideas, aún no implementadas):**

- Una página web tipo Google Earth con datos del clima actual, reciente e histórico.
- Base de datos histórica de 10 años con ingesta diaria, y análisis frente a las fases de El Niño y La Niña (con el índice ONI o RONI).
- Cobertura de todo el territorio chileno como mínimo, ampliable al mundo.
- API propia, contenedor, pruebas, logs y métricas (Gate 3).
- Calidad del aire como extensión.

## Qué hace el servicio (Gate 2)

Una consulta recorre estas etapas, y cada una deja un log JSON con el mismo `trace_id`:

1. Abre el índice persistido y lo sincroniza con los documentos de `fuentes/` (solo reindexa lo nuevo o modificado).
2. Obtiene el pronóstico en vivo de Open-Meteo → fuente `[API1]`.
3. Recupera los fragmentos más relevantes del corpus → fuentes `[F1]`, `[F2]`…
4. Filtra intentos de inyección de prompt, tanto en documentos como en datos de la API.
5. Genera la respuesta con Gemini usando solo esas fuentes, y verifica que cite alguna.
6. Registra tokens, costo y latencia por etapa en `metricas.jsonl`.

Las conclusiones económicas o de impacto no las saca el asistente: eso lo hacen los especialistas. Solo describe el estado y la evolución, siempre con fuente y fecha.

## Requisitos

- Python 3.10 o superior
- Una clave de API de Gemini (se obtiene en [Google AI Studio](https://aistudio.google.com/))
- Conexión a internet

## Instalación

Los comandos son para Windows (PowerShell o CMD). En macOS o Linux usa `python3` y `source venv/bin/activate`.

1. Clona el repositorio:

   ```
   git clone https://github.com/julcontrerasolate/ProyectoIA.git
   cd ProyectoIA
   ```

2. Crea y activa el entorno virtual:

   ```
   py -m venv venv
   venv\Scripts\activate
   ```

3. Instala las dependencias:

   ```
   pip install -r requirements.txt
   ```

4. Configura tus credenciales. Copia la plantilla y completa tu clave real:

   ```
   copy .env.example .env
   ```

   Luego abre `.env` y escribe tu clave:

   ```
   GEMINI_API_KEY=tu_clave_aqui
   ```

   El archivo `.env` nunca se sube al repositorio: está excluido en `.gitignore`.

5. Prepara el corpus (ver la sección siguiente).

## Corpus

Los documentos son de terceros con derechos de autor, así que **no se suben al repositorio**: la carpeta `proyecto/fuentes/` está en `.gitignore`. Hay que descargarlos y guardarlos como `.md` en `proyecto/fuentes/`. El código busca la carpeta `fuentes/` y, si no existe, `corpus/`; con otro nombre, define `CORPUS_DIR` en `.env`.

| Archivo en `proyecto/fuentes/` | Origen |
|---|---|
| `ipcc_ar6_wg1_rrp_2021.md` | IPCC, *Cambio climático 2021: Bases físicas. Resumen para responsables de políticas* (ipcc.ch) |
| `omm_el_nino_la_nina_tema_2026-09-04.md` | OMM, página "El Niño / La Niña" (wmo.int/es/temas/el-nino-la-nina), descargada el 2026-11-28 |
| `omm_el_nino_muy_fuerte_2026-09-03.md` | OMM, noticia del 3 de septiembre de 2026 |
| `omm_intensificacion_el_nino_2026-07-31.md` | OMM, comunicado del 31 de julio de 2026 |

Cada `.md` empieza con una cabecera de metadatos que el servicio usa para citar. Cualquier documento con este formato sirve, y el contenido va en texto normal debajo:

```
---
titulo: "Título del documento"
institucion: "Organización que lo publica"
tipo: informe
fecha_publicacion: "2026-09-03"
url: "https://..."
idioma: es
---
```

Si el documento está paginado, se puede marcar cada cambio de página con `<!-- pagina 12 -->` para citar "p. 12".

## Cómo ejecutarlo

Gate 1, desde la raíz del proyecto, con el entorno virtual activado:

```
py src/prueba_gemini_clima_santiago.py
```

Gate 2, **desde dentro de `proyecto/`** (los archivos que se generan quedan ahí, junto al código):

```
cd proyecto
py verificar_entorno.py                      # 1. el entorno está listo
py pruebas_locales.py                        # 2. lógica sin red (debe dar 18/18)
py pruebas_historico.py                      # 2a. historial de 10 años (11/11)
py pruebas_api.py                            # 2b. lógica de la API (con FastAPI y httpx: 10/10)
py verificar_criterios_gate2.py              # 2c. los 4 criterios no compensables
py servicio_rag.py --solo-indexar            # 3. crea o actualiza el índice
py servicio_rag.py "¿Qué probabilidad hay de que El Niño persista hasta febrero de 2027?"
py servicio_rag.py "¿Cuánto se ha calentado la superficie del planeta según el IPCC?"
py servicio_rag.py "¿Cómo estará el clima en Santiago esta semana?" --ciudad Santiago
py servicio_rag.py                           # demo completa: consulta + supervisión humana
py evaluar_recuperacion.py                   # métricas de recuperación
```

- **Sin clave ni red:** agrega `--simulado` (embeddings, modelo y clima simulados). La salida queda marcada como simulada y **no vale como corrida real** de costo ni de métricas. Usa su propio índice (`indice_gate2_simulado/`), así que no toca el real.
- **Índice persistido:** `indice_gate2/` no se reconstruye en cada corrida. Si se agregan, cambian o borran archivos de `fuentes/`, solo se actualiza lo que cambió; el log dice `indice_creado`, `indice_actualizado` o `indice_reutilizado`. Si cambias de modelo de embeddings, se reconstruye solo.
- **Agregar un boletín nuevo de la OMM:** copia el `.md` a `fuentes/` y corre `py servicio_rag.py --solo-indexar`.
- **Cambiar la ciudad:** agrega `CIUDAD=Valparaíso` y `CODIGO_PAIS=CL` a `.env`, o usa `--ciudad`.

## Estructura del proyecto

```
ProyectoIA/
├── docs/            Diagrama de arquitectura, decisión de modelo y decisión de personalización
├── src/             Gate 1: consumo de la API, prompts y pruebas de modelos
├── tests/           Pruebas del código
├── proyecto/        Gate 2: servicio RAG
│   ├── fuentes/         Corpus en .md (no se versiona)
│   ├── servicio_rag.py  Pipeline, logs, filtro de inyección, citas, métricas y supervisión
│   ├── indexador.py     Troceo con página y metadatos; indexado incremental por hash
│   ├── clientes.py      Open-Meteo y Gemini (generación y embeddings) con reintentos
│   ├── prompts.py       Registro de versiones del prompt
│   ├── evaluar_recuperacion.py + eval/preguntas.json
│   ├── pruebas_locales.py, verificar_criterios_gate2.py, verificar_entorno.py
│   ├── api.py, api_utils.py, pruebas_api.py   API FastAPI (sirve el mapa, el clima, el historial y el asistente)
│   ├── historico.py, pruebas_historico.py     Historial de 10 años (SQLite + ERA5)
│   ├── frontend/        Mapa interactivo (index.html)
│   ├── Dockerfile       Imagen de la app (se construye con docker-compose.yml de la raíz)
│   └── riesgos.md       Matriz de riesgos y puntos de supervisión
├── docker-compose.yml  Levanta la app: docker compose up --build
├── .env.example     Plantilla de variables de entorno (sin valores reales)
├── .gitignore       Excluye .env, el entorno virtual, el corpus y el índice
└── requirements.txt
```

## API (FastAPI)

`api.py` expone el servicio por HTTP y sirve el mapa del frontend. Desde `proyecto/`: `uvicorn api:app --reload --port 8000` y abre <http://localhost:8000>. Con Docker, desde la raíz: `docker compose up --build`.

| Ruta | Qué hace |
|---|---|
| `GET /` | La página del mapa |
| `GET /healthz` | Estado del servicio y del asistente (`cargando`, `listo` o `error`) |
| `GET /api/clima?lat=..&lon=..` | Clima de uno o varios puntos (hasta 40), con caché de 10 minutos |
| `POST /api/preguntar` | Pregunta al asistente RAG; responde con el texto, las fuentes y las citas |
| `GET /api/historico?lat=..&lon=..` | Comparación del lugar con los últimos 10 años (hoy vs el mismo día de años anteriores, últimos 30 días, serie anual y tendencia) |
| `GET /api/historico/dia?lat=..&lon=..&fecha=AAAA-MM-DD` | Un día cualquiera de esos 10 años, comparado con esa fecha en los demás años |

El asistente tiene un tope de 10 preguntas por minuto por cliente (`PREGUNTAS_POR_MINUTO` en `.env`) para proteger la cuota de Gemini. Las pruebas están en `pruebas_api.py`.

## Historial climático (últimos 10 años)

Al elegir un lugar, el panel muestra solo, sin preguntar nada, cómo está el clima frente a años anteriores ("hoy +3,5 °C más cálido que el mismo día de 2025"), un gráfico de la máxima en esa fecha en los últimos 10 años y, en "Ver historial completo", un selector de fecha y la serie año por año con su tendencia.

- **Fuente:** reanálisis ERA5 de la [API histórica de Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api), con celdas de unos 25 km. **No es una estación meteorológica.** Comunas vecinas comparten celda, y las que cruzan el límite entre celdas pueden mostrar valores distintos.
- **Base de datos:** SQLite (`historico.sqlite3`, o `HISTORICO_DB` en `.env`). La primera vez que se elige una zona se descargan 10 años (tarda unos segundos); después solo se actualiza una vez al día, volviendo a pedir la última semana para corregir valores provisionales. Es idempotente: no duplica filas. En Docker vive en el volumen `datos`.
- **Retraso:** ERA5 publica con unos 5 días de retraso, así que el historial llega hasta hace unos 6 días.
- **Ojo con lo que se compara:** el valor de "hoy" es **pronóstico** y el historial es **reanálisis**. Pueden diferir por el método, no solo por el clima. Una diferencia de un día es ruido; por eso también se compara contra el promedio de ±3 días de cada año y contra los últimos 30 días. Con 10 años, la tendencia indica una dirección pero no es concluyente.
- **El asistente:** si la pregunta menciona una fecha ("el 6 de noviembre de 2016", "hace 10 años", "el año pasado", "noviembre de 2020"), recibe además los datos históricos del lugar como fuente `[DB1]` y los cita.

## Qué se registra

- **Logs JSON** con un `trace_id` por consulta y una línea por etapa. Solo longitudes, conteos y tiempos: nunca la pregunta, el texto de los documentos, coordenadas ni claves.
- **`logs_servicio.jsonl`**: los mismos logs JSON, guardados en un archivo.
- **`metricas.jsonl`**: tokens de entrada y salida, costo en USD, latencia por etapa (`api`, `recuperacion`, `generacion`, `total`) y la marca `simulado`.

## Seguridad: evidencia del filtro de inyección

`py pruebas_locales.py` guarda su resultado en `resultados_pruebas_locales.json`. Incluye 13 casos concretos (8 ataques en español e inglés que deben detectarse y 5 textos normales que deben pasar), la revisión de los 171 fragmentos del corpus sin falsos positivos y una prueba de punta a punta: un documento envenenado se descarta y su texto no llega al modelo.

## Supervisión humana

Una versión nueva del prompt no se activa sola. El grafo se pausa con `interrupt()` y solo `Command(resume=True)` la activa. `py servicio_rag.py` pregunta en la terminal; sin terminal interactiva, rechaza. `--auto-aprobar` existe solo para pruebas. El estado queda en `prompts/registro.json`.

## Métricas de recuperación

`evaluar_recuperacion.py` usa 12 preguntas con fuente y palabras clave esperadas. Un fragmento es relevante si viene de una fuente esperada y contiene una palabra clave. Reporta tres métricas y guarda el detalle en `eval/resultados.json`:

- **Precisión@k:** fragmentos relevantes entre los k recuperados.
- **Exhaustividad de fuentes:** fuentes esperadas que aparecen entre los fragmentos relevantes.
- **Acierto@k:** 1 si al menos un fragmento recuperado es relevante.

| Métrica (k = 4, 12 preguntas) | Resultado |
|---|---|
| Precisión@4 media | 0,35 |
| Exhaustividad de fuentes media | 1,00 |
| Acierto@4 medio | 1,00 |
| Acierto@1 medio y MRR medio | _vuelve a correr `py evaluar_recuperacion.py` (métricas agregadas después)_ |

**Cómo leerlas.** En las 12 preguntas, el sistema recuperó al menos un fragmento relevante (acierto 1,00) y siempre encontró cada fuente esperada (exhaustividad 1,00). La precisión de 0,35 parece baja, pero tiene un techo bajo: cada pregunta tiene normalmente un solo fragmento con la respuesta, y con k = 4 la precisión máxima posible en ese caso es 0,25. Por eso se lee junto con el acierto y el MRR (posición del primer fragmento correcto).

## Costo y latencia

Corridas reales del 2026-11-30 con `gemini-3.5-flash-lite` (datos de `metricas.jsonl` y de los logs):

| Consulta | Tokens entrada / salida | Costo (USD) | API clima | Recuperación | Generación |
|---|---|---|---|---|---|
| "¿Cómo estará el clima en Santiago esta semana?" | 1.868 / 135 | 0,0008979 | 1,53 s | 1,00 s | 1,70 s |
| Demo: estado actual de El Niño | 1.972 / 165 | 0,0010041 | 1,75 s | 0,99 s | 1,23 s |

Una consulta cuesta del orden de una milésima de dólar. Los precios están en `proyecto/clientes.py` (o en `.env`) y hay que verificarlos en la documentación de Google. Las corridas con `--simulado` también se registran en `metricas.jsonl`, con `"simulado": true`, y no cuentan como medición real.

## Documentación

- [Decisión de arquitectura](docs/decision-arquitectura.md): modelo elegido (`gemini-3.6-flash`), tabla comparativa con datos reales, justificación y alternativa descartada.
- [Decisión de personalización](docs/decision_personalizacion.md): RAG 5 puntos, PEFT 1, fine-tuning completo 0.
- [Matriz de riesgos](proyecto/riesgos.md): riesgos con nivel, control y punto de supervisión.
- Diagrama de arquitectura: [docs/diagrama.drawio.png](docs/diagrama.drawio.png)

## Seguridad

- Ninguna clave va escrita en el código ni en archivos versionados.
- `.env` está en `.gitignore`; solo se sube `.env.example`, sin valores reales.
- La clave se envía en el header `x-goog-api-key`, no en la URL, para que no quede en logs ni mensajes de error.
- Los documentos y los datos de las APIs se tratan como datos, no como instrucciones, y pasan por un filtro de inyección de prompt.

## Checklist antes de entregar

- [ ] `py verificar_entorno.py` termina con "Entorno listo".
- [ ] `py pruebas_locales.py` pasa todo y `py verificar_criterios_gate2.py` confirma los 4 criterios no compensables (si tienes el `test_gate2.py` oficial del curso, corre ese también).
- [ ] Corrida real sin `--simulado`: sin `Traceback`, respuesta con cita, logs sin contenido crudo.
- [ ] Evaluación corrida sin `--simulado` y resultados pegados arriba.
- [ ] Al menos una línea real en `metricas.jsonl` con `"simulado": false`.
- [ ] Supervisión corrida: pausa y reanuda con `Command`.
- [ ] `git status` no muestra `.env`, `proyecto/fuentes/`, `indice_gate2/` ni `indice_gate2_simulado/`.

## Limitaciones conocidas

- Los nombres de modelos y los precios salen de las pruebas del Gate 1: verifícalos en la [documentación de Google](https://ai.google.dev/gemini-api/docs/models).
- Las proyecciones del IPCC son globales; para Chile el corpus aún no incluye un documento regional (por ejemplo, del CR2).
- Las preguntas en otro idioma pueden recuperar peor.
- El historial cubre 10 años y se descarga por celda de ~25 km; aún no incluye el índice de El Niño/La Niña por mes ni la calidad del aire.

## Problemas frecuentes

- **"No se encontró la clave API":** revisa que exista el archivo `.env` en la raíz y que tenga `GEMINI_API_KEY=...`. Para probar sin clave, usa `--simulado`.
- **"No existe la carpeta del corpus" o "No hay documentos .md":** ejecuta desde dentro de `proyecto/` y revisa que `fuentes/` tenga los `.md`.
- **Error HTTP 429 (límite de uso) al indexar:** el plan gratuito limita las peticiones y los tokens por minuto de la API de embeddings, y indexar el corpus completo toma unos 3 a 4 minutos. El servicio espera lo que indica la API y reintenta; si se agotan los reintentos, **vuelve a ejecutar el mismo comando**: el indexado continúa donde quedó, sin repetir lo ya indexado. Si persiste, baja `EMBEDDING_CHUNKS_POR_MIN` en `.env` (por ejemplo a 30) o revisa los límites de tu proyecto en Google AI Studio.
- **Timeout o error HTTP 5xx:** la API puede estar saturada. El servicio reintenta solo; si persiste, vuelve a ejecutar más tarde.
- **Error HTTP 404 o 400:** verifica que el nombre del modelo (`GEMINI_MODEL`) y el de embeddings (`EMBEDDING_MODEL`) existan en la documentación de Google.
- **Error de dimensión de embeddings:** cambiaste de modelo con un índice ya creado. El servicio lo detecta y reconstruye; si no, borra `proyecto/indice_gate2/` y vuelve a indexar.
- **Falla `chromadb` al importar:** puede ser incompatibilidad con tu versión de Python. Copia el mensaje completo para revisarlo.
