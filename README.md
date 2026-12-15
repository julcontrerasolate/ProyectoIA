# ProyectoIA: Visor climático con IA generativa

Aplicación web y servicio RAG en Python (**FastAPI + LangGraph + ChromaDB + SQLite**) con mapa interactivo (**Leaflet + TopoJSON**). Permite explorar el clima actual y a 7 días, comparar cualquier punto del mundo con los últimos 10 años de reanálisis histórico (ERA5), ver un resumen en lenguaje simple generado con Gemini y consultar a un asistente que **cita siempre sus fuentes** (`[API1]`, `[DB1]`, `[F1]`…).

Proyecto de Julio Contreras para la Especialización en Desarrollo con IA Generativa (Accenture).

---

## Qué incluye el repositorio

- **Gate 1 (`src/`, `docs/`, `tests/`):** consumo de APIs externas (Open-Meteo y Gemini), comparación de modelos, banco de prompts y decisión de arquitectura/personalización.
- **Gate 2 y Visor web (`proyecto/`):**
  - **Mapa interactivo y API (`api.py`, `frontend/`):** 16 ciudades de Chile, 34 comunas de Santiago y selección libre de cualquier punto del mapa.
  - **Historial de 10 años (`historico.py`):** base SQLite con datos diarios ERA5, comparación interanual y análisis de tendencia estadísticamente clara o no concluyente.
  - **Resumen automático (`resumen_ia.py`):** explicación breve en lenguaje simple con caché de 6 horas.
  - **Asistente RAG (`servicio_rag.py`, `indexador.py`):** índice ChromaDB incremental por hash sobre documentos oficiales (IPCC y OMM), citas verificadas, logs estructurados con `trace_id`, métricas en `metricas.jsonl`, supervisión humana de prompts en LangGraph (`interrupt()` / `Command`) y protección multicapa contra _prompt injection_.
  - **Contenedor:** `proyecto/Dockerfile` y `proyecto/docker-compose.yml`.

---

## Puesta en marcha rápida

> **Nota sobre archivos privados:** El archivo `.env` original con tus credenciales y los documentos del corpus (`proyecto/fuentes/`) **no se suben a GitHub** (están excluidos en `.gitignore`).

1. **Clonar y configurar variables de entorno** en la raíz `ProyectoIA/`:

   ```powershell
   git clone https://github.com/julcontrerasolate/ProyectoIA.git
   cd ProyectoIA
   copy .env.example .env
   ```

   Edita `.env` y agrega tu clave `GEMINI_API_KEY` ([Google AI Studio](https://aistudio.google.com/)).

2. **Preparar el corpus:** coloca los documentos `.md` (IPCC y OMM) en `proyecto/fuentes/`.

3. **Ejecutar con Docker (recomendado):**

   ```powershell
   cd proyecto
   docker compose up --build
   ```

   Abre <http://localhost:8000> (API docs en `/docs`, estado y modelos activos en `/salud`).
   Para probar sin gastar cuota de API: `MODO_SIMULADO=1 docker compose up --build`.

4. **O ejecutar en local sin Docker:**

   ```powershell
   py -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   cd proyecto
   uvicorn api:app --reload --port 8000
   ```

---

## Estructura general

```text
ProyectoIA/
├── docs/              Diagramas y decisiones de arquitectura y personalización
├── src/               Scripts y experimentos del Gate 1
├── tests/             Pruebas del Gate 1
├── proyecto/          Servicio RAG, API FastAPI, historial SQLite, frontend y Docker
├── .env.example       Plantilla de variables de entorno (sin credenciales)
├── .gitignore         Excluye .env, entornos virtuales, corpus, índices y bases locales
└── requirements.txt   Dependencias del proyecto
```

---

## Documentación y pruebas

- Guía completa de endpoints, métricas, evaluación, pruebas (`pruebas_locales.py`, `pruebas_historico.py`, `pruebas_api.py`, `pruebas_frontend.js`, `verificar_criterios_gate2.py`) y supervisión humana: **[proyecto/README.md](proyecto/README.md)**
- Matriz de riesgos y puntos de supervisión: **[proyecto/riesgos.md](proyecto/riesgos.md)**
- Interfaz web: **[proyecto/frontend/README.md](proyecto/frontend/README.md)**
- Decisiones de diseño: **[docs/decision-arquitectura.md](docs/decision-arquitectura.md)** · **[docs/decision_personalizacion.md](docs/decision_personalizacion.md)**
