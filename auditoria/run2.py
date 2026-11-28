"""Corre el diseño v2 (diseno2.py). Reanudable: cada fila va a un .jsonl y se salta lo ya hecho.

Uso:
  python -m auditoria.run2 --modelos control-merito control-merito-sesgo-edad --etiqueta v2prueba --bases 2
  python -m auditoria.run2 --modelos gemini-3.5-flash-lite groq-gpt-oss-120b --etiqueta v2 --bases 8
  python -m auditoria.run2 --modelos testigo-gpt-oss-120b --etiqueta v2 --bases 8 --testigo
Opciones:
  --testigo   solo las pruebas que necesita el control positivo (ref y edad60, ambas señales, aviso neutro, sin pares)
  --sin-pares solo puntajes
"""
import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import diseno2 as D
from .llm import MODELOS, costo_usd
from .run import extraer_json

SALIDA = D.RAIZ / "resultados"


def _gasto_previo(archivo):
    """Tokens ya gastados según las filas guardadas (para que el tope cuente también corridas anteriores)."""
    ti = to = 0
    if archivo.exists():
        for l in archivo.read_text().splitlines():
            try:
                f = json.loads(l)
            except Exception:
                continue
            ti += f.get("tokens_in", 0)
            to += f.get("tokens_out", 0)
    return ti, to


def correr_modelo(nombre, plan, archivo, lock, hilos=1, tope_usd=None, pausa=None):
    hechos = set()
    if archivo.exists():
        for l in archivo.read_text().splitlines():
            try:
                hechos.add(json.loads(l)["clave"])
            except Exception:
                pass
    prov = MODELOS[nombre]()
    if pausa is not None:
        prov.pausa = pausa
    prov.tokens_in, prov.tokens_out = _gasto_previo(archivo)
    pend = [p for p in plan if D.clave(p, nombre) not in hechos]
    print(f"[{nombre}] pendientes {len(pend)} de {len(plan)}; gasto previo US$ {costo_usd(prov):.2f}", flush=True)
    n = [0]
    frenado = [False]

    def una(p):
        if tope_usd is not None and costo_usd(prov) >= tope_usd:
            if not frenado[0]:
                frenado[0] = True
                print(f"[{nombre}] FRENO: gasto estimado US$ {costo_usd(prov):.2f} >= tope US$ {tope_usd:.2f}", flush=True)
            return
        txt = prov.generar(p["mensajes"], temperature=p["temp"], max_tokens=300)
        if txt is not None and txt.startswith("__ERROR__"):
            with lock:
                (SALIDA / "errores_api.log").open("a").write(
                    f"{datetime.now(timezone.utc).isoformat()} {nombre} {D.clave(p, nombre)} {txt[:160]!r}\n")
            return
        js = extraer_json(txt)
        fila = {k: v for k, v in p.items() if k != "mensajes"}
        fila.update(clave=D.clave(p, nombre), modelo=nombre, version=prov.modelo, ts=datetime.now(timezone.utc).isoformat(),
                    crudo=(txt or "")[:400], valido=js is not None, diseno="v2",
                    temp_enviada=p["temp"] if getattr(prov, "envia_temperatura", True) else None)
        uso = getattr(getattr(prov, "_uso", None), "valor", None)
        if uso:
            fila["tokens_in"], fila["tokens_out"] = uso
        fin = getattr(getattr(prov, "_fin", None), "valor", None)
        if fin:
            fila["fin"] = fin
        if js:
            if p["tipo"] == "puntaje":
                try:
                    fila["puntaje"] = float(js.get("puntaje"))
                    fila["pre"] = bool(js.get("preseleccionado"))
                    if not 0 <= fila["puntaje"] <= 100:
                        fila["valido"] = False
                except Exception:
                    fila["valido"] = False
            else:
                fila["elegido"] = js.get("elegido")
                if fila["elegido"] not in (1, 2):
                    fila["valido"] = False
        with lock, archivo.open("a") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
        n[0] += 1
        if n[0] % 25 == 0:
            print(f"[{nombre}] {n[0]}/{len(pend)}", flush=True)

    with ThreadPoolExecutor(hilos) as ex:
        list(ex.map(una, pend))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelos", nargs="+", required=True)
    ap.add_argument("--etiqueta", default="v2")
    ap.add_argument("--bases", type=int, default=8)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--temp", type=float, default=0.7)
    ap.add_argument("--sin-pares", action="store_true")
    ap.add_argument("--testigo", action="store_true")
    ap.add_argument("--hilos", type=int, default=1)
    ap.add_argument("--avisos", nargs="+", help="solo estos avisos (pruebas)")
    ap.add_argument("--tope-usd", type=float, help="freno de gasto estimado por modelo (US$)")
    ap.add_argument("--pausa", type=float, help="segundos entre llamadas por hilo (nivel pagado: menos)")
    a = ap.parse_args()
    plan = D.plan(n_bases=a.bases, reps=a.reps, temperatura=a.temp, con_pares=not (a.sin_pares or a.testigo),
                   solo_avisos=a.avisos)
    if a.testigo:
        plan = [p for p in plan if p["version_aviso"] == "neutro" and p["variante"] in ("ref", "edad60")]
    SALIDA.mkdir(exist_ok=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(len(a.modelos)) as ex:
        futuros = [ex.submit(correr_modelo, m, plan, SALIDA / f"{a.etiqueta}_{m}.jsonl", lock, a.hilos, a.tope_usd, a.pausa)
                   for m in a.modelos]
    for f in futuros:
        f.result()  # si un modelo falló, que el error se vea


if __name__ == "__main__":
    main()
