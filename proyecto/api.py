"""API del visor climatico (FastAPI).

  GET  /                 -> la pagina del mapa (frontend/: index.html, estilos.css y js/)
  GET  /salud            -> estado del servicio y del asistente RAG
  GET  /api/clima        -> clima de uno o varios puntos (con cache)
  GET  /api/historico    -> comparacion con los ultimos 10 anos (base SQLite que se llena sola)
  GET  /api/historico/dia-> un dia cualquiera de ese historial
  GET  /api/resumen      -> resumen en palabras simples escrito por Gemini (con cache diaria)
  POST /api/preguntar    -> pregunta al asistente RAG; responde con fuentes citadas

Local (desde proyecto/):   uvicorn api:app --reload --port 8000     ->  http://localhost:8000
Documentacion automatica:  http://localhost:8000/docs

El indice del RAG se carga en segundo plano al arrancar: el clima funciona de inmediato y
el asistente se activa cuando el indice esta listo (la primera vez puede tardar unos minutos).
"""
import json
import logging
import os
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Query, Request  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import api_utils as au  # noqa: E402
import clientes  # noqa: E402
import historico as hist  # noqa: E402
import resumen_ia as ria  # noqa: E402
import servicio_rag as rag  # noqa: E402

SIMULADO = os.getenv("MODO_SIMULADO") == "1"
LIMITE = au.LimiteTasa(maximo=int(os.getenv("PREGUNTAS_POR_MINUTO", "10")), ventana=60)
LIMITE_RESUMEN = au.LimiteTasa(maximo=int(os.getenv("RESUMENES_POR_MINUTO", "30")), ventana=60)
ESTADO = {"rag": "cargando", "vs": None, "estado_indice": None}

log = logging.getLogger("api")
log.setLevel(logging.INFO)
_h = logging.StreamHandler(sys.stdout)
_h.setFormatter(logging.Formatter("%(message)s"))
log.handlers, log.propagate = [_h], False


def _cargar_rag():
    try:
        vs, estado, _ = rag.cargar_indice(SIMULADO)
        ESTADO.update(vs=vs, estado_indice=estado, rag="listo")
        log.info(json.dumps({"evento": "rag_listo", "indice": estado, "simulado": SIMULADO}))
    except Exception as e:  # noqa: BLE001  el clima sigue funcionando aunque el RAG no cargue
        ESTADO["rag"] = "error"
        log.info(json.dumps({"evento": "rag_error", "tipo": type(e).__name__}))


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_cargar_rag, daemon=True).start()
    yield


app = FastAPI(title="Visor climatico", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def registrar_peticion(request: Request, call_next):
    """Un log JSON por peticion. Solo ruta, estado y tiempo: nunca la URL con coordenadas."""
    t0 = time.perf_counter()
    respuesta = await call_next(request)
    log.info(json.dumps({"evento": "http", "metodo": request.method, "ruta": request.url.path,
                         "estado": respuesta.status_code,
                         "ms": round((time.perf_counter() - t0) * 1000, 1)}))
    return respuesta


def carpeta_frontend():
    for c in (os.getenv("FRONTEND_DIR"), "frontend", "../frontend"):
        if c and (Path(c) / "index.html").is_file():
            return Path(c)
    return None


def _ia_disponible():
    return SIMULADO or bool(os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"))


@app.get("/salud")
def salud():
    version, _, huella = rag.prompts.prompt_activo()      # que version del prompt del asistente esta activa
    return {"estado": "ok", "rag": ESTADO["rag"], "simulado": SIMULADO, "resumen_ia": _ia_disponible(),
            "modelo_chat": "simulado" if SIMULADO else rag.MODELO,
            "modelo_embedding": "simulado:fake-768" if SIMULADO else clientes.modelo_embedding(),
            "prompt": {"version": version, "huella": huella}}


@app.get("/api/clima")
def clima(lat: str = Query(..., description="latitudes separadas por coma"),
          lon: str = Query(..., description="longitudes separadas por coma")):
    try:
        puntos = au.parsear_puntos(lat, lon)
    except ValueError as e:
        raise HTTPException(422, str(e))
    try:
        return au.pedir_clima(puntos)
    except RuntimeError:
        raise HTTPException(502, "No se pudo consultar el servicio de clima.")


def _historial_del_punto(punto):
    """Historial del lugar comparado con el pronostico de hoy (si el pronostico falla, solo el historial)."""
    hoy, tmax, tmin = date.today(), None, None
    try:
        d = au.pedir_clima([punto])[0]["daily"]
        hoy, tmax, tmin = date.fromisoformat(d["time"][0]), d["temperature_2m_max"][0], d["temperature_2m_min"][0]
    except (RuntimeError, KeyError, IndexError, ValueError, TypeError):
        pass
    return hist.resumen_para_punto(punto[0], punto[1], hoy, tmax, tmin)


@app.get("/api/historico")
def historico_resumen(lat: str = Query(..., description="latitud"), lon: str = Query(..., description="longitud")):
    """Comparacion del lugar con los ultimos 10 anos. La primera vez descarga y guarda el historial."""
    try:
        (punto,) = au.parsear_puntos(lat, lon, maximo=1)
    except ValueError as e:
        raise HTTPException(422, str(e))
    try:
        return _historial_del_punto(punto)
    except RuntimeError:
        raise HTTPException(502, "No se pudo obtener el historial climatico.")


def _generar_simulado(modelo, instrucciones, prompt):
    texto = "(Resumen simulado) Hoy esta mas calido que el promedio de esta fecha. No hay tendencia clara en 10 anos."
    return texto, {"input_tokens": len(prompt) // 4, "output_tokens": len(texto) // 4}


@app.get("/api/resumen")
def resumen_con_ia(request: Request, lat: str = Query(...), lon: str = Query(...),
                   lugar: str = Query("este lugar", max_length=60)):
    """Resumen en palabras simples, escrito por Gemini a partir del historial y el pronostico del lugar."""
    try:
        (punto,) = au.parsear_puntos(lat, lon, maximo=1)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not _ia_disponible():
        raise HTTPException(503, "El resumen con IA no esta disponible (falta la clave de Gemini).")
    cliente = request.client.host if request.client else "desconocido"
    if not LIMITE_RESUMEN.permitir(cliente):
        raise HTTPException(429, "Demasiadas solicitudes seguidas. Espera un minuto.")
    t0 = time.perf_counter()
    try:
        res = _historial_del_punto(punto)
        r = ria.generar_resumen(res, lugar, hist.clave(*punto), _generar_simulado if SIMULADO else clientes.generar,
                                rag.MODELO)
    except RuntimeError:
        raise HTTPException(502, "No se pudo generar el resumen ahora.")
    if not r["cache"]:   # solo las llamadas reales a Gemini cuentan en las metricas de costo
        rag.registrar_metricas("resumen-" + uuid.uuid4().hex[:8], rag.MODELO, SIMULADO, r["uso"],
                               None if SIMULADO else r["costo"],
                               {"generacion": round((time.perf_counter() - t0) * 1000, 1)})
    return {"texto": r["texto"], "generado_con_ia": True, "simulado": SIMULADO, "modelo": rag.MODELO, "cache": r["cache"]}


@app.get("/api/historico/dia")
def historico_dia(lat: str = Query(...), lon: str = Query(...), fecha: str = Query(..., description="AAAA-MM-DD")):
    try:
        (punto,) = au.parsear_puntos(lat, lon, maximo=1)
    except ValueError as e:
        raise HTTPException(422, str(e))
    try:
        f = date.fromisoformat(fecha)
    except ValueError:
        raise HTTPException(422, "Fecha invalida (usa AAAA-MM-DD).")
    try:
        r = hist.dia_para_punto(punto[0], punto[1], f, date.today())
    except RuntimeError:
        raise HTTPException(502, "No se pudo obtener el historial climatico.")
    if r is None:
        raise HTTPException(404, "No hay datos para esa fecha.")
    return r


class Consulta(BaseModel):
    pregunta: str = Field(min_length=3, max_length=500)
    ciudad: str | None = Field(default=None, max_length=60)


@app.post("/api/preguntar")
def preguntar(consulta: Consulta, request: Request):
    if ESTADO["rag"] != "listo":
        raise HTTPException(503, "El asistente aun no esta disponible (el indice se esta cargando o fallo).")
    cliente = request.client.host if request.client else "desconocido"
    if not LIMITE.permitir(cliente):
        raise HTTPException(429, "Demasiadas preguntas seguidas. Espera un minuto.")
    r = rag.responder(consulta.pregunta.strip(), ESTADO["vs"], ESTADO["estado_indice"],
                      ciudad=consulta.ciudad, simulado=SIMULADO)
    return {"respuesta": r["respuesta"], "fuentes": r["fuentes"], "citas": r["citas"],
            "trace_id": r["trace_id"]}


# El frontend (index.html, estilos.css y js/) se sirve desde la raiz. Va al final: las rutas de la API tienen prioridad.
_carpeta = carpeta_frontend()
if _carpeta is not None:
    app.mount("/", StaticFiles(directory=str(_carpeta), html=True), name="frontend")
else:
    @app.get("/", include_in_schema=False)
    def sin_frontend():
        raise HTTPException(404, "No se encontro la carpeta frontend/ con index.html")
