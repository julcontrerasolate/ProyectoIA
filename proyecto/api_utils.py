"""Logica de la API que no depende de FastAPI (asi se puede probar sin levantar el servidor).

- parsear_puntos: valida las coordenadas que llegan por la URL.
- pedir_clima: consulta Open-Meteo con parametros FIJOS (la API no es un proxy abierto:
  solo el par latitud/longitud, ya validado, viene del usuario) y guarda el resultado en cache.
- LimiteTasa: tope de preguntas por minuto y por cliente, para proteger la cuota de Gemini.
"""
import math
import threading
import time

import clientes

PARAMS_FIJOS = {
    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    "timezone": "auto",
    "forecast_days": 7,
}
MAX_PUNTOS = 40
TTL_CACHE = 600           # segundos
MAX_ENTRADAS_CACHE = 500

_cache = {}
_candado = threading.Lock()


def parsear_puntos(lat, lon, maximo=MAX_PUNTOS):
    """'-33.4,-33.5' y '-70.6,-70.7' -> [(-33.4, -70.6), (-33.5, -70.7)]. ValueError si no es valido."""
    try:
        lats = [float(x) for x in lat.split(",")]
        lons = [float(x) for x in lon.split(",")]
    except (ValueError, AttributeError):
        raise ValueError("lat y lon deben ser numeros separados por coma.")
    if not lats or len(lats) != len(lons):
        raise ValueError("lat y lon deben tener la misma cantidad de valores.")
    if len(lats) > maximo:
        raise ValueError(f"Maximo {maximo} puntos por consulta.")
    for a, b in zip(lats, lons):
        if not (math.isfinite(a) and math.isfinite(b) and -90 <= a <= 90 and -180 <= b <= 180):
            raise ValueError("Coordenadas fuera de rango.")
    return [(round(a, 3), round(b, 3)) for a, b in zip(lats, lons)]


def pedir_clima(puntos, ttl=TTL_CACHE):
    """Devuelve una lista con un resultado de Open-Meteo por punto. RuntimeError si falla."""
    clave = tuple(puntos)
    ahora = time.time()
    with _candado:
        hit = _cache.get(clave)
        if hit and ahora - hit[0] < ttl:
            return hit[1]
    params = dict(PARAMS_FIJOS,
                  latitude=",".join(str(p[0]) for p in puntos),
                  longitude=",".join(str(p[1]) for p in puntos))
    r = clientes.con_reintentos("GET", clientes.URL_CLIMA, params=params, timeout=15)
    if r.status_code != 200:
        raise RuntimeError(f"Open-Meteo respondio HTTP {r.status_code}")
    try:
        datos = r.json()
    except ValueError:
        raise RuntimeError("Open-Meteo no devolvio un JSON valido.")
    datos = datos if isinstance(datos, list) else [datos]
    if len(datos) != len(puntos):
        raise RuntimeError("Open-Meteo devolvio una cantidad inesperada de resultados.")
    with _candado:
        if len(_cache) >= MAX_ENTRADAS_CACHE:
            _cache.clear()
        _cache[clave] = (ahora, datos)
    return datos


def vaciar_cache():
    with _candado:
        _cache.clear()


class LimiteTasa:
    """Permite como maximo `maximo` solicitudes por `ventana` segundos para cada clave."""

    def __init__(self, maximo, ventana):
        self.maximo, self.ventana = maximo, ventana
        self._historial = {}
        self._candado = threading.Lock()

    def permitir(self, clave, ahora=None):
        ahora = time.time() if ahora is None else ahora
        with self._candado:
            recientes = [t for t in self._historial.get(clave, []) if ahora - t < self.ventana]
            if len(recientes) >= self.maximo:
                self._historial[clave] = recientes
                return False
            recientes.append(ahora)
            self._historial[clave] = recientes
            return True
