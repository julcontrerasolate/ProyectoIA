"""Verifica el entorno antes de la corrida final (nunca imprime la clave)."""
import os
import sys
from importlib.metadata import PackageNotFoundError, version

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

PAQUETES = ["langchain-core", "langchain-chroma", "langgraph", "python-dotenv", "requests"]
INDICE_DIR = os.getenv("INDICE_DIR", "indice_gate2")
from indexador import carpeta_corpus  # noqa: E402

CORPUS_DIR = carpeta_corpus()

problemas = []
print("Python:", sys.version.split()[0])
if sys.version_info < (3, 10):
    problemas.append("usar Python 3.10 o superior")

for p in PAQUETES:
    try:
        print(f"{p}: {version(p)}")
    except PackageNotFoundError:
        print(f"{p}: NO instalado")
        problemas.append(f"instalar {p}")

if os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY"):
    print("GEMINI_API_KEY: definida")
else:
    print("GEMINI_API_KEY: FALTA (solo podras correr con --simulado)")
    problemas.append("definir GEMINI_API_KEY en el archivo .env para la corrida real")

n_md = len([n for n in os.listdir(CORPUS_DIR) if n.endswith(".md")]) if os.path.isdir(CORPUS_DIR) else 0
print(f"corpus en {CORPUS_DIR}/: {n_md} archivos .md")
if n_md == 0:
    problemas.append(f"copiar los .md del corpus a {CORPUS_DIR}/")

if os.path.isdir(INDICE_DIR) and os.listdir(INDICE_DIR):
    print(f"indice en {INDICE_DIR}/: ok")
else:
    print(f"indice en {INDICE_DIR}/: aun no existe (se crea con: python servicio_rag.py --solo-indexar)")

print()
if problemas:
    print("Pendiente: " + "; ".join(problemas))
    sys.exit(1)
print("Entorno listo para la corrida final")
