"""Precision y exhaustividad de la recuperacion sobre TU corpus (Bloque 27).

Definiciones (documentalas en tu README/entrega):
- Fragmento relevante: viene de una de las fuentes esperadas Y contiene alguna de las
  palabras clave de la pregunta (eval/preguntas.json).
- Precision@k: fragmentos relevantes entre los k recuperados.
- Exhaustividad de fuentes: fuentes esperadas que aparecen entre los fragmentos
  relevantes recuperados / fuentes esperadas.
- Acierto@k: 1 si al menos un fragmento recuperado es relevante.
- Acierto@1: 1 si el PRIMER fragmento recuperado es relevante.
- MRR: 1/posicion del primer fragmento relevante (1 = primero, 0.5 = segundo...).

Nota: con k=4 y una pregunta que tiene un solo fragmento relevante, la precision maxima
posible es 0.25. Por eso conviene leerla junto con acierto@k, acierto@1 y MRR.

IMPORTANTE: con --simulado los embeddings son falsos y las metricas no significan nada
(solo sirven para probar que el script corre). Para el Gate 2 ejecutalo SIN --simulado.

Uso:  python evaluar_recuperacion.py [--k 4] [--simulado]
"""

import argparse
import json
import os

import servicio_rag as s


def es_relevante(doc, esperado):
    if doc.metadata.get("fuente") not in esperado["fuentes"]:
        return False
    texto = doc.page_content.lower()
    return any(k.lower() in texto for k in esperado["palabras_clave"])


def evaluar_pregunta(recuperados, esperado):
    rel = [d for d in recuperados if es_relevante(d, esperado)]
    fuentes_ok = {d.metadata["fuente"] for d in rel}
    rr = next(
        (1 / i for i, d in enumerate(recuperados, 1) if es_relevante(d, esperado)), 0.0
    )
    return {
        "id": esperado["id"],
        "k_recuperados": len(recuperados),
        "relevantes": len(rel),
        "precision": len(rel) / len(recuperados) if recuperados else 0.0,
        "exhaustividad_fuentes": len(fuentes_ok & set(esperado["fuentes"]))
        / len(esperado["fuentes"]),
        "acierto": 1.0 if rel else 0.0,
        "acierto_1": (
            1.0 if recuperados and es_relevante(recuperados[0], esperado) else 0.0
        ),
        "mrr": rr,
    }


def promedio(filas, clave):
    return sum(f[clave] for f in filas) / len(filas) if filas else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=s.K)
    ap.add_argument("--simulado", action="store_true")
    ap.add_argument("--preguntas", default="eval/preguntas.json")
    args = ap.parse_args()
    if args.simulado:
        print(
            "*** MODO SIMULADO: las metricas NO son validas, solo prueban que el script corre. ***"
        )

    vs, estado, _ = s.cargar_indice(args.simulado)
    with open(args.preguntas, encoding="utf-8") as f:
        preguntas = json.load(f)

    filas = []
    retriever = vs.as_retriever(search_kwargs={"k": args.k})
    for p in preguntas:
        filas.append(evaluar_pregunta(retriever.invoke(p["pregunta"]), p))

    print(f"\nindice: {estado} | k={args.k} | preguntas={len(filas)}")
    print(
        f"{'id':<6}{'relevantes':<12}{'precision':<12}{'exhaust. fuentes':<18}{'acierto':<9}{'acierto@1':<11}{'MRR'}"
    )
    for r in filas:
        print(
            f"{r['id']:<6}{r['relevantes']}/{r['k_recuperados']:<10}{r['precision']:<12.2f}"
            f"{r['exhaustividad_fuentes']:<18.2f}{r['acierto']:<9.0f}{r['acierto_1']:<11.0f}{r['mrr']:.2f}"
        )
    resumen = {
        "k": args.k,
        "simulado": args.simulado,
        "precision_media": promedio(filas, "precision"),
        "exhaustividad_fuentes_media": promedio(filas, "exhaustividad_fuentes"),
        "acierto_medio": promedio(filas, "acierto"),
        "acierto_1_medio": promedio(filas, "acierto_1"),
        "mrr_medio": promedio(filas, "mrr"),
    }
    print(f"\nPrecision@{args.k} media:          {resumen['precision_media']:.2f}")
    print(
        f"Exhaustividad de fuentes media: {resumen['exhaustividad_fuentes_media']:.2f}"
    )
    print(f"Acierto@{args.k} medio:            {resumen['acierto_medio']:.2f}")
    print(f"Acierto@1 medio:            {resumen['acierto_1_medio']:.2f}")
    print(f"MRR medio:                  {resumen['mrr_medio']:.2f}")

    os.makedirs("eval", exist_ok=True)
    with open("eval/resultados.json", "w", encoding="utf-8") as f:
        json.dump(
            {"resumen": resumen, "preguntas": filas}, f, ensure_ascii=False, indent=2
        )
    print("Resultados guardados en eval/resultados.json")


if __name__ == "__main__":
    main()
