"""Pruebas del historico climatico (sin red: la descarga se reemplaza por datos sinteticos).

  py pruebas_historico.py
"""
import math
import os
import shutil
import sys
import tempfile
from datetime import date, timedelta

TMP = tempfile.mkdtemp(prefix="hist_")
os.environ["HISTORICO_DB"] = os.path.join(TMP, "h.sqlite3")

import historico as h  # noqa: E402

resultados = []


def prueba(nombre):
    def deco(fn):
        try:
            fn()
            resultados.append((nombre, True, ""))
        except AssertionError as e:
            resultados.append((nombre, False, str(e)))
        except Exception as e:  # noqa: BLE001
            resultados.append((nombre, False, f"{type(e).__name__}: {e}"))
        return fn
    return deco


def tmax_de(f):
    """Serie sintetica: ciclo anual + 0,3 C de calentamiento por ano."""
    return 18 + 0.3 * (f.year - 2016) + 6 * math.cos((f.timetuple().tm_yday - 15) / 365 * 2 * math.pi)


class Descarga:
    """Descarga falsa: cuenta las llamadas y genera la serie sintetica."""
    def __init__(self):
        self.llamadas = []

    def __call__(self, la, lo, desde, hasta):
        self.llamadas.append((la, lo, desde, hasta))
        filas, f = [], desde
        while f <= hasta:
            t = tmax_de(f)
            filas.append((f.isoformat(), round(t, 2), round(t - 10, 2), round(t - 5, 2), 2.0 if f.toordinal() % 10 == 0 else 0.0))
            f += timedelta(days=1)
        return filas


HOY = date(2026, 12, 6)
SANTIAGO = (-33.4489, -70.6693)


@prueba("celda: comunas vecinas comparten celda de 0,25 grados y la clave es estable")
def _():
    assert h.celda(*SANTIAGO) == (-33.5, -70.75)
    assert h.clave(-33.4372, -70.6506) == h.clave(-33.4167, -70.66)   # Santiago Centro e Independencia
    assert h.clave(-33.35, -70.5167) != h.clave(*SANTIAGO)              # Lo Barnechea cae en otra celda
    assert h.clave(-33.4314, -70.6093) != h.clave(*SANTIAGO)            # Providencia tambien (cruza -70,625)


@prueba("descarga inicial: 10 anos desde enero de 2016 hasta hoy-6 dias, una sola llamada")
def _():
    d, con = Descarga(), h.conectar()
    k = h.asegurar_datos(con, *SANTIAGO, HOY, d)
    assert len(d.llamadas) == 1
    _, _, desde, hasta = d.llamadas[0]
    assert desde == date(2016, 1, 1) and hasta == HOY - timedelta(days=6), (desde, hasta)
    n = con.execute("SELECT COUNT(*) FROM clima_diario WHERE punto=?", (k,)).fetchone()[0]
    assert n == (hasta - desde).days + 1, n
    assert h.cobertura(con, k)["hasta"] == "2026-11-30"
    con.close()


@prueba("idempotente: el mismo dia no vuelve a descargar ni duplica filas")
def _():
    d, con = Descarga(), h.conectar()
    h.asegurar_datos(con, *SANTIAGO, HOY, d)
    antes = con.execute("SELECT COUNT(*) FROM clima_diario").fetchone()[0]
    h.asegurar_datos(con, *SANTIAGO, HOY, d)
    assert len(d.llamadas) == 0, "no debia pedir nada: ya estaba actualizado hoy"
    assert con.execute("SELECT COUNT(*) FROM clima_diario").fetchone()[0] == antes
    con.close()


@prueba("incremental: al dia siguiente pide solo la ultima semana + lo nuevo, sin duplicar")
def _():
    d, con = Descarga(), h.conectar()
    antes = con.execute("SELECT COUNT(*) FROM clima_diario").fetchone()[0]
    h.asegurar_datos(con, *SANTIAGO, HOY + timedelta(days=1), d)
    assert len(d.llamadas) == 1
    _, _, desde, hasta = d.llamadas[0]
    assert desde == date(2026, 11, 23) and hasta == date(2026, 12, 1), (desde, hasta)
    despues = con.execute("SELECT COUNT(*) FROM clima_diario").fetchone()[0]
    assert despues == antes + 1, f"debia agregar 1 dia nuevo: {antes} -> {despues}"
    con.close()


@prueba("si falla la actualizacion pero ya hay datos, se sirven los que existen; sin datos, falla")
def _():
    def cae(*a):
        raise RuntimeError("sin red")
    con = h.conectar()
    k = h.asegurar_datos(con, *SANTIAGO, HOY + timedelta(days=5), cae)
    assert h.cobertura(con, k) is not None
    try:
        h.asegurar_datos(con, -23.65, -70.4, HOY, cae)
    except RuntimeError:
        con.close()
        return
    assert False, "un lugar sin datos previos debia fallar"


@prueba("resumen: mismo dia vs ano pasado y vs promedio, con las diferencias correctas")
def _():
    con = h.conectar()
    k = h.clave(*SANTIAGO)
    tmax_hoy = tmax_de(date(2025, 12, 6)) + 3.5          # hoy 3,5 C mas calido que el mismo dia de 2025
    r = h.resumen(con, k, HOY, tmax_hoy, tmax_hoy - 10)
    md = r["mismo_dia"]
    assert md["pasado"]["anio"] == 2025 and len(md["anios"]) == 10, [a["anio"] for a in md["anios"]]
    assert abs(md["dif_pasado"] - 3.5) < 0.12, md["dif_pasado"]   # los valores se redondean a 1 decimal
    assert md["n_anios"] == 10 and md["dif_promedio"] > md["dif_pasado"], "el promedio de 10 anos es mas bajo que el ano pasado"
    v = r["ventana30"]
    cob = h.cobertura(con, k)
    assert v["hasta"] == cob["hasta"] and v["desde"] == (date.fromisoformat(cob["hasta"]) - timedelta(days=29)).isoformat(), v
    assert abs(v["dif_pasado"] - 0.3) < 0.15, v      # 0,3 C de calentamiento por ano en la serie
    con.close()


@prueba("serie anual y tendencia: recupera ~3,0 C por decada y marca el ano en curso como parcial")
def _():
    con = h.conectar()
    r = h.resumen(con, h.clave(*SANTIAGO), HOY, 25.0, 15.0)
    assert [s["anio"] for s in r["anual"]] == list(range(2016, 2027))
    assert r["anual"][-1]["parcial"] is True and r["anual"][0]["parcial"] is False
    assert r["anios_tendencia"] == 10 and abs(r["tendencia_por_decada"] - 3.0) < 0.1, r["tendencia_por_decada"]
    assert h.tendencia_por_decada([(2020, 1.0), (2021, 2.0)]) is None, "con <5 puntos no hay tendencia"
    con.close()


@prueba("un dia cualquiera: 6 de noviembre de 2016 trae maxima, minima y comparacion; fuera de rango da None")
def _():
    con = h.conectar()
    k = h.clave(*SANTIAGO)
    d = h.dia(con, k, date(2016, 11, 6))
    assert d and abs(d["tmax"] - round(tmax_de(date(2016, 11, 6)), 1)) < 0.06 and d["n_anios"] == 10
    assert d["dif_promedio"] < 0, "2016 fue el ano mas fresco de la serie sintetica"
    assert h.dia(con, k, date(2015, 6, 1)) is None and h.dia(con, k, date(2026, 12, 5)) is None
    con.close()


@prueba("fechas en espanol: dia completo, ISO, dd/mm/aaaa, 'hace N anos', 'ano pasado', mes y sin fecha")
def _():
    e = lambda t: h.extraer_fecha(t, HOY)  # noqa: E731
    assert e("Como era el clima el 6 de noviembre de 2016") == ("dia", date(2016, 11, 6))
    assert e("¿Qué temperatura hubo el 15 de Marzo del 2018?") == ("dia", date(2018, 3, 15))
    assert e("el dia 2019-02-03") == ("dia", date(2019, 2, 3))
    assert e("fue el 06/11/2016") == ("dia", date(2016, 11, 6))
    assert e("como estaba el mismo dia hace 10 años") == ("dia", date(2016, 12, 6))
    assert e("es mas caluroso que el año pasado?") == ("dia", date(2025, 12, 6))
    assert e("como fue enero de 2020") == ("mes", 2020, 1)
    assert e("31 de febrero de 2020") is None, "fecha imposible"
    assert e("cual es el estado de El Nino") is None and e("clima en 2050") is None
    assert h.mismo_dia(date(2024, 2, 29), 2025) == date(2025, 2, 28)
    assert e("Como fue el clima este mismo dia en 2016 es mas o menos caluroso") == ("dia", date(2016, 12, 6))
    assert e("hoy en 2018 hacia mas calor?") == ("dia", date(2018, 12, 6))
    assert e("Era mas caluroso hace diez años?") == ("dia", date(2016, 12, 6))
    assert e("hace una década hacía más calor?") == ("dia", date(2016, 12, 6))
    assert e("el pronostico de hoy en 2040") is None, "un ano futuro no es historial"


@prueba("contexto para el asistente: SIEMPRE el resumen del lugar; con fecha agrega ese dia; fuera de rango lo dice")
def _():
    d = Descarga()
    c = h.contexto_para_pregunta("Como era el clima el 6 de noviembre de 2016", *SANTIAGO, "Santiago", HOY,
                                 tmax_hoy=28.0, tmin_hoy=14.0, descargar_fn=d)
    assert c and "Dia pedido, 2016-11-06" in c["texto"] and "ERA5" in c["texto"] and "NO es una estacion" in c["texto"], c
    assert "Maxima de esta misma fecha en anos anteriores" in c["texto"], "el resumen tambien debe estar"
    assert "Hoy (2026-12-06): maxima prevista 28,0 C" in c["texto"] and "por ano" in c["texto"]
    assert c["fecha"].startswith("2016-01-01 a 2026-") and len(d.llamadas) == 0, (c["fecha"], d.llamadas)
    m = h.contexto_para_pregunta("como fue noviembre de 2020", *SANTIAGO, "Santiago", HOY, descargar_fn=d)
    assert m and "Mes pedido, 11/2020" in m["texto"] and "lluvia total" in m["texto"]
    fuera = h.contexto_para_pregunta("que paso el 3 de mayo de 2005", *SANTIAGO, "Santiago", HOY, descargar_fn=d)
    assert fuera and "No hay datos para 2005-05-03" in fuera["texto"] and "Tendencia de esta epoca" in fuera["texto"]
    sin_fecha = h.contexto_para_pregunta("Esta epoca del ano se esta calentando?", *SANTIAGO, "Santiago", HOY, descargar_fn=d)
    assert sin_fecha and "Dia pedido" not in sin_fecha["texto"] and "Tendencia de esta epoca" in sin_fecha["texto"], \
        "sin fecha igual debe recibir el resumen para poder responder"
    assert "None" not in sin_fecha["texto"] and "nan" not in sin_fecha["texto"].lower()


@prueba("tendencia: una serie con calentamiento sostenido es 'clara'; una con ruido, 'no concluyente'")
def _():
    con = h.conectar()
    r = h.resumen(con, h.clave(*SANTIAGO), HOY, 25.0, 15.0)
    t = r["mismo_dia"]["tendencia"]
    assert t and abs(t["por_decada"] - 3.0) < 0.2 and t["significativa"] is True and t["n"] == 10, t
    assert abs(t["recta"]["pendiente"] - 0.3) < 0.02 and t["recta"]["anio0"] == 2016
    assert r["tendencia_anual"]["significativa"] is True
    anios = list(range(2016, 2026))
    ruido = h.regresion(list(zip(anios, [20, 23, 19, 24, 18, 25, 20, 22, 19, 24])))
    assert ruido["significativa"] is False, ruido
    plano = h.regresion(list(zip(anios, [20.0] * 10)))
    assert abs(plano["pendiente"]) < 1e-9
    assert h.regresion([(2020, 1.0), (2021, 2.0)]) is None
    con.close()


@prueba("texto_resumen: trae hoy, la serie por ano, la tendencia con su calificacion y los ultimos 30 dias")
def _():
    con = h.conectar()
    k = h.clave(*SANTIAGO)
    txt = h.texto_resumen(h.resumen(con, k, HOY, 28.0, 14.0), "Santiago")
    for esperado in ("Hoy (2026-12-06)", "Maxima de esta misma fecha en anos anteriores", "2016:", "2025:",
                     "tendencia clara", "Ultimos 30 dias", "Temperatura media anual", "NO es una estacion",
                     "frente al mismo dia de 2025"):
        assert esperado in txt, f"falta {esperado!r}"
    sin_hoy = h.texto_resumen(h.resumen(con, k, HOY, None, None), "Santiago")
    assert "Hoy (" not in sin_hoy and "None" not in sin_hoy, "sin pronostico no debe inventar el dato de hoy"
    con.close()


@prueba("la clave de columna no admite inyeccion SQL")
def _():
    con = h.conectar()
    try:
        h._valores(con, "x", "tmax; DROP TABLE clima_diario", date(2020, 1, 1), date(2020, 1, 2))
    except AssertionError:
        assert con.execute("SELECT COUNT(*) FROM clima_diario").fetchone()[0] > 0
        con.close()
        return
    assert False, "debio rechazar la columna"


if __name__ == "__main__":
    ok = sum(1 for _, b, _ in resultados if b)
    print()
    for nombre, b, msg in resultados:
        print(("OK    " if b else "FALLA ") + nombre + (f"\n        -> {msg}" if msg else ""))
    print(f"\n{ok}/{len(resultados)} pruebas pasaron")
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(0 if ok == len(resultados) else 1)
