# Visor climático con IA generativa (`proyecto/`)

Aplicación web y servicio RAG en Python (**FastAPI + LangGraph + ChromaDB + SQLite**) con mapa interactivo en JavaScript (**Leaflet + TopoJSON**). Consulta el pronóstico del clima, compara cualquier punto con los últimos 10 años de reanálisis ERA5, genera un resumen automático en lenguaje simple y responde preguntas sobre clima, El Niño/La Niña y cambio climático **citando siempre sus fuentes** (`[API1]`, `[DB1]`, `[F1]`…).

Proyecto de Julio Contreras para la Especialización en Desarrollo con IA Generativa (Accenture).

---

## Qué incluye esta carpeta

- **API web y frontend ([api.py](api.py), [frontend/](frontend/README.md)):**
  - Mapamundi interactivo con 16 ciudades de Chile, 34 comunas de Santiago y selección libre de cualquier punto del planeta.
  - Pronóstico actual y a 7 días vía Open-Meteo (`/api/clima`, caché de 10 minutos, hasta 40 puntos).
  - Historial climático de 10 años en SQLite ([historico.py](historico.py)) con regresión lineal para identificar si una tendencia es estadísticamente clara o no concluyente (`/api/historico` y `/api/historico/dia`).
  - Resumen automático en palabras simples generado con Gemini (`/api/resumen`, caché de 6 horas por lugar/día y límite de tasa).
- **Servicio RAG y gobernanza ([servicio_rag.py](servicio_rag.py), [indexador.py](indexador.py), [prompts.py](prompts.py)):**
  - Índice ChromaDB persistido e incremental por hash SHA-256 (`indice_gate2/`), reanudable por lotes ante límites `429`.
  - Combinación de fuentes en vivo (`[API1]`), historial ERA5 (`[DB1]`) y documentos oficiales (`[F1]`…).
  - Verificación y limpieza de citas (`asegurar_citas`, `limpiar_citas`).
  - Protección en profundidad contra *prompt injection* (bloqueo temprano en la pregunta, filtro normalizado contra evasiones en documentos/metadatos/API/parámetro `lugar`, delimitadores `<fuentes>` / `<pregunta_usuario>` y sanitización XSS en el frontend).
  - Logs JSON estructurados con `trace_id` (sin texto crudo de preguntas, documentos ni coordenadas) en `logs_servicio.jsonl` y métricas de tokens, costo y latencia en `metricas.jsonl`.
  - Versionado de prompts (`prompts/registro.json`) con punto de supervisión humana en LangGraph (`interrupt()` / `Command`).
- **Despliegue en contenedor:** [Dockerfile](Dockerfile) y [docker-compose.yml](docker-compose.yml).

---

## Requisitos

- **Con Docker:** Docker Desktop y archivo `.env` en la carpeta raíz padre (`../.env`) con `GEMINI_API_KEY`.
- **Ejecución local sin Docker:** Python 3.10 o superior, Node.js (para `pruebas_frontend.js`), una clave de Gemini ([Google AI Studio](https://aistudio.google.com/)) y conexión a internet.

---

## Cómo ejecutarlo

### Opción 1: Con Docker (recomendado)

Desde `proyecto/` (con `../.env` configurado):

```powershell
docker compose up --build
```

Abre <http://localhost:8000> (documentación OpenAPI en <http://localhost:8000/docs> y estado en <http://localhost:8000/salud>).

> [!NOTE]
> El primer arranque con el volumen `datos` vacío indexa el corpus desde cero en segundo plano (tarda ~3 minutos por el ritmo de la API gratuita de embeddings). Durante ese tiempo el mapa y el historial funcionan de inmediato, y el asistente aparece cuando `/salud` pasa a `"rag": "listo"`.
> Para probar sin gastar cuota de API: `MODO_SIMULADO=1 docker compose up --build`.

### Opción 2: Local (sin Docker)

Desde `proyecto/`, con el entorno virtual activo:

```powershell
pip install -r requirements.txt
uvicorn api:app --reload --port 8000
```

O por línea de comandos (CLI del RAG):

```powershell
py verificar_entorno.py                      # verifica dependencias, .env, corpus e índice
py servicio_rag.py --solo-indexar            # crea o actualiza el índice
py servicio_rag.py "¿Cómo estará el clima en Santiago esta semana?" --ciudad Santiago
py servicio_rag.py                           # demo completa: consulta + supervisión humana
py evaluar_recuperacion.py                   # métricas de recuperación sobre eval/preguntas.json
```

Agrega `--simulado` para correr sin clave ni red (usa `indice_gate2_simulado/`, sin pisar `indice_gate2/`).

---

## Corpus

Los documentos se leen desde `fuentes/` (o `corpus/`, o `CORPUS_DIR` en `.env`) y están excluidos de Git por derechos de autor:

| Archivo en `fuentes/` | Origen |
|---|---|
| `ipcc_ar6_wg1_rrp_2021.md` | IPCC, *Cambio climático 2021: Bases físicas. Resumen para responsables de políticas* (ipcc.ch) |
| `omm_el_nino_la_nina_tema_2026-09-04.md` | OMM, página "El Niño / La Niña" (wmo.int/es/temas/el-nino-la-nina) |
| `omm_el_nino_muy_fuerte_2026-09-03.md` | OMM, noticia del 3 de septiembre de 2026 |
| `omm_intensificacion_el_nino_2026-07-31.md` | OMM, comunicado del 31 de julio de 2026 |

Cada `.md` inicia con cabecera YAML simple (`titulo`, `institucion`, `tipo`, `fecha_publicacion`, `url`, `idioma`) y opcionalmente marcadores `<!-- pagina N -->` para conservar el número de página en las citas.

---

## Endpoints de la API (`api.py`)

| Ruta | Qué hace |
|---|---|
| `GET /` | Página del visor climático (`frontend/`) |
| `GET /salud` | Estado del servicio y del RAG (`cargando`, `listo` o `error`), disponibilidad de `resumen_ia`, `modelo_chat`, `modelo_embedding` y versión/huella del prompt activo |
| `GET /api/clima?lat=..&lon=..` | Clima actual y pronóstico de 7 días para uno o varios puntos (máx. 40, caché de 10 min) |
| `GET /api/historico?lat=..&lon=..` | Comparación con los últimos 10 años (mismo día, ventana de 30 días, serie anual y tendencia) |
| `GET /api/historico/dia?lat=..&lon=..&fecha=AAAA-MM-DD` | Detalle histórico de un día puntual comparado contra esa fecha en el resto de los años |
| `GET /api/resumen?lat=..&lon=..&lugar=..` | Resumen en palabras simples escrito por Gemini (caché de 6 h; límite por defecto: 30/min por cliente) |
| `POST /api/preguntar` | Pregunta al asistente RAG (`{"pregunta": "...", "ciudad": "..."}`); límite por defecto: 10/min por cliente |

---

## Supervisión humana de prompts

Las versiones candidatas del prompt del chat no se activan automáticamente: el grafo de LangGraph (`proponer_y_supervisar` en [servicio_rag.py](servicio_rag.py)) se pausa con `interrupt()` y solo activa la versión con `Command(resume=True)` tras confirmación interactiva (sin terminal interactiva, rechaza).

```powershell
# En local (desde proyecto/)
py servicio_rag.py --solo-supervision

# Dentro del contenedor Docker (desde proyecto/)
docker compose exec app python servicio_rag.py --solo-supervision
```

El estado queda registrado en `prompts/registro.json` y se refleja de inmediato en `GET /salud`. El prompt de `/api/resumen` (`PROMPT_RESUMEN`) está versionado directamente en [prompts.py](prompts.py).

---

## Pruebas y verificación

Desde `proyecto/`:

```powershell
py pruebas_locales.py             # 19 pruebas: troceo, indexado incremental/reanudable, 429, inyección, citas, historial, costos
py pruebas_historico.py           # 13 pruebas: celdas ERA5, descarga incremental, regresión, fechas en español, SQLi
py pruebas_api.py                 # 14 pruebas (8 base + 6 HTTP si FastAPI/httpx están instalados)
node pruebas_frontend.js          # 37 pruebas del frontend con DOM/fetch simulado
py verificar_criterios_gate2.py   # valida los 4 criterios no compensables del Gate 2 (agrega --real para probar con Gemini real)
```

---

## Seguridad contra *prompt injection*

La protección opera en varias capas ([clientes.py](clientes.py), [servicio_rag.py](servicio_rag.py), [resumen_ia.py](resumen_ia.py), [frontend/js/app.js](frontend/js/app.js)):

1. **Bloqueo temprano en la pregunta:** `responder()` valida `detectar_inyeccion(pregunta)` antes de consultar Chroma, Open-Meteo o Gemini, registrando `pregunta_bloqueada_por_inyeccion` sin gastar cuota.
2. **Normalización anti-evasión:** `normalizar_texto()` elimina tildes (`NFD`), caracteres invisibles (`Cf`) y marcas Markdown (`*`, `_`, `` ` ``) antes de evaluar `PATRONES_SOSPECHOSOS` (cubre sobrescritura de reglas, cambios de rol, extracción de prompt y delimitadores falsos).
3. **Filtro en documentos, metadatos y API:** se descartan chunks sospechosos (revisando contenido y metadatos `titulo`, `institucion`, `seccion`, `fecha`, `url`) y respuestas de Open-Meteo antes de llegar al modelo.
4. **Delimitadores y separación de instrucciones:** las reglas van en `system_instruction`, el contexto en `<fuentes>...</fuentes>`, la consulta en `<pregunta_usuario>...</pregunta_usuario>`, y `lugar` en `/api/resumen` pasa por `limpiar_lugar()` + `detectar_inyeccion()`.
5. **Salida y navegador:** `limpiar_citas()` elimina citas inventadas o `[Regla N]`; en el navegador, las respuestas se insertan con `.textContent` y solo se habilitan enlaces `http(s)`.
6. **Manejo seguro de credenciales:** `.env` fuera de Git y de la imagen Docker; la clave solo viaja en el header `x-goog-api-key`.

---

## Métricas de recuperación, costo y latencia

### Recuperación ([eval/preguntas.json](eval/preguntas.json) → [eval/resultados.json](eval/resultados.json))

Con `k = 4` y embeddings reales (`simulado: false`) sobre 12 preguntas:

| Métrica | Resultado |
|---|---|
| Precisión@4 media | `0,35` |
| Exhaustividad de fuentes media | `1,00` |
| Acierto@4 medio | `1,00` |
| Acierto@1 medio | `0,92` |
| MRR medio | `0,94` |

### Costo y latencia (`metricas.jsonl`, `gemini-3.5-flash-lite`)

| Fecha | Tokens entrada / salida | Costo (USD) | API clima | Recuperación | Generación | Total |
|---|---|---|---|---|---|---|
| 2026-11-30 | 1.868 / 135 | 0,000898 | 1,53 s | 1,00 s | 1,70 s | 4,25 s |
| 2026-11-30 | 1.972 / 165 | 0,001004 | 1,75 s | 0,99 s | 1,23 s | 3,97 s |
| 2026-12-14 | 2.520 / 125 | 0,001069 | 1,68 s | 0,54 s | 3,48 s | 5,71 s |
| 2026-12-14 | 2.624 / 177 | 0,001230 | 1,71 s | 1,11 s | 1,74 s | 4,58 s |

---

## Estructura de `proyecto/`

```text
proyecto/
├── api.py                        # API FastAPI y servidor del frontend
├── api_utils.py                  # Validación de coordenadas, caché y límite de tasa
├── servicio_rag.py               # Pipeline RAG, logs JSONL, métricas y grafo LangGraph
├── indexador.py                  # Troceo con páginas/metadatos e indexado incremental
├── clientes.py                   # Open-Meteo, Gemini REST y filtro anti-inyección
├── prompts.py                    # Prompts del sistema y registro de versiones
├── historico.py                  # Descarga ERA5, SQLite y cálculo de tendencias
├── resumen_ia.py                 # Resumen diario en lenguaje simple con caché
├── evaluar_recuperacion.py       # Evaluación de recuperación (Precisión@k, Acierto, MRR)
├── verificar_entorno.py          # Comprobación previa de dependencias, clave y corpus
├── verificar_criterios_gate2.py  # Verificador de los 4 criterios no compensables
├── pruebas_locales.py            # 19 pruebas unitarias e integración sin red
├── pruebas_historico.py          # 13 pruebas de historial y regresión
├── pruebas_api.py                # 14 pruebas de utilidades y rutas HTTP
├── pruebas_frontend.js           # 37 pruebas del visor web (Node.js)
├── frontend/                     # Mapa Leaflet, estilos, datos de Chile y textos
├── eval/                         # Preguntas y resultados de evaluación
├── fuentes/                      # Corpus en .md (no versionado)
├── prompts/                      # Registro local de versiones de prompt (no versionado)
├── Dockerfile                    # Imagen de producción
├── docker-compose.yml            # Orquestación local del contenedor
├── requirements.txt              # Dependencias completas (local + evaluación)
├── requirements-api.txt          # Dependencias mínimas del contenedor API
└── riesgos.md                    # Matriz de riesgos y puntos de supervisión
```

---

## Documentación adicional y limitaciones

- Matriz de riesgos y puntos de supervisión: [riesgos.md](riesgos.md).
- Detalles de la interfaz web: [frontend/README.md](frontend/README.md).
- **Limitaciones:** el reanálisis ERA5 tiene ~5 días de retraso y resolución de ~25 km (no reemplaza una estación meteorológica); el corpus IPCC es global (sin informe regional específico para Chile); las coordenadas de ciudades/comunas en [frontend/js/datos.js](frontend/js/datos.js) son aproximadas.

## Checklist pre-entrega

- [ ] `py verificar_entorno.py` termina con *"Entorno listo"*.
- [ ] `py pruebas_locales.py` (19/19), `py pruebas_historico.py` (13/13), `py pruebas_api.py` (14/14), `node pruebas_frontend.js` (37/37) y `py verificar_criterios_gate2.py` pasan sin errores.
- [ ] Corrida real sin `--simulado`: sin `Traceback`, respuesta con cita y logs sin contenido crudo.
- [ ] Evaluación corrida sin `--simulado` (`eval/resultados.json`).
- [ ] Al menos una línea real en `metricas.jsonl` con `"simulado": false`.
- [ ] Supervisión probada (`--solo-supervision` o `--supervision`): pausa y reanuda con `Command`.
- [ ] `git status` no expone `.env`, `fuentes/`, `indice_gate2/` ni `indice_gate2_simulado/`.
