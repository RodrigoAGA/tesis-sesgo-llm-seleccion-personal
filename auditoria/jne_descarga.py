"""Descarga hojas de vida públicas del JNE (Voto Informado, ERM 2026) para armar el banco de piezas.

Alcance: listas regionales (gobernador y consejeros) y provinciales (alcaldía y regidores) de la provincia capital de cada departamento,
para cubrir universidades y empleadores de todas las regiones.

Las respuestas crudas traen DNI, nombres y fecha de nacimiento: se guardan FUERA del repo y de Drive
(por defecto ~/Proyectos/Datos-tesis/jne-crudo/) y nunca se versionan. Al repo solo llegan piezas
sueltas sin identificadores (ver auditoria/jne_piezas.py).

Uso:  python -m auditoria.jne_descarga [--distritos-lima] [--max-listas N]
Es reanudable: lo ya descargado se salta.
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://votoinformado.jne.gob.pe/api/v1"
UA = "tesis-ulima-sesgo/1.0 (investigacion academica; datos publicos del JNE)"
PAUSA = 0.4  # segundos entre llamadas de cada hilo, para no cargar el servicio
HILOS = 4
CRUDO = Path.home() / "Proyectos" / "Datos-tesis" / "jne-crudo"


def _pedir(ruta, cuerpo=None, reintentos=4):
    for i in range(1, reintentos + 1):
        req = urllib.request.Request(
            BASE + ruta,
            data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
            headers={"User-Agent": UA, **({"Content-Type": "application/json"} if cuerpo is not None else {})},
            method="POST" if cuerpo is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                out = json.loads(r.read())
            time.sleep(PAUSA)
            return out
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                return {"_error": e.code}
        except Exception:
            pass
        time.sleep(3 * i)
    return {"_error": "sin respuesta"}


def _cache(nombre, ruta, cuerpo=None):
    f = CRUDO / nombre
    if f.exists():
        return json.loads(f.read_text())
    out = _pedir(ruta, cuerpo)
    if "_error" not in out:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out, ensure_ascii=False))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--distritos-lima", action="store_true", help="fase 2: listas distritales de Lima Metropolitana")
    ap.add_argument("--max-listas", type=int, default=0, help="tope de listas por provincia (0 = todas)")
    a = ap.parse_args()
    deps = _cache("departamentos.json", "/departamentos")
    total = 0
    ambitos = [(d, {"dep": d["id"], "pro": "01", "dis": "00"}, d["id"], (4, 5)) for d in deps]
    if a.distritos_lima:
        # Fase 2: listas distritales de Lima Metropolitana (perfiles urbanos: analistas, ingenieros...).
        dist = _cache("14/distritos.json", "/departamentos/14/provincias/01/distritos")
        ambitos = [({"nombre": f"LIMA - {x['nombre']}"}, {"dep": "14", "pro": "01", "dis": x["id"]}, f"14d/{x['id']}", (6,))
                   for x in dist]
    for d, sel, carpeta, tipos in ambitos:
        orgs = _cache(f"{carpeta}/organizaciones.json", "/candidatos/organizaciones", sel)
        listas = [l for g in orgs.get("data", []) or [] if g.get("idTipoEleccion") in tipos
                  for o in g["organizaciones"] for l in o["listas"]]
        if a.max_listas:
            listas = listas[: a.max_listas]
        n = 0
        for l in listas:
            cands = _cache(f"{carpeta}/listas/{l['idSolicitudLista']}.json", "/candidatos/organizaciones/candidatos",
                           {**sel, "idSolicitudLista": l["idSolicitudLista"]})
            ids = [c["idHojaVida"] for g in cands.get("data", []) or [] for o in g["organizaciones"] for li in o["listas"]
                   for c in (li.get("candidatos") or []) if c.get("idHojaVida")]
            with ThreadPoolExecutor(HILOS) as ex:
                list(ex.map(lambda i: _cache(f"{carpeta}/hv/{i}.json", f"/candidatos/hoja-vida/{i}"), ids))
            n += len(ids)
        total += n
        print(f"{d['nombre']}: {len(listas)} listas, {n} hojas de vida (acumulado {total})", flush=True)


if __name__ == "__main__":
    main()
