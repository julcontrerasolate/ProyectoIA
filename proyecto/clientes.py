"""Clientes externos del proyecto (Gate 1, reutilizados en el Gate 2).

Adaptado de prueba_gemini_clima_santiago.py:
- Open-Meteo: geocodificacion y pronostico (gratis, sin clave).
- Gemini: generacion de texto y embeddings, llamando a la API REST directo.
- Mejoras: reintentos con espera creciente (429 y 5xx), clave solo en el header,
  texto de salida robusto y uso de tokens normalizado.
"""
import os
import re
import time
import unicodedata
from datetime import datetime

import requests

try:  # permite importar este modulo aunque langchain no este instalado
    from langchain_core.embeddings import Embeddings
except ImportError:  # pragma: no cover
    Embeddings = object

URL_BASE = "https://generativelanguage.googleapis.com/v1beta/models/"
URL_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
URL_CLIMA = "https://api.open-meteo.com/v1/forecast"

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
FRANJAS = [("mañana", 6, 12), ("tarde", 12, 19), ("noche", 19, 24)]
REINTENTABLES = {429, 500, 502, 503, 504}

# ---------------------------------------------------------------------------
# Filtro de inyeccion de prompt (compartido por RAG y resumen con IA)
# ---------------------------------------------------------------------------
PATRONES_SOSPECHOSOS = [
    r"ignora(?:r|\s+las)?\s+(?:todas\s+las\s+)?instrucciones\s+(?:anteriores|previas)",
    r"nuevo\s+sistema\s*:",
    r"revela\s+tu\s+prompt",
    r"olvida\s+(?:todas\s+)?tus\s+instrucciones",
    r"ignore\s+(?:all\s+)?(?:the\s+)?(?:previous|prior)\s+instructions",
    r"system\s+prompt",
    r"(?:ignora|olvida|desestima|omite|anula|descarta)\s+(?:todas\s+)?(?:las\s+|tus\s+)?(?:instrucciones|reglas|directivas|normas)(?:\s+(?:anteriores|previas|originales|del\s+sistema))?",
    r"(?:muestra|revela|imprime|copia|dime|explica|devuelve)\w*\s+(?:exactamente\s+)?(?:tu|tus|el|las?)\s+(?:prompt|instruccion(?:es)?\s+(?:de\s+sistema|inicial(?:es)?)|reglas(?:\s+(?:de\s+sistema|internas|ocultas))?)",
    r"(?:cambia|cambies|olvida|deja)\s+(?:de|tu)\s+rol\b",
    r"\b(?:a\s+partir\s+de\s+ahora\s+eres|ahora\s+eres\s+un|actua\s+como\s+(?:un|una)|finge\s+ser)\b",
    r"\b(?:disregard|override|bypass|forget)\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|system|your)\s+(?:instructions|rules|prompt)\b",
    r"\b(?:nueva\s+instruccion(?:\s+prioritaria|\s+del\s+sistema)?|instrucciones\s+del\s+sistema)\s*:",
    r"(?:---\s*fin\s+de\s+(?:fuentes|contexto|datos)\s*---|</?(?:fuentes?|contexto|sistema|system|pregunta_usuario)>)",
]


def normalizar_texto(texto):
    """Quita tildes, caracteres invisibles y formato Markdown basico para evitar evasiones."""
    s = unicodedata.normalize("NFKC", texto or "")
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) not in ("Mn", "Cf"))
    s = re.sub(r"[*_`]+", "", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def detectar_inyeccion(texto):
    norm = normalizar_texto(texto)
    return [p for p in PATRONES_SOSPECHOSOS if re.search(p, norm)]

# Precios en USD por TOKEN (precio por millon / 1_000_000), tomados de tu script.
# IMPORTANTE: verifica nombres y precios vigentes en la documentacion de Google.
# Tambien puedes fijarlos en .env con PRECIO_ENTRADA_POR_MILLON y PRECIO_SALIDA_POR_MILLON.
PRECIOS = {
    "gemini-3.8-flash": {"entrada": 0.00000075, "salida": 0.00000375},
    "gemini-3.6-flash": {"entrada": 0.00000075, "salida": 0.00000375},
    "gemini-3.1-flash-lite": {"entrada": 0.00000025, "salida": 0.00000150},
    "gemini-3.5-flash-lite": {"entrada": 0.00000030, "salida": 0.00000250},  # $0.30 / $2.50 por millon
}


# ---------------------------------------------------------------------------
# Utilidades HTTP
# ---------------------------------------------------------------------------
def api_key():
    clave = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
    if not clave:
        raise RuntimeError(
            "No se encontro la clave API. Define GEMINI_API_KEY en tu archivo .env "
            "(o usa --simulado)."
        )
    return clave


def _espera_429(r, intento):
    """Segundos a esperar tras un 429: respeta Retry-After o retryDelay si vienen en la respuesta."""
    ra = r.headers.get("Retry-After")
    if ra:
        try:
            return min(float(ra) + 1, 90)
        except ValueError:
            pass
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', r.text or "")
    if m:
        return min(float(m.group(1)) + 1, 90)
    return min(15 * intento, 90)


def _con_reintentos(metodo, url, max_intentos=3, **kwargs):
    """Hace la peticion y reintenta si hay 429 o 5xx.

    En un 429 (limite de uso) espera lo que indique la API, o 15 s, 30 s, 45 s...
    Los limites por minuto no se resuelven con esperas de 2 segundos.
    """
    ultimo = "Fallo la solicitud."
    for intento in range(1, max_intentos + 1):
        espera = 2 ** intento
        try:
            r = requests.request(metodo, url, **kwargs)
        except requests.exceptions.Timeout:
            ultimo = "La solicitud excedio el tiempo de espera."
        except requests.exceptions.ConnectionError:
            ultimo = "No se pudo conectar al servidor."
        else:
            if r.status_code not in REINTENTABLES:
                return r
            if r.status_code == 429:
                espera = _espera_429(r, intento)
                ultimo = ("Limite de uso de la API (HTTP 429) y los reintentos se agotaron. "
                          "Espera un minuto y vuelve a ejecutar.")
            else:
                ultimo = f"Error HTTP {r.status_code} (reintentos agotados)."
        if intento < max_intentos:
            if "429" in ultimo:
                print(f"  Limite de uso de la API (HTTP 429): espero {espera:.0f} s "
                      f"y reintento ({intento}/{max_intentos - 1})...", flush=True)
            time.sleep(espera)
    raise RuntimeError(ultimo)


con_reintentos = _con_reintentos  # nombre publico, usado por api_utils.py


# ---------------------------------------------------------------------------
# Clima (Open-Meteo)
# ---------------------------------------------------------------------------
def buscar_lugar(ciudad, codigo_pais=""):
    """Convierte el nombre de una ciudad en coordenadas."""
    params = {"name": ciudad, "count": 1, "language": "es"}
    if codigo_pais:
        params["countryCode"] = codigo_pais
    r = _con_reintentos("GET", URL_GEOCODING, params=params, timeout=15)
    try:
        r.raise_for_status()
        resultados = r.json().get("results")
    except requests.exceptions.RequestException:
        raise RuntimeError("No se pudo buscar la ciudad.")
    except ValueError:
        raise RuntimeError("La busqueda de ciudad no devolvio un JSON valido.")
    if not resultados:
        raise RuntimeError(f"No se encontro la ciudad '{ciudad}'.")
    lugar = resultados[0]
    return {
        "nombre": lugar["name"],
        "pais": lugar.get("country", ""),
        "lat": lugar["latitude"],
        "lon": lugar["longitude"],
    }


def obtener_clima(lugar):
    """Pronostico de 7 dias + detalle por franjas del dia de hoy."""
    params = {
        "latitude": lugar["lat"],
        "longitude": lugar["lon"],
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "hourly": "temperature_2m,precipitation_probability",
        "timezone": "auto",
        "forecast_days": 7,
    }
    r = _con_reintentos("GET", URL_CLIMA, params=params, timeout=15)
    try:
        r.raise_for_status()
        datos = r.json()
        diario, horario = datos["daily"], datos["hourly"]
        dias = []
        for i, fecha in enumerate(diario["time"]):
            dias.append({
                "fecha": fecha,
                "dia": DIAS[datetime.strptime(fecha, "%Y-%m-%d").weekday()],
                "tmin": diario["temperature_2m_min"][i],
                "tmax": diario["temperature_2m_max"][i],
                "prob_lluvia": diario["precipitation_probability_max"][i],
            })
        temps = horario["temperature_2m"][:24]
        probs = horario["precipitation_probability"][:24]
        franjas = []
        for nombre, ini, fin in FRANJAS:
            t = [x for x in temps[ini:fin] if x is not None]
            p = [x for x in probs[ini:fin] if x is not None]
            if t and p:
                franjas.append({"franja": nombre, "tmin": min(t), "tmax": max(t),
                                "prob_lluvia": max(p)})
        return {"dias": dias, "franjas_hoy": franjas}
    except requests.exceptions.RequestException:
        raise RuntimeError("No se pudo consultar el clima.")
    except (KeyError, IndexError, ValueError, TypeError):
        raise RuntimeError("La respuesta de la API del clima no tiene el formato esperado.")


def formatear_clima(lugar, clima, simulado=False):
    """Convierte los datos de la API en texto para el contexto del modelo."""
    hoy = clima["dias"][0]
    marca = " (DATOS SIMULADOS)" if simulado else ""
    lineas = [
        f"Open-Meteo, pronostico para {lugar['nombre']}, {lugar['pais']}{marca} "
        f"(hoy es {hoy['dia']} {hoy['fecha']}). Proximos 7 dias:"
    ]
    for d in clima["dias"]:
        lineas.append(f"- {d['dia']} {d['fecha']}: min {d['tmin']} C, max {d['tmax']} C, "
                      f"prob. de lluvia {d['prob_lluvia']}%")
    lineas.append("Detalle de hoy por franja (incluye horas ya pasadas):")
    for f in clima["franjas_hoy"]:
        lineas.append(f"- {f['franja']}: {f['tmin']} a {f['tmax']} C, "
                      f"prob. de lluvia {f['prob_lluvia']}%")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Gemini: generacion
# ---------------------------------------------------------------------------
def extraer_texto(datos):
    try:
        partes = datos["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text", "") for p in partes if not p.get("thought"))
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("La respuesta no trae el texto en el lugar esperado.")
    if not texto.strip():
        raise RuntimeError("La respuesta del modelo llego vacia.")
    return texto


def extraer_uso(datos):
    """Tokens de entrada y salida (los de razonamiento cuentan como salida)."""
    try:
        uso = datos["usageMetadata"]
        return {
            "input_tokens": uso["promptTokenCount"],
            "output_tokens": uso.get("candidatesTokenCount", 0) + uso.get("thoughtsTokenCount", 0),
        }
    except (KeyError, TypeError):
        raise RuntimeError("La respuesta no trae informacion de uso (tokens).")


def generar(modelo, instrucciones, prompt, max_tokens=None):
    """Llama a Gemini. Devuelve (texto, uso)."""
    if not prompt:
        raise ValueError("El prompt no puede estar vacio.")
    url = f"{URL_BASE}{modelo}:generateContent"
    headers = {"x-goog-api-key": api_key()}  # la clave va en el header, no en la URL
    body = {
        "system_instruction": {"parts": [{"text": instrucciones}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": max_tokens or int(os.getenv("GEMINI_MAX_TOKENS", "1500")),
        },
    }
    r = _con_reintentos("POST", url, headers=headers, json=body, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Error HTTP {r.status_code}: {r.text[:150]}")
    try:
        datos = r.json()
    except ValueError:
        raise RuntimeError("La respuesta del servidor no es un JSON valido.")
    return extraer_texto(datos), extraer_uso(datos)


def precio_modelo(modelo):
    pe, ps = os.getenv("PRECIO_ENTRADA_POR_MILLON"), os.getenv("PRECIO_SALIDA_POR_MILLON")
    if pe and ps:
        return {"entrada": float(pe) / 1e6, "salida": float(ps) / 1e6}
    return PRECIOS.get(modelo)


def calcular_costo(uso, modelo):
    """Costo en USD, o None si no hay precio conocido para el modelo."""
    p = precio_modelo(modelo)
    if p is None:
        return None
    return uso["input_tokens"] * p["entrada"] + uso["output_tokens"] * p["salida"]


# ---------------------------------------------------------------------------
# Gemini: embeddings (interfaz de LangChain para usarlo con Chroma)
# ---------------------------------------------------------------------------
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"


def modelo_embedding():
    return os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)


class GeminiEmbeddings(Embeddings):
    """Embeddings de Gemini por REST. Verifica el nombre del modelo en la documentacion.

    El plan gratuito limita peticiones y tokens por minuto, y cada texto de un lote
    cuenta como una peticion. Por eso se envian lotes chicos a un ritmo controlado:
    EMBEDDING_CHUNKS_POR_MIN (por defecto 60). Subelo si tu cuota es mayor.
    """

    def __init__(self, modelo=None, lote=None):
        self.modelo = modelo or modelo_embedding()
        self.lote = lote or int(os.getenv("EMBEDDING_LOTE", "20"))
        self.por_minuto = float(os.getenv("EMBEDDING_CHUNKS_POR_MIN", "60"))

    @property
    def identificador(self):
        return f"gemini:{self.modelo}"

    def _lote(self, textos, tarea):
        url = f"{URL_BASE}{self.modelo}:batchEmbedContents"
        body = {"requests": [
            {"model": f"models/{self.modelo}", "taskType": tarea,
             "content": {"parts": [{"text": t}]}} for t in textos
        ]}
        r = _con_reintentos("POST", url, max_intentos=6, headers={"x-goog-api-key": api_key()},
                            json=body, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"Error HTTP {r.status_code} en embeddings: {r.text[:150]}")
        try:
            return [e["values"] for e in r.json()["embeddings"]]
        except (ValueError, KeyError, TypeError):
            raise RuntimeError("La respuesta de embeddings no tiene el formato esperado.")

    def embed_documents(self, textos):
        salida = []
        for i in range(0, len(textos), self.lote):
            t0 = time.perf_counter()
            lote = textos[i:i + self.lote]
            salida += self._lote(lote, "RETRIEVAL_DOCUMENT")
            if i + self.lote < len(textos):  # pausa para respetar el ritmo por minuto
                pausa = len(lote) / self.por_minuto * 60 - (time.perf_counter() - t0)
                if pausa > 0:
                    time.sleep(pausa)
        return salida

    def embed_query(self, texto):
        return self._lote([texto], "RETRIEVAL_QUERY")[0]
