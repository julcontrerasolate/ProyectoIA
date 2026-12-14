# Visor climático: API FastAPI + frontend + asistente RAG en un solo contenedor.
# El contexto de construcción es la carpeta proyecto/ (ver docker-compose.yml en la raíz).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencias primero: así Docker reutiliza esta capa si solo cambia el código
COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# Código de la API y del RAG, y la página del mapa.
# NO se copian los documentos (fuentes/), el índice ni los logs: se montan al ejecutar.
# El .env tampoco entra: vive en la raíz del proyecto, fuera de este contexto.
COPY *.py ./
COPY frontend ./frontend

# Usuario sin privilegios y carpeta de datos (índice, logs, métricas y versiones del prompt)
RUN useradd --create-home app && mkdir -p /data && chown app:app /data
USER app

ENV INDICE_DIR=/data/indice_gate2 \
    PROMPT_REGISTRO=/data/prompts/registro.json \
    METRICAS_PATH=/data/metricas.jsonl \
    LOG_PATH=/data/logs_servicio.jsonl \
    HISTORICO_DB=/data/historico.sqlite3

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)" || exit 1

CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
