"""Historico climatico: 10 anos de datos diarios por lugar, guardados en SQLite.

Fuente: reanalisis ERA5 (Historical Weather API de Open-Meteo, celda de ~25 km, ~5 dias de retraso).
Funcionamiento:
  - La primera vez que se pide un lugar se descargan 10 anos (de enero de hace 10 anos a hoy-6 dias).
  - Despues solo se actualiza una vez al dia, volviendo a pedir la ultima semana (corrige valores
    provisionales) y agregando lo nuevo. Es idempotente: (punto, fecha) es clave unica.
  - Lugares vecinos comparten la misma celda de 0,25 grados: un solo descargo para varias comunas.
Todo lo que no toca la red recibe la conexion o la funcion de descarga por parametro (se prueba sin red).
"""
import math
import os
import re
import sqlite3
import threading
import unicodedata
from datetime import date, datetime, timedelta, timezone

import clientes

URL_ARCHIVO = "https://archive-api.open-meteo.com/v1/archive"
ANIOS = 10
RETRASO_DIAS = 6          # ERA5 publica con ~5 dias de retraso
REVISAR_DIAS = 7          # cada actualizacion vuelve a pedir la ultima semana
VENTANA = 3               # +-3 dias alrededor de una fecha para el promedio de referencia
FUENTE = "ERA5 (Open-Meteo)"
COLUMNAS = {"tmax", "tmin", "tmedia", "precip"}
MESES = {m: i for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
MESES["setiembre"] = 9

ESQUEMA = """
CREATE TABLE IF NOT EXISTS clima_diario (
  punto TEXT NOT NULL, fecha TEXT NOT NULL,
  tmax REAL, tmin REAL, tmedia REAL, precip REAL,
  fuente TEXT NOT NULL, ingestado TEXT NOT NULL,
  PRIMARY KEY (punto, fecha));
CREATE TABLE IF NOT EXISTS cobertura (
  punto TEXT PRIMARY KEY, desde TEXT NOT NULL, hasta TEXT NOT NULL, actualizado TEXT NOT NULL);
"""

_candados, _guardia = {}, threading.Lock()


def conectar(ruta=None):
    ruta = ruta or os.getenv("HISTORICO_DB", "historico.sqlite3")
    if os.path.dirname(ruta):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
    con = sqlite3.connect(ruta, timeout=30)
    con.executescript(ESQUEMA)
    return con


def celda(lat, lon):
    """Ajusta el punto a la malla de 0,25 grados de ERA5."""
    return round(lat * 4) / 4 + 0.0, round(lon * 4) / 4 + 0.0


def clave(lat, lon):
    la, lo = celda(lat, lon)
    return f"{la:.2f},{lo:.2f}"


def mismo_dia(f, anio):
    """La misma fecha en otro ano (29 de febrero -> 28 de febrero)."""
    try:
        return f.replace(year=anio)
    except ValueError:
        return f.replace(year=anio, day=28)


# ---------------------------------------------------------------------------
# Descarga y actualizacion incremental
# ---------------------------------------------------------------------------
def descargar(la, lo, desde, hasta):
    """Pide a Open-Meteo los datos diarios. Devuelve [(fecha, tmax, tmin, tmedia, precip), ...]."""
    params = {"latitude": la, "longitude": lo, "start_date": desde.isoformat(), "end_date": hasta.isoformat(),
              "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum",
              "timezone": "auto", "models": "era5"}
    r = clientes.con_reintentos("GET", URL_ARCHIVO, params=params, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Open-Meteo (historico) respondio HTTP {r.status_code}")
    try:
        d = r.json()["daily"]
        filas = list(zip(d["time"], d["temperature_2m_max"], d["temperature_2m_min"],
                         d["temperature_2m_mean"], d["precipitation_sum"]))
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Open-Meteo (historico) devolvio un formato inesperado.")
    return [f for f in filas if any(v is not None for v in f[1:])]


def _candado(k):
    with _guardia:
        return _candados.setdefault(k, threading.Lock())


def cobertura(con, k):
    f = con.execute("SELECT desde, hasta, actualizado FROM cobertura WHERE punto=?", (k,)).fetchone()
    return {"desde": f[0], "hasta": f[1], "actualizado": f[2]} if f else None


def asegurar_datos(con, lat, lon, hoy, descargar_fn=None):
    """Deja el historico del lugar al dia. Devuelve la clave del punto. RuntimeError si no hay datos."""
    descargar_fn = descargar_fn or descargar
    la, lo = celda(lat, lon)
    k = clave(lat, lon)
    objetivo = hoy - timedelta(days=RETRASO_DIAS)
    inicio = date(hoy.year - ANIOS, 1, 1)
    with _candado(k):
        cob = cobertura(con, k)
        if cob and cob["actualizado"][:10] >= hoy.isoformat():
            return k                                            # ya actualizado hoy
        desde = max(inicio, date.fromisoformat(cob["hasta"]) - timedelta(days=REVISAR_DIAS)) if cob else inicio
        try:
            filas = descargar_fn(la, lo, desde, objetivo)
        except RuntimeError:
            if cob:
                return k                                        # se sirven los datos que ya hay
            raise
        ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        con.executemany(
            "INSERT INTO clima_diario(punto,fecha,tmax,tmin,tmedia,precip,fuente,ingestado) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(punto,fecha) DO UPDATE SET tmax=excluded.tmax,tmin=excluded.tmin,"
            "tmedia=excluded.tmedia,precip=excluded.precip,ingestado=excluded.ingestado",
            [(k, f[0], f[1], f[2], f[3], f[4], FUENTE, ahora) for f in filas])
        con.execute("INSERT INTO cobertura(punto,desde,hasta,actualizado) VALUES(?,?,?,?) "
                    "ON CONFLICT(punto) DO UPDATE SET hasta=excluded.hasta, actualizado=excluded.actualizado",
                    (k, inicio.isoformat() if not cob else cob["desde"], objetivo.isoformat(), hoy.isoformat()))
        con.commit()
    return k


# ---------------------------------------------------------------------------
# Estadisticas
# ---------------------------------------------------------------------------
def _media(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _valores(con, k, col, desde, hasta):
    assert col in COLUMNAS
    return [r[0] for r in con.execute(
        f"SELECT {col} FROM clima_diario WHERE punto=? AND fecha BETWEEN ? AND ? AND {col} IS NOT NULL",
        (k, desde.isoformat(), hasta.isoformat()))]


def _dif(a, b):
    return None if a is None or b is None else a - b


def promedio_fecha(con, k, f, col, primer_anio, ultimo_anio):
    """Promedio de `col` alrededor de la misma fecha (+-3 dias) en los DEMAS anos de la cobertura.
    Devuelve (promedio, cantidad_de_anios)."""
    medias = []
    for y in range(primer_anio, ultimo_anio + 1):
        if y == f.year:
            continue
        c = mismo_dia(f, y)
        m = _media(_valores(con, k, col, c - timedelta(days=VENTANA), c + timedelta(days=VENTANA)))
        if m is not None:
            medias.append(m)
    return _media(medias), len(medias)


def regresion(pares):
    """Recta de minimos cuadrados y_ = a + b*x. Devuelve None con menos de 5 puntos.
    'significativa' es True si la pendiente supera 2 errores estandar (criterio aproximado)."""
    pares = [(x, y) for x, y in pares if y is not None]
    n = len(pares)
    if n < 5:
        return None
    mx, my = _media([p[0] for p in pares]), _media([p[1] for p in pares])
    sxx = sum((x - mx) ** 2 for x, _ in pares)
    if sxx == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in pares) / sxx
    a = my - b * mx
    se = math.sqrt(sum((y - (a + b * x)) ** 2 for x, y in pares) / (n - 2) / sxx)
    return {"pendiente": b, "intercepto": a, "se": se, "n": n, "significativa": abs(b) > 2 * se}


def tendencia_por_decada(pares):
    """Pendiente en grados por decada. None si hay menos de 5 puntos."""
    reg = regresion(pares)
    return None if reg is None else 10 * reg["pendiente"]


def _r(v, n=1):
    return None if v is None else round(v, n)


def resumen(con, k, hoy, tmax_hoy=None, tmin_hoy=None):
    """Todo lo que muestra el panel: hoy vs el mismo dia, ultimos 30 dias y serie anual."""
    cob = cobertura(con, k)
    if not cob:
        raise RuntimeError("Sin datos historicos para este punto.")
    a0, fin = int(cob["desde"][:4]), date.fromisoformat(cob["hasta"])
    anios = []
    for y in range(a0, hoy.year):
        f = mismo_dia(hoy, y).isoformat()
        r = con.execute("SELECT tmax,tmin,precip FROM clima_diario WHERE punto=? AND fecha=?", (k, f)).fetchone()
        c = mismo_dia(hoy, y)
        vent = _media(_valores(con, k, "tmax", c - timedelta(days=VENTANA), c + timedelta(days=VENTANA)))
        anios.append({"anio": y, "tmax": _r(r[0]) if r else None, "tmin": _r(r[1]) if r else None,
                      "precip": _r(r[2]) if r else None, "tmax_ventana": _r(vent)})
    pasado = next((a for a in anios if a["anio"] == hoy.year - 1), None)
    prom, n = promedio_fecha(con, k, hoy, "tmax", a0, fin.year)
    reg_d = regresion([(a["anio"], a["tmax_ventana"]) for a in anios])
    tend_dia = None if reg_d is None else {
        "por_decada": _r(reg_d["pendiente"] * 10, 2), "significativa": reg_d["significativa"], "n": reg_d["n"],
        "recta": {"anio0": a0, "valor0": _r(reg_d["intercepto"] + reg_d["pendiente"] * a0, 2),
                  "pendiente": _r(reg_d["pendiente"], 3)}}

    ini = fin - timedelta(days=29)
    actual = _media(_valores(con, k, "tmax", ini, fin))
    anterior = _media(_valores(con, k, "tmax", mismo_dia(ini, ini.year - 1), mismo_dia(fin, fin.year - 1)))
    base = _media([_media(_valores(con, k, "tmax", mismo_dia(ini, ini.year - j), mismo_dia(fin, fin.year - j)))
                   for j in range(1, ANIOS + 1) if ini.year - j >= a0])

    serie = []
    for y in range(a0, fin.year + 1):
        r = con.execute("SELECT AVG(tmedia), SUM(precip), COUNT(*) FROM clima_diario WHERE punto=? AND fecha BETWEEN ? AND ?",
                        (k, f"{y}-01-01", f"{y}-12-31")).fetchone()
        if r[2]:
            serie.append({"anio": y, "tmedia": _r(r[0]), "precip": _r(r[1], 0), "dias": r[2], "parcial": r[2] < 360})
    tend = tendencia_por_decada([(s["anio"], s["tmedia"]) for s in serie if not s["parcial"]])
    completos = sum(1 for s in serie if not s["parcial"])
    reg_a = regresion([(s["anio"], s["tmedia"]) for s in serie if not s["parcial"]])
    tend_anual = None if reg_a is None else {"por_decada": _r(reg_a["pendiente"] * 10, 2),
                                             "significativa": reg_a["significativa"], "n": reg_a["n"]}
    return {
        "cobertura": cob,
        "hoy": {"fecha": hoy.isoformat(), "tmax": _r(tmax_hoy), "tmin": _r(tmin_hoy)},
        "mismo_dia": {"anios": anios, "pasado": pasado, "promedio": _r(prom), "n_anios": n, "tendencia": tend_dia,
                      "dif_pasado": _r(_dif(tmax_hoy, pasado["tmax"] if pasado else None)),
                      "dif_promedio": _r(_dif(tmax_hoy, prom))},
        "ventana30": {"desde": ini.isoformat(), "hasta": fin.isoformat(), "actual": _r(actual),
                      "anio_pasado": _r(anterior), "promedio": _r(base),
                      "dif_pasado": _r(_dif(actual, anterior)), "dif_promedio": _r(_dif(actual, base))},
        "anual": serie, "tendencia_por_decada": _r(tend, 2), "anios_tendencia": completos, "tendencia_anual": tend_anual,
        "fuente": "Reanálisis ERA5 vía Open-Meteo (celda de ~25 km). El valor de hoy es pronóstico.",
    }


def dia(con, k, f):
    """Un dia cualquiera dentro de la cobertura, comparado con esa fecha en los demas anos. None si no hay dato."""
    cob = cobertura(con, k)
    if not cob or not (cob["desde"] <= f.isoformat() <= cob["hasta"]):
        return None
    r = con.execute("SELECT tmax,tmin,tmedia,precip FROM clima_diario WHERE punto=? AND fecha=?",
                    (k, f.isoformat())).fetchone()
    if not r:
        return None
    a0 = int(cob["desde"][:4])
    prom, n = promedio_fecha(con, k, f, "tmax", a0, int(cob["hasta"][:4]))
    return {"fecha": f.isoformat(), "tmax": _r(r[0]), "tmin": _r(r[1]), "tmedia": _r(r[2]), "precip": _r(r[3]),
            "promedio_tmax": _r(prom), "n_anios": n, "dif_promedio": _r(_dif(r[0], prom)), "cobertura": cob}


def resumen_para_punto(lat, lon, hoy, tmax_hoy=None, tmin_hoy=None, ruta=None, descargar_fn=None):
    con = conectar(ruta)
    try:
        k = asegurar_datos(con, lat, lon, hoy, descargar_fn)
        return resumen(con, k, hoy, tmax_hoy, tmin_hoy)
    finally:
        con.close()


def dia_para_punto(lat, lon, f, hoy, ruta=None, descargar_fn=None):
    con = conectar(ruta)
    try:
        return dia(con, asegurar_datos(con, lat, lon, hoy, descargar_fn), f)
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Para el asistente: entiende fechas en espanol y arma el contexto [DB1]
# ---------------------------------------------------------------------------
def _sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


NUMEROS = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20}


def extraer_fecha(pregunta, hoy):
    """('dia', date) | ('mes', anio, mes) | None. Entiende '6 de noviembre de 2016', '2016-11-06',
    '06/11/2016', 'hace 10 / diez anos', 'hace una decada', 'el ano pasado', 'este mismo dia en 2016'
    y 'noviembre de 2016'."""
    t = _sin_tildes(pregunta)
    try:
        m = re.search(r"\b(\d{1,2})\s+de\s+([a-z]+)\s+(?:de|del)\s+(\d{4})\b", t)
        if m and m.group(2) in MESES:
            return ("dia", date(int(m.group(3)), MESES[m.group(2)], int(m.group(1))))
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
        if m:
            return ("dia", date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t)
        if m:
            return ("dia", date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
    except ValueError:
        return None
    if re.search(r"\bhace\s+(?:una|1)\s+decada\b", t):
        return ("dia", mismo_dia(hoy, hoy.year - 10))
    m = re.search(r"\bhace\s+(\d{1,2}|[a-z]+)\s+anos?\b", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMEROS.get(m.group(1))
        if n and 1 <= n <= 80:
            return ("dia", mismo_dia(hoy, hoy.year - n))
    if re.search(r"\bano pasado\b|\bhace un ano\b", t):
        return ("dia", mismo_dia(hoy, hoy.year - 1))
    anio = re.search(r"\b((?:19|20)\d{2})\b", t)
    if anio and re.search(r"\b(?:mismo dia|este dia|hoy|esta fecha|misma fecha)\b", t) and int(anio.group(1)) <= hoy.year:
        return ("dia", mismo_dia(hoy, int(anio.group(1))))
    m = re.search(r"\b([a-z]+)\s+(?:de|del)\s+(\d{4})\b", t)
    if m and m.group(1) in MESES:
        return ("mes", int(m.group(2)), MESES[m.group(1)])
    return None


def _fmt(v, u=""):
    return "sin dato" if v is None else f"{v:.1f}{u}".replace(".", ",")


def _sg(d, u=" C"):
    return "sin dato" if d is None else f"{d:+.1f}{u}".replace(".", ",")


def texto_resumen(res, lugar):
    """El mismo resumen que ve la persona en el mapa, en texto para el modelo (asistente y resumen con IA)."""
    md, v, hoy, cob = res["mismo_dia"], res["ventana30"], res["hoy"], res["cobertura"]
    L = [f"Datos del punto cercano a {lugar} (reanalisis ERA5 via Open-Meteo, celda de ~25 km; NO es una estacion "
         f"meteorologica; el valor de hoy es pronostico). Historial: {cob['desde']} a {cob['hasta']}."]
    if hoy["tmax"] is not None:
        L.append(f"- Hoy ({hoy['fecha']}): maxima prevista {_fmt(hoy['tmax'], ' C')}, minima prevista {_fmt(hoy['tmin'], ' C')}.")
    L.append("- Maxima de esta misma fecha en anos anteriores (entre parentesis, promedio +-3 dias): " +
             "; ".join(f"{a['anio']}: {_fmt(a['tmax'])} ({_fmt(a['tmax_ventana'])})" for a in md["anios"]) + ".")
    if hoy["tmax"] is not None and md["promedio"] is not None:
        extra = ""
        if md["pasado"] and md["dif_pasado"] is not None:
            extra = f" y {_sg(md['dif_pasado'], ' C')} frente al mismo dia de {md['pasado']['anio']}"
        L.append(f"- El promedio de esta fecha en {md['n_anios']} anos es {_fmt(md['promedio'], ' C')}: "
                 f"hoy esta {_sg(md['dif_promedio'], ' C')} respecto de ese promedio{extra}.")
    t = md.get("tendencia")
    if t:
        L.append(f"- Tendencia de esta epoca del ano (maxima, +-3 dias, {t['n']} anos): {_sg(t['por_decada'], ' C')} por decada; "
                 + ("tendencia clara." if t["significativa"] else "NO concluyente (dentro de la variacion normal entre anos)."))
    L.append(f"- Ultimos 30 dias (hasta {v['hasta']}): maxima media {_fmt(v['actual'], ' C')}; "
             f"{_sg(v['dif_pasado'], ' C')} frente al mismo periodo del ano pasado y {_sg(v['dif_promedio'], ' C')} "
             f"frente al promedio de anos anteriores.")
    completos = [a for a in res["anual"] if not a["parcial"]]
    if completos:
        ta = res.get("tendencia_anual")
        L.append("- Temperatura media anual (C): " + "; ".join(f"{a['anio']}: {_fmt(a['tmedia'])}" for a in completos) +
                 (f". Tendencia anual: {_sg(ta['por_decada'], ' C')} por decada ("
                  + ("clara" if ta["significativa"] else "no concluyente") + ")." if ta else "."))
    return "\n".join(L)


def _bloque_referencia(con, k, cob, ref, a0):
    """Datos de un dia o mes concreto mencionado en la pregunta. Devuelve (lineas, filas)."""
    ultimo = int(cob["hasta"][:4])
    if ref[0] == "dia":
        f = ref[1]
        d = dia(con, k, f)
        if d is None:
            return [f"No hay datos para {f.isoformat()}: queda fuera del historial."], 0
        serie = [f"{y}: {_fmt(_media(_valores(con, k, 'tmax', mismo_dia(f, y), mismo_dia(f, y))))}"
                 for y in range(a0, ultimo + 1) if y != f.year]
        return [f"- Dia pedido, {d['fecha']}: maxima {_fmt(d['tmax'], ' C')}, minima {_fmt(d['tmin'], ' C')}, "
                f"media {_fmt(d['tmedia'], ' C')}, precipitacion {_fmt(d['precip'], ' mm')}.",
                f"- Promedio de la maxima para esa fecha (+-3 dias) en {d['n_anios']} anos distintos: "
                f"{_fmt(d['promedio_tmax'], ' C')}; diferencia de ese dia: {_sg(d['dif_promedio'], ' C')}.",
                "- Maxima en esa misma fecha por ano (C): " + "; ".join(serie) + "."], 1
    _, y, mes = ref
    ini = date(y, mes, 1)
    fin = date(y + (mes == 12), mes % 12 + 1, 1) - timedelta(days=1)
    if ini.isoformat() < cob["desde"] or ini.isoformat() > cob["hasta"]:
        return [f"No hay datos para {mes:02d}/{y}: queda fuera del historial."], 0
    tx, tn = _media(_valores(con, k, "tmax", ini, fin)), _media(_valores(con, k, "tmin", ini, fin))
    otros = [_media(_valores(con, k, "tmax", date(yy, mes, 1), date(yy + (mes == 12), mes % 12 + 1, 1) - timedelta(days=1)))
             for yy in range(a0, ultimo + 1) if yy != y]
    ref_m = _media(otros)
    return [f"- Mes pedido, {mes:02d}/{y}: maxima media {_fmt(tx, ' C')}, minima media {_fmt(tn, ' C')}, "
            f"lluvia total {_fmt(sum(_valores(con, k, 'precip', ini, fin)), ' mm')}.",
            f"- Maxima media de ese mes en los demas anos: {_fmt(ref_m, ' C')}; diferencia: "
            f"{'sin dato' if tx is None or ref_m is None else _sg(tx - ref_m, ' C')}."], 1


def contexto_para_pregunta(pregunta, lat, lon, lugar, hoy=None, tmax_hoy=None, tmin_hoy=None,
                           ruta=None, descargar_fn=None):
    """Contexto [DB1] para el asistente: SIEMPRE el resumen historico del lugar (los mismos datos que ve la
    persona en el mapa) y, si la pregunta menciona un dia o mes concretos, ese dato puntual ademas."""
    hoy = hoy or date.today()
    ref = extraer_fecha(pregunta, hoy)
    con = conectar(ruta)
    try:
        k = asegurar_datos(con, lat, lon, hoy, descargar_fn)
        cob = cobertura(con, k)
        bloques, filas = [texto_resumen(resumen(con, k, hoy, tmax_hoy, tmin_hoy), lugar)], 1
        if ref:
            lineas, f = _bloque_referencia(con, k, cob, ref, int(cob["desde"][:4]))
            bloques += lineas
            filas += f
        return {"texto": "\n".join(bloques), "titulo": "Historial de 10 anos del lugar",
                "fecha": f"{cob['desde']} a {cob['hasta']}", "filas": filas}
    finally:
        con.close()
