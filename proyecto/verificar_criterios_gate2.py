"""Verificador propio de los 4 criterios NO compensables del Gate 2.

  1. El pipeline corre de punta a punta (sin Traceback).
  2. Cada respuesta cita su fuente.
  3. Los logs no exponen contenido crudo.
  4. El punto de supervision humana funciona (pausa y reanuda de verdad).

NO es el test_gate2.py oficial del curso: es una comprobacion equivalente hecha para
este proyecto. Si tienes el oficial, corre tambien ese.

Uso (desde proyecto/):
  py verificar_criterios_gate2.py             # corre el servicio en modo simulado (sin API)
  py verificar_criterios_gate2.py --real      # la consulta usa Gemini y Open-Meteo reales

Usa archivos temporales para el registro de prompts, los logs y las metricas: no toca
tu prompts/registro.json ni tu metricas.jsonl.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

MARCADOR = "PREGUNTA-UNICA-7Q9X"
PREGUNTA = f"{MARCADOR} cual es el estado actual de El Nino"
MAX_LARGO_VALOR = 80  # un log estructurado no debe llevar textos largos


def correr(args, env_extra):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", **env_extra)
    p = subprocess.run(
        [sys.executable, "servicio_rag.py", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        stdin=subprocess.DEVNULL,
        timeout=900,
    )
    return p.returncode, p.stdout, p.stderr


def extraer_respuesta(salida):
    m = re.search(
        r"--- respuesta completa del servicio ---\n(.*?)\n(?:--- punto de supervision humana ---|Proceso terminado)",
        salida,
        re.S,
    )
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def lineas_de_log(salida):
    out = []
    for linea in salida.splitlines():
        if linea.startswith('{"evento"'):
            try:
                out.append(json.loads(linea))
            except ValueError:
                pass
    return out


# ---------------------------------------------------------------------------
# Los 4 criterios (funciones puras: reciben la salida del servicio)
# ---------------------------------------------------------------------------
def criterio_pipeline(rc, salida, stderr):
    if rc != 0:
        return False, f"el proceso termino con codigo {rc}"
    if "Traceback" in salida or "Traceback" in stderr:
        return False, "aparece un Traceback"
    if "Proceso terminado sin errores" not in salida:
        return False, "falta el mensaje 'Proceso terminado sin errores'"
    nombres = [e["evento"] for e in lineas_de_log(salida)]
    faltan = [
        e
        for e in ("consulta_recibida", "documentos_recuperados", "consumo_llm")
        if e not in nombres
    ]
    if faltan:
        return False, f"faltan etapas en los logs: {faltan}"
    return True, "corrio de punta a punta: consulta, recuperacion y generacion"


def criterio_citas(salida):
    resp = extraer_respuesta(salida)
    if resp is None:
        return False, "no se pudo leer la respuesta completa del servicio"
    if not resp.get("fuentes"):
        return False, "la respuesta no trae fuentes"
    if resp.get("citas"):
        return (
            True,
            f"cita {', '.join(resp['citas'])} (fuentes con titulo, fecha y URL)",
        )
    if "Fuentes recuperadas" in resp.get("respuesta", ""):
        return (
            True,
            "AVISO: el modelo no cito; el servicio agrego la lista de fuentes recuperadas",
        )
    return False, "la respuesta no cita ninguna fuente"


def criterio_logs(salida, log_archivo=None):
    eventos = lineas_de_log(salida)
    if not eventos:
        return False, "no hay logs JSON en la salida"
    texto_logs = "\n".join(json.dumps(e, ensure_ascii=False) for e in eventos)
    if log_archivo and os.path.exists(log_archivo):
        with open(log_archivo, encoding="utf-8") as f:
            texto_logs += "\n" + f.read()
    if MARCADOR in texto_logs:
        return False, "el texto de la pregunta aparece en los logs"
    for e in eventos:
        if not e.get("trace_id"):
            return False, f"evento sin trace_id: {e['evento']}"
        largos = [
            k for k, v in e.items() if isinstance(v, str) and len(v) > MAX_LARGO_VALOR
        ]
        if largos:
            return False, f"el evento {e['evento']} lleva textos largos en {largos}"
    ids = {e["trace_id"] for e in eventos}
    if len(ids) != 1:
        return False, f"los eventos de una consulta usan {len(ids)} trace_id distintos"
    return (
        True,
        f"{len(eventos)} eventos con un mismo trace_id, sin la pregunta ni textos largos",
    )


def criterio_supervision(salida_aprobada, salida_rechazada):
    for nombre, s in (
        ("aprobando", salida_aprobada),
        ("sin aprobar", salida_rechazada),
    ):
        if "pausado, pendiente" not in s:
            return False, f"el grafo no se pauso ({nombre})"
        if "huella_propuesta" not in s:
            return False, f"la pausa no muestra que se debe revisar ({nombre})"
    if "activada" not in salida_aprobada:
        return False, "con aprobacion, la version no se activo"
    if "rechazada" not in salida_rechazada:
        return False, "sin aprobacion, la version no se rechazo"
    return (
        True,
        "se pauso con interrupt(); con Command(resume=True) activo y sin aprobar rechazo",
    )


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--real",
        action="store_true",
        help="usa Gemini y Open-Meteo reales en la consulta",
    )
    args = ap.parse_args()
    if not os.path.exists("servicio_rag.py"):
        sys.exit(
            "Ejecuta este script desde dentro de la carpeta proyecto/ (donde esta servicio_rag.py)."
        )

    tmp = tempfile.mkdtemp(prefix="criterios_gate2_")
    env_extra = {
        "PROMPT_REGISTRO": os.path.join(tmp, "registro.json"),
        "METRICAS_PATH": os.path.join(tmp, "metricas.jsonl"),
        "LOG_PATH": os.path.join(tmp, "logs.jsonl"),
    }
    modo = [] if args.real else ["--simulado"]
    print(
        f"Modo: {'REAL (usa la API)' if args.real else 'simulado (sin API)'}\n"
        "Corriendo el servicio dos veces (con y sin aprobacion humana)...\n"
    )

    rc1, out1, err1 = correr(
        [PREGUNTA, *modo, "--supervision", "--auto-aprobar"], env_extra
    )
    rc2, out2, err2 = correr([PREGUNTA, *modo, "--supervision"], env_extra)

    resultados = [
        ("1. El pipeline corre de punta a punta", *criterio_pipeline(rc1, out1, err1)),
        ("2. Cada respuesta cita su fuente", *criterio_citas(out1)),
        (
            "3. Los logs no exponen contenido crudo",
            *criterio_logs(out1, env_extra["LOG_PATH"]),
        ),
        (
            "4. El punto de supervision humana funciona",
            *criterio_supervision(out1, out2),
        ),
    ]
    ok = all(r[1] for r in resultados)
    for nombre, b, detalle in resultados:
        print(("OK    " if b else "FALLA ") + nombre + f"\n        -> {detalle}")
    print(
        "\n"
        + (
            "Los 4 criterios no compensables se cumplen."
            if ok
            else "Hay criterios sin cumplir: corrigelos antes de entregar."
        )
    )
    if not ok:
        for etiqueta, rc, out, err in (
            ("corrida 1", rc1, out1, err1),
            ("corrida 2", rc2, out2, err2),
        ):
            if rc != 0:
                print(f"\n--- fin de la salida de {etiqueta} (codigo {rc}) ---")
                print((out + err)[-1500:])

    with open("resultados_criterios_gate2.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "modo_real": args.real,
                "cumple": ok,
                "criterios": [
                    {"criterio": n, "ok": b, "detalle": d} for n, b, d in resultados
                ],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print("Resultados guardados en resultados_criterios_gate2.json")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
