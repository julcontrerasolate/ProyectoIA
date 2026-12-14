"""Resumen en lenguaje simple generado con Gemini (aparece solo, sin que la persona pregunte).

A partir del historial y del pronostico del lugar, Gemini escribe 3 o 4 frases: como esta hoy frente a
otros anos y si esta epoca del ano se calienta, se enfria o no tiene tendencia clara. Una llamada por lugar
y por dia: el resultado se guarda en cache (la mayor parte de las visitas no cuesta nada).
La funcion de generacion se recibe por parametro para poder probar sin red.
"""
import re
import threading
import time

import clientes
import historico
import prompts

TTL = 6 * 3600
MAX_ENTRADAS = 300
_cache = {}
_candado = threading.Lock()


def limpiar_lugar(lugar):
    """El nombre del lugar llega por la URL y entra a un prompt: se deja solo texto simple y corto."""
    return re.sub(r"[^\w\s\-.,()]", "", lugar or "", flags=re.UNICODE).strip()[:60] or "este lugar"


def limpiar_texto(t):
    """Quita formato (negritas, titulos, vinetas) por si el modelo lo agrega."""
    t = re.sub(r"[*_#`]+", "", t or "")
    return re.sub(r"\s*\n\s*", " ", t).strip()


def vaciar_cache():
    with _candado:
        _cache.clear()


def generar_resumen(res, lugar, clave, generar_fn, modelo):
    """res: resultado de historico.resumen(). generar_fn(modelo, instrucciones, prompt) -> (texto, uso).
    Devuelve {'texto','uso','costo','modelo','cache'}. RuntimeError si Gemini falla."""
    lugar = limpiar_lugar(lugar)
    if clientes.detectar_inyeccion(lugar):
        lugar = "este lugar"
    k = (clave, res["hoy"]["fecha"], lugar)
    ahora = time.time()
    with _candado:
        hit = _cache.get(k)
        if hit and ahora - hit[0] < TTL:
            return dict(hit[1], cache=True)
    datos = historico.texto_resumen(res, lugar)
    texto, uso = generar_fn(modelo, prompts.PROMPT_RESUMEN, f"<datos>\n{datos}\n</datos>\n\nEscribe el resumen.")
    texto = limpiar_texto(texto)
    if not texto:
        raise RuntimeError("El modelo no devolvio texto.")
    r = {"texto": texto, "uso": uso, "costo": clientes.calcular_costo(uso, modelo), "modelo": modelo}
    with _candado:
        if len(_cache) >= MAX_ENTRADAS:
            _cache.clear()
        _cache[k] = (ahora, r)
    return dict(r, cache=False)
