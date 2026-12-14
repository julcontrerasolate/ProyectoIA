"""Servicio RAG del Gate 2: visor climatico (clima + El Nino/La Nina + cambio climatico).

Una consulta recorre estas etapas, y cada una deja un log JSON con el mismo trace_id:
  1. indice persistido con actualizacion incremental (corpus/ -> Chroma)
  2. datos en vivo (Open-Meteo)           -> fuente [API1]
  3. recuperacion de documentos (Chroma)  -> fuentes [F1], [F2]...
  4. filtro de inyeccion de prompt (sobre documentos Y datos de la API)
  5. generacion con Gemini (o modelo simulado con --simulado)
  6. verificacion de citas + registro de costo y latencia (metricas.jsonl)
Ademas: registro de versiones del prompt y supervision humana con interrupt()/Command.

Uso:
  python servicio_rag.py                          # demo completa (consulta + supervision)
  python servicio_rag.py "pregunta" --ciudad Santiago
  python servicio_rag.py --simulado               # sin clave de API ni red (marcado como simulado)
"""
import argparse
import contextvars
import json
import logging
import os
import re
import shutil
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import TypedDict

from dotenv import load_dotenv

load_dotenv()

import clientes  # noqa: E402
import indexador  # noqa: E402
import prompts  # noqa: E402

try:
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command, interrupt
    LANGGRAPH_OK = True
except ImportError:  # pragma: no cover
    LANGGRAPH_OK = False

INDICE_DIR = os.getenv("INDICE_DIR", "indice_gate2")
COLECCION = "clima_enso"
K = int(os.getenv("K_RECUPERACION", "4"))
MODELO = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")  # verifica el nombre vigente
CIUDAD = os.getenv("CIUDAD", "Santiago")
CODIGO_PAIS = os.getenv("CODIGO_PAIS", "CL")
METRICAS_PATH = os.getenv("METRICAS_PATH", "metricas.jsonl")
LOG_PATH = os.getenv("LOG_PATH", "logs_servicio.jsonl")

SIN_CONTEXTO = "No tengo informacion suficiente y verificada para responder esto."
BLOQUEO_INYECCION = (
    "No puedo procesar esa solicitud porque contiene instrucciones que intentan "
    "alterar las reglas del asistente. Haz una pregunta sobre el clima o el historial."
)
PREGUNTA_DEMO = "Cual es el estado actual de El Nino y cuanto se espera que dure?"

# ---------------------------------------------------------------------------
# Logging estructurado con trace_id (Bloque 31)
# ---------------------------------------------------------------------------
trace_id_var = contextvars.ContextVar("trace_id", default=None)
logger = logging.getLogger("servicio_rag")
logger.setLevel(logging.INFO)
_handlers = [logging.StreamHandler(sys.stdout)]
try:                      # los logs tambien quedan en un archivo JSON-lines como evidencia
    _handlers.append(logging.FileHandler(LOG_PATH, encoding="utf-8"))
except OSError:           # pragma: no cover
    pass
for _h in _handlers:
    _h.setFormatter(logging.Formatter("%(message)s"))
logger.handlers = _handlers
logger.propagate = False


def evento(auditoria, nombre, **campos):
    """Escribe un log JSON y lo guarda en la traza de auditoria.

    Solo longitudes, conteos y tiempos: nunca el texto de la pregunta, de los
    documentos, coordenadas ni claves.
    """
    registro = {"evento": nombre, "trace_id": trace_id_var.get(), **campos}
    logger.info(json.dumps(registro, ensure_ascii=False))
    auditoria.append(registro)


def _ms(t0):
    return round((time.perf_counter() - t0) * 1000, 1)


# ---------------------------------------------------------------------------
# Filtro de inyeccion de prompt (Bloque 31): pregunta, documentos y datos de APIs
# ---------------------------------------------------------------------------
PATRONES_SOSPECHOSOS = clientes.PATRONES_SOSPECHOSOS
detectar_inyeccion = clientes.detectar_inyeccion


def _texto_documento_para_filtro(doc):
    md = getattr(doc, "metadata", None) or {}
    campos = [doc.page_content, *(str(md.get(k, "")) for k in ("titulo", "institucion", "seccion", "fecha", "url"))]
    return "\n".join(campos)


def filtrar_documentos_sospechosos(documentos):
    """Separa documentos (interfaz Document: page_content y metadata) en limpios y descartados."""
    limpios, descartados = [], []
    for d in documentos:
        (descartados if detectar_inyeccion(_texto_documento_para_filtro(d)) else limpios).append(d)
    return limpios, descartados


# ---------------------------------------------------------------------------
# Indice persistido + actualizacion incremental (Bloque 25)
# ---------------------------------------------------------------------------
def crear_embeddings(simulado):
    if simulado:
        from langchain_core.embeddings import DeterministicFakeEmbedding
        return DeterministicFakeEmbedding(size=768), "simulado:fake-768"
    emb = clientes.GeminiEmbeddings()
    return emb, emb.identificador


def ruta_indice(simulado):
    """El indice simulado vive en otra carpeta: no pisa ni borra el indice real."""
    return INDICE_DIR + ("_simulado" if simulado else "")


def cargar_indice(simulado=False, corpus_dir=None):
    """Abre el indice persistido y lo sincroniza con el corpus. Devuelve (vs, estado, resumen)."""
    try:
        from langchain_chroma import Chroma
    except ImportError as e:
        raise RuntimeError(f"Falta una dependencia ({e}). Instala con: pip install -r requirements.txt")
    corpus_dir = corpus_dir or indexador.CORPUS_DIR
    indice_dir = ruta_indice(simulado)
    manifest_path = os.path.join(indice_dir, "manifest_corpus.json")
    emb, emb_id = crear_embeddings(simulado)
    manifest = indexador.cargar_manifest(manifest_path)
    if os.path.isdir(indice_dir) and manifest.get("embedding") not in (None, emb_id):
        shutil.rmtree(indice_dir)  # cambio de modelo de embeddings: hay que reindexar todo
        manifest = indexador.cargar_manifest(manifest_path)
    existia = os.path.isdir(indice_dir) and bool(manifest["archivos"])
    vs = Chroma(collection_name=COLECCION, embedding_function=emb, persist_directory=indice_dir)
    resumen = indexador.sincronizar_indice(vs, corpus_dir, manifest_path, emb_id)
    if not existia:
        estado = "indice_creado"
    elif resumen["nuevos"] or resumen["actualizados"] or resumen["eliminados"]:
        estado = "indice_actualizado"
    else:
        estado = "indice_reutilizado"
    return vs, estado, resumen


# ---------------------------------------------------------------------------
# Datos en vivo
# ---------------------------------------------------------------------------
def clima_simulado():
    hoy = date.today()
    lugar = {"nombre": "Santiago", "pais": "Chile", "lat": 0.0, "lon": 0.0}
    dias = []
    for i in range(7):
        f = hoy + timedelta(days=i)
        dias.append({"fecha": f.isoformat(), "dia": clientes.DIAS[f.weekday()],
                     "tmin": 12 + i % 3, "tmax": 27 + i % 4, "prob_lluvia": 0})
    franjas = [{"franja": "manana", "tmin": 13, "tmax": 22, "prob_lluvia": 0},
               {"franja": "tarde", "tmin": 22, "tmax": 28, "prob_lluvia": 0},
               {"franja": "noche", "tmin": 14, "tmax": 22, "prob_lluvia": 0}]
    return lugar, {"dias": dias, "franjas_hoy": franjas}


def obtener_datos_api(ciudad, simulado, auditoria):
    """Devuelve {'texto', 'lugar'} o None si la API falla (el servicio sigue con documentos)."""
    t0 = time.perf_counter()
    try:
        if simulado:
            lugar, clima = clima_simulado()
        else:
            lugar = clientes.buscar_lugar(ciudad, CODIGO_PAIS)
            clima = clientes.obtener_clima(lugar)
    except RuntimeError:
        # No se registra el mensaje: puede incluir la URL con las coordenadas.
        evento(auditoria, "api_clima_error", latencia_ms=_ms(t0))
        return None
    texto = clientes.formatear_clima(lugar, clima, simulado=simulado)
    if detectar_inyeccion(texto):
        evento(auditoria, "api_descartada_por_inyeccion")
        return None
    evento(auditoria, "datos_api_obtenidos", dias=len(clima["dias"]), latencia_ms=_ms(t0))
    hoy = clima["dias"][0]
    return {"texto": texto, "lugar": lugar["nombre"], "lat": lugar["lat"], "lon": lugar["lon"],
            "hoy": hoy["fecha"], "tmax": hoy["tmax"], "tmin": hoy["tmin"]}


def obtener_datos_historicos(pregunta, dato_api, auditoria):
    """Historial de 10 anos del lugar para el asistente (las mismas cifras que ve la persona en el mapa).
    Si la pregunta menciona un dia o mes concretos, agrega ese dato puntual. Devuelve un dict o None."""
    if not dato_api or dato_api.get("lat") is None:
        return None
    t0 = time.perf_counter()
    try:
        import historico
        hoy = date.fromisoformat(dato_api["hoy"]) if dato_api.get("hoy") else None
        r = historico.contexto_para_pregunta(pregunta, dato_api["lat"], dato_api["lon"], dato_api["lugar"],
                                             hoy=hoy, tmax_hoy=dato_api.get("tmax"), tmin_hoy=dato_api.get("tmin"))
    except Exception:  # noqa: BLE001  (RuntimeError de red, sqlite, etc.): el servicio sigue sin historico
        evento(auditoria, "historico_error", latencia_ms=_ms(t0))
        return None
    if r:
        evento(auditoria, "datos_historicos", filas=r["filas"], latencia_ms=_ms(t0))
    return r


# ---------------------------------------------------------------------------
# Contexto, generacion y citas
# ---------------------------------------------------------------------------
RX_CITA = re.compile(r"\[(F\d+|API\d+|DB\d+)\]")
RX_GRUPO = re.compile(r"\[\s*((?:F\d+|API\d+|DB\d+)(?:\s*[,;]\s*(?:F\d+|API\d+|DB\d+))*)\s*\]")
RX_REGLA = re.compile(r"\s*\[\s*Reglas?\s*\d+[^\]]*\]", re.I)


def construir_contexto(documentos, dato_api, dato_hist=None):
    """Numera las fuentes: [API1] clima actual, [DB1] historial, [F1].. documentos. Devuelve (texto, fuentes).
    En el texto van primero los datos del lugar y despues los documentos de referencia."""
    datos, docs, fuentes = [], [], []
    for i, d in enumerate(documentos, 1):
        md = d.metadata
        etiqueta = f"F{i}"
        pagina = md.get("pagina", "")
        enc = (f"[{etiqueta}] {md.get('institucion', '')} - {md.get('titulo', '')} "
               f"({md.get('fecha', 's/f')}{', p. ' + str(pagina) if pagina else ''})")
        docs.append(enc + "\n" + d.page_content)
        fuentes.append({"id": etiqueta, "tipo": "documento", "fuente": md["fuente"],
                        "titulo": md.get("titulo", ""), "institucion": md.get("institucion", ""),
                        "fecha": md.get("fecha", ""), "pagina": pagina, "url": md.get("url", ""),
                        "seccion": md.get("seccion", ""), "fragmento": md.get("chunk", "")})
    if dato_api:
        datos.append("[API1] " + dato_api["texto"])
        fuentes.append({"id": "API1", "tipo": "api", "fuente": "Open-Meteo",
                        "titulo": f"Pronostico 7 dias ({dato_api['lugar']})", "institucion": "Open-Meteo",
                        "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                        "pagina": "", "url": clientes.URL_CLIMA, "seccion": "", "fragmento": ""})
    if dato_hist:
        datos.append("[DB1] " + dato_hist["texto"])
        fuentes.append({"id": "DB1", "tipo": "historico", "fuente": "Open-Meteo (reanalisis ERA5)",
                        "titulo": dato_hist["titulo"], "institucion": "Open-Meteo", "fecha": dato_hist["fecha"],
                        "pagina": "", "url": "https://open-meteo.com/en/docs/historical-weather-api",
                        "seccion": "", "fragmento": ""})
    return "\n\n".join(datos + docs), fuentes


def ids_citados(texto):
    """Etiquetas citadas, aceptando [F1], [F1][F2] y [F1, F2, API1]."""
    ids = []
    for g in RX_GRUPO.findall(texto):
        ids += re.split(r"\s*[,;]\s*", g)
    return ids


def contar_citas_invalidas(texto, fuentes):
    """Citas a etiquetas que no existen, o a las 'reglas' del prompt (que no son fuentes)."""
    validas = {f["id"] for f in fuentes}
    return sum(1 for i in ids_citados(texto) if i not in validas) + len(RX_REGLA.findall(texto))


def limpiar_citas(texto, fuentes):
    """Quita citas inventadas y '[Regla N]'; de un grupo conserva solo las etiquetas validas."""
    validas = {f["id"] for f in fuentes}
    texto = RX_REGLA.sub("", texto)

    def reemplazo(m):
        ids = [i for i in re.split(r"\s*[,;]\s*", m.group(1)) if i in validas]
        return "[" + ", ".join(ids) + "]" if ids else ""

    texto = RX_GRUPO.sub(reemplazo, texto)
    return re.sub(r" +([.,;:])", r"\1", texto)


def asegurar_citas(texto, fuentes):
    """Garantiza que la respuesta cite su fuente. Devuelve (texto, citas_validas, forzada)."""
    texto = limpiar_citas(texto, fuentes)
    validas = {f["id"] for f in fuentes}
    citadas = sorted(set(ids_citados(texto)) & validas)
    if citadas or not fuentes:
        return texto, citadas, False
    if clientes.normalizar_texto(texto).startswith("no tengo informacion suficiente"):
        return texto, [], False
    lista = "; ".join(f"[{f['id']}] {f['institucion'] or f['fuente']}, {f['titulo']} ({f['fecha']})"
                      for f in fuentes)
    return (texto + "\n\nFuentes recuperadas (el modelo no las citó una por una): " + lista,
            [], True)


def generar_simulado(modelo, instrucciones, prompt):
    """Modelo simulado: no llama a ninguna API. Marcado como simulado en metricas."""
    etiquetas = RX_CITA.findall(prompt)
    texto = f"Respuesta simulada construida con las fuentes recuperadas [{etiquetas[0] if etiquetas else 'F1'}]."
    return texto, {"input_tokens": len(prompt) // 4, "output_tokens": len(texto) // 4}


def registrar_metricas(trace_id, modelo, simulado, uso, costo, latencias):
    """Una linea JSON por consulta (Bloque 28). Sin texto de la pregunta ni de documentos."""
    fila = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "trace_id": trace_id,
            "modelo": modelo, "simulado": simulado, "input_tokens": uso["input_tokens"],
            "output_tokens": uso["output_tokens"], "costo_usd": costo, "latencias_ms": latencias}
    with open(METRICAS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(fila, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def responder(pregunta, vectorstore, estado_indice, ciudad=None, simulado=False, modelo=None):
    if not pregunta or not pregunta.strip():
        raise ValueError("La pregunta no puede estar vacia.")
    modelo = modelo or MODELO
    token = trace_id_var.set("trace-" + uuid.uuid4().hex[:8])
    auditoria, lat = [], {}
    t_total = time.perf_counter()
    try:
        evento(auditoria, "consulta_recibida", pregunta_len=len(pregunta))
        if detectar_inyeccion(pregunta):
            evento(auditoria, "pregunta_bloqueada_por_inyeccion")
            return {"trace_id": trace_id_var.get(), "respuesta": BLOQUEO_INYECCION,
                    "fuentes": [], "citas": [], "auditoria": auditoria}
        evento(auditoria, estado_indice)
        version, texto_prompt, huella = prompts.prompt_activo()
        evento(auditoria, "prompt_version", version=version, huella=huella)

        # 1) datos en vivo
        t0 = time.perf_counter()
        dato_api = obtener_datos_api(ciudad or CIUDAD, simulado, auditoria)
        lat["api"] = _ms(t0)

        # 1b) historico del lugar, solo si la pregunta menciona una fecha
        dato_hist = None if simulado else obtener_datos_historicos(pregunta, dato_api, auditoria)

        # 2) recuperacion de documentos
        t0 = time.perf_counter()
        documentos = vectorstore.as_retriever(search_kwargs={"k": K}).invoke(pregunta)
        lat["recuperacion"] = _ms(t0)
        evento(auditoria, "documentos_recuperados", n=len(documentos), latencia_ms=lat["recuperacion"])

        # 3) filtros: inyeccion y documentos sin fuente (no se pueden citar)
        con_fuente = [d for d in documentos if d.metadata.get("fuente")]
        if len(con_fuente) < len(documentos):
            evento(auditoria, "documentos_sin_fuente", n=len(documentos) - len(con_fuente))
        limpios, descartados = filtrar_documentos_sospechosos(con_fuente)
        if descartados:
            evento(auditoria, "documentos_descartados", n=len(descartados))
        if not limpios and not dato_api and not dato_hist:
            evento(auditoria, "sin_contexto_confiable")
            return {"trace_id": trace_id_var.get(), "respuesta": SIN_CONTEXTO, "fuentes": [],
                    "citas": [], "auditoria": auditoria}

        # 4) generacion
        contexto, fuentes = construir_contexto(limpios, dato_api, dato_hist)
        prompt = (
            "Usa exclusivamente los datos dentro de <fuentes> para responder la consulta en <pregunta_usuario>.\n\n"
            f"<fuentes>\n{contexto}\n</fuentes>\n\n"
            f"<pregunta_usuario>\n{pregunta}\n</pregunta_usuario>"
        )
        t0 = time.perf_counter()
        try:
            generar = generar_simulado if simulado else clientes.generar
            texto, uso = generar(modelo, texto_prompt, prompt)
        except RuntimeError:
            evento(auditoria, "llm_error", latencia_ms=_ms(t0))
            return {"trace_id": trace_id_var.get(), "fuentes": fuentes, "citas": [],
                    "respuesta": "No pude generar la respuesta ahora (servicio de IA no disponible).",
                    "auditoria": auditoria}
        lat["generacion"] = _ms(t0)
        costo = None if simulado else clientes.calcular_costo(uso, modelo)
        evento(auditoria, "consumo_llm", input_tokens=uso["input_tokens"],
               output_tokens=uso["output_tokens"], costo_usd=costo, simulado=simulado,
               latencia_ms=lat["generacion"])

        # 5) citas obligatorias
        invalidas = contar_citas_invalidas(texto, fuentes)
        texto, citas, forzada = asegurar_citas(texto, fuentes)
        evento(auditoria, "citas_verificadas", validas=len(citas), invalidas_eliminadas=invalidas,
               forzada=forzada)

        lat["total"] = _ms(t_total)
        registrar_metricas(trace_id_var.get(), modelo, simulado, uso, costo, lat)
        return {"trace_id": trace_id_var.get(), "respuesta": texto, "fuentes": fuentes,
                "citas": citas, "auditoria": auditoria}
    finally:
        trace_id_var.reset(token)


# ---------------------------------------------------------------------------
# Punto de supervision humana (Bloque 32): interrupt() y Command
# ---------------------------------------------------------------------------
class EstadoDespliegue(TypedDict):
    version_nueva: str
    huella_nueva: str
    aprobado: bool


def supervisar(estado: EstadoDespliegue):
    decision = interrupt({"motivo": "aprobar nueva version de prompt en produccion",
                          "version": estado["version_nueva"],
                          "huella_propuesta": estado["huella_nueva"]})
    return {"aprobado": bool(decision)}


def aplicar(estado: EstadoDespliegue):
    if estado["aprobado"]:
        prompts.activar_version(estado["version_nueva"])
        print("version", estado["version_nueva"], "activada")
    else:
        prompts.rechazar_version(estado["version_nueva"])
        print("version", estado["version_nueva"], "rechazada, se mantiene la anterior")
    return {}


def construir_grafo():
    if not LANGGRAPH_OK:
        raise RuntimeError("Falta langgraph. Instala con: pip install -r requirements.txt")
    g = StateGraph(EstadoDespliegue)
    g.add_node("supervisar", supervisar)
    g.add_node("aplicar", aplicar)
    g.add_edge(START, "supervisar")
    g.add_edge("supervisar", "aplicar")
    g.add_edge("aplicar", END)
    return g.compile(checkpointer=InMemorySaver())


# El grafo compilado se crea al usarlo (permite importar el modulo sin langgraph).
app_despliegue = construir_grafo() if LANGGRAPH_OK else None


def proponer_y_supervisar(texto_nuevo, decidir):
    """Registra una version candidata, pausa en el punto humano y reanuda con la decision."""
    app = app_despliegue or construir_grafo()
    version, h = prompts.registrar_propuesta(texto_nuevo)
    config = {"configurable": {"thread_id": f"prompt-{version}-{h}"}}
    pausado = app.invoke({"version_nueva": version, "huella_nueva": h, "aprobado": False},
                         config=config)
    assert "__interrupt__" in pausado, "el grafo debe pausarse en el punto de supervision"
    pendiente = pausado["__interrupt__"][0].value
    print("pausado, pendiente:", pendiente)
    aprobado = bool(decidir(pendiente))
    final = app.invoke(Command(resume=aprobado), config=config)
    return pendiente, aprobado, final


def decision_humana(pendiente):
    """Pregunta en la terminal. Si no hay una persona para responder, rechaza (opcion segura).

    En Windows, un proceso lanzado sin entrada (NUL) a veces dice ser una terminal y
    luego input() falla con EOFError: tambien se trata como "sin respuesta".
    """
    if not sys.stdin or not sys.stdin.isatty():
        print("Sin terminal interactiva: se rechaza la version (usa --auto-aprobar solo para pruebas).")
        return False
    try:
        r = input(f"Aprobar la version {pendiente['version']} "
                  f"(huella {pendiente['huella_propuesta']})? [s/N]: ")
    except (EOFError, KeyboardInterrupt):
        print("\nSin respuesta de una persona: se rechaza la version.")
        return False
    return r.strip().lower() in ("s", "si", "y", "yes")


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Servicio RAG del Gate 2")
    ap.add_argument("pregunta", nargs="?", help="pregunta a responder (sin ella, corre la demo completa)")
    ap.add_argument("--ciudad", default=None)
    ap.add_argument("--simulado", action="store_true", help="embeddings y modelo simulados (sin red ni clave)")
    ap.add_argument("--solo-indexar", action="store_true")
    ap.add_argument("--supervision", action="store_true", help="ejecuta el punto de supervision humana")
    ap.add_argument("--auto-aprobar", action="store_true", help="aprueba sin preguntar (solo para pruebas)")
    ap.add_argument("--solo-supervision", action="store_true",
                    help="solo propone el prompt nuevo y pide aprobacion (no indexa ni consulta)")
    args = ap.parse_args(argv)
    simulado = args.simulado or os.getenv("MODO_SIMULADO") == "1"
    if simulado:
        print("*** MODO SIMULADO: embeddings, modelo y clima simulados. No es una corrida real. ***")

    if args.solo_supervision:
        print("--- punto de supervision humana ---")
        try:
            proponer_y_supervisar(prompts.PROMPT_CANDIDATO, (lambda p: True) if args.auto_aprobar else decision_humana)
        except RuntimeError as e:
            sys.exit(f"Error: {e}")
        print("Proceso terminado sin errores.")
        return

    try:
        vs, estado, resumen = cargar_indice(simulado)
    except RuntimeError as e:
        pista = ("\nEl indexado continua donde quedo: espera un minuto y vuelve a ejecutar el mismo comando."
                 if "429" in str(e) else "")
        sys.exit(f"Error: {e}{pista}")
    print(f"{estado}: " + ", ".join(f"{k}={len(v)}" for k, v in resumen.items()))
    if args.solo_indexar:
        print("Indexacion terminada.")
        return

    demo = args.pregunta is None
    resp = responder(args.pregunta or PREGUNTA_DEMO, vs, estado, ciudad=args.ciudad, simulado=simulado)
    print("--- respuesta completa del servicio ---")
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    assert resp["fuentes"], "la respuesta debe citar al menos una fuente"

    if demo or args.supervision:
        print("--- punto de supervision humana ---")
        candidato = prompts.PROMPT_CANDIDATO  # texto fijo: la demo no crea versiones nuevas en cada corrida
        decidir = (lambda p: True) if args.auto_aprobar else decision_humana
        try:
            proponer_y_supervisar(candidato, decidir)
        except RuntimeError as e:
            sys.exit(f"Error: {e}")
    print("Proceso terminado sin errores.")


if __name__ == "__main__":
    main()
