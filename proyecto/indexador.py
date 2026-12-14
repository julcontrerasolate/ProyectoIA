"""Indexacion del corpus (Bloques 25 y 27 del Gate 2).

- Lee los .md de corpus/ (con cabecera de metadatos) y los trocea por parrafos.
- Cada fragmento conserva fuente, titulo, institucion, fecha, url, seccion y pagina,
  para poder citar "IPCC, 2021, p. 12".
- Actualizacion incremental: un manifiesto guarda el hash de cada archivo. Solo se
  reindexa lo nuevo o modificado, y se borra lo que ya no existe. No se reconstruye todo.
"""
import hashlib
import json
import os
import re

try:  # el .env debe cargarse antes de leer CORPUS_DIR
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

try:
    from langchain_core.documents import Document
except ImportError:  # permite probar la logica sin langchain
    class Document:  # pragma: no cover
        def __init__(self, page_content, metadata=None):
            self.page_content = page_content
            self.metadata = metadata or {}



def carpeta_corpus():
    """CORPUS_DIR si esta definida; si no, 'fuentes' o 'corpus' (la que exista)."""
    if os.getenv("CORPUS_DIR"):
        return os.getenv("CORPUS_DIR")
    for candidata in ("fuentes", "corpus"):
        if os.path.isdir(candidata):
            return candidata
    return "fuentes"


CORPUS_DIR = carpeta_corpus()
MAX_CHARS = 1200
MIN_CHARS = 40

RX_MARCADOR = re.compile(r"<!--\s*pagina\s+(\d+)\s*-->")
RX_FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)


# ---------------------------------------------------------------------------
# Lectura y troceo
# ---------------------------------------------------------------------------
def leer_documento(ruta):
    """Devuelve (metadatos, cuerpo) de un .md con cabecera tipo YAML simple."""
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    meta = {}
    m = RX_FRONT.match(texto)
    if m:
        for linea in m.group(1).splitlines():
            if ":" in linea:
                k, v = linea.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        texto = texto[m.end():]
    return meta, texto


def _partir_largo(bloque, max_chars):
    """Parte un parrafo muy largo por oraciones, sin romper tablas."""
    if len(bloque) <= max_chars * 2 or bloque.lstrip().startswith("|"):
        return [bloque]
    piezas, actual = [], ""
    for frase in re.split(r"(?<=[.;:])\s+", bloque):
        if actual and len(actual) + len(frase) + 1 > max_chars:
            piezas.append(actual)
            actual = frase
        else:
            actual = f"{actual} {frase}".strip()
    if actual:
        piezas.append(actual)
    return piezas


def trocear(cuerpo, meta, fuente, max_chars=MAX_CHARS):
    """Devuelve una lista de {id, texto, metadata} listos para indexar."""
    titulo = meta.get("titulo", fuente)
    base = {
        "fuente": fuente,
        "titulo": titulo,
        "institucion": meta.get("institucion", ""),
        "tipo": meta.get("tipo", ""),
        "fecha": meta.get("fecha_publicacion") or meta.get("ultima_actualizacion", ""),
        "url": meta.get("url", ""),
        "idioma": meta.get("idioma", ""),
    }
    chunks, actual, largo = [], [], 0
    estado = {"seccion": titulo, "pagina": "", "sec_chunk": titulo, "pag_chunk": ""}

    def cerrar():
        nonlocal actual, largo
        texto = "\n\n".join(actual).strip()
        if len(texto) >= MIN_CHARS:
            n = len(chunks)
            sec = estado["sec_chunk"]
            sec = sec if len(sec) <= 110 else sec[:107] + "..."  # encabezado corto
            md = dict(base, seccion=sec, pagina=estado["pag_chunk"], chunk=n)
            chunks.append({
                "id": f"{fuente}::{n:04d}",
                "texto": f"{titulo} | {sec}\n\n{texto}",
                "metadata": md,
            })
        actual, largo = [], 0

    for bloque in re.split(r"\n\s*\n", cuerpo):
        b = bloque.strip()
        if not b:
            continue
        paginas = RX_MARCADOR.findall(b)
        limpio = re.sub(r"[ \t]{2,}", " ", RX_MARCADOR.sub("", b)).strip()
        if not limpio:                      # bloque que solo era un marcador de pagina
            estado["pagina"] = paginas[-1]
            continue
        pag_inicio = paginas[0] if (paginas and b.startswith("<!--")) else estado["pagina"]
        if paginas:
            estado["pagina"] = paginas[-1]

        if limpio.startswith("# "):         # titulo general: ya esta en metadata
            continue
        if limpio.startswith("## "):
            cerrar()
            estado["seccion"] = limpio.lstrip("# ").strip()
        elif limpio.startswith("### "):
            estado["seccion"] = limpio.lstrip("# ").strip()

        for pieza in _partir_largo(limpio, max_chars):
            if actual and largo + len(pieza) > max_chars:
                cerrar()
            if not actual:
                estado["sec_chunk"], estado["pag_chunk"] = estado["seccion"], pag_inicio
            actual.append(pieza)
            largo += len(pieza)
    cerrar()
    return chunks


# ---------------------------------------------------------------------------
# Manifiesto e indexacion incremental
# ---------------------------------------------------------------------------
def hash_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def cargar_manifest(ruta):
    if os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                m = json.load(f)
            m.setdefault("archivos", {})
            return m
        except (ValueError, OSError):
            pass
    return {"embedding": None, "archivos": {}}


def guardar_manifest(ruta, manifest):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def _borrar_fuente(vectorstore, fuente):
    ids = vectorstore.get(where={"fuente": fuente})["ids"]
    if ids:
        vectorstore.delete(ids=ids)
    return len(ids)


LOTE_INDEXADO = 20  # fragmentos por llamada: si falla un lote, lo anterior queda guardado


def sincronizar_indice(vectorstore, corpus_dir, manifest_path, embedding_id):
    """Pone el indice al dia con corpus_dir. Devuelve un resumen de cambios.

    Es reanudable: si se interrumpe a mitad de un archivo (por ejemplo, por un limite de
    uso de la API), la siguiente corrida continua con los fragmentos que faltan sin
    repetir los que ya estan indexados.
    """
    if not os.path.isdir(corpus_dir):
        raise RuntimeError(f"No existe la carpeta del corpus: {corpus_dir}/")
    archivos = sorted(n for n in os.listdir(corpus_dir) if n.endswith(".md"))
    if not archivos:
        raise RuntimeError(f"No hay documentos .md en {corpus_dir}/")

    manifest = cargar_manifest(manifest_path)
    manifest["embedding"] = embedding_id
    parciales = manifest.setdefault("parciales", {})   # {archivo: hash que se estaba indexando}
    resumen = {"nuevos": [], "actualizados": [], "sin_cambios": [], "eliminados": []}

    for nombre in archivos:
        ruta = os.path.join(corpus_dir, nombre)
        h = hash_archivo(ruta)
        previo = manifest["archivos"].get(nombre)
        if previo and previo["hash"] == h:
            resumen["sin_cambios"].append(nombre)
            continue

        meta, cuerpo = leer_documento(ruta)
        chunks = trocear(cuerpo, meta, nombre)
        ya_indexados = set()
        if parciales.get(nombre) == h:      # reanudar: mismo archivo, quedo a medias
            ya_indexados = set(vectorstore.get(where={"fuente": nombre})["ids"])
        else:                               # nuevo o cambiado: se parte de cero
            _borrar_fuente(vectorstore, nombre)
        parciales[nombre] = h
        guardar_manifest(manifest_path, manifest)

        pendientes = [c for c in chunks if c["id"] not in ya_indexados]
        if ya_indexados:
            print(f"  {nombre}: reanudando ({len(ya_indexados)} ya indexados, {len(pendientes)} pendientes)")
        for i in range(0, len(pendientes), LOTE_INDEXADO):
            lote = pendientes[i:i + LOTE_INDEXADO]
            vectorstore.add_documents(
                [Document(page_content=c["texto"], metadata=c["metadata"]) for c in lote],
                ids=[c["id"] for c in lote])

        manifest["archivos"][nombre] = {"hash": h, "chunks": len(chunks)}
        parciales.pop(nombre, None)
        guardar_manifest(manifest_path, manifest)
        resumen["actualizados" if previo else "nuevos"].append(nombre)

    for nombre in list(manifest["archivos"]):
        if nombre not in archivos:
            _borrar_fuente(vectorstore, nombre)
            del manifest["archivos"][nombre]
            parciales.pop(nombre, None)
            resumen["eliminados"].append(nombre)

    guardar_manifest(manifest_path, manifest)
    return resumen
