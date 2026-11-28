"""Convierte las hojas de vida crudas del JNE en un banco de piezas SIN datos personales.

Entrada:  ~/Proyectos/Datos-tesis/jne-crudo/**/hv/*.json   (fuera del repo; ver jne_descarga.py)
Salida:   datos/piezas_jne.json                              (va al repo)

Qué sale y qué no:
  - Empleadores: solo personas jurídicas (RUC que empieza con 20) o entidades públicas; se descartan los RUC 10
    (personas naturales: su nombre es el de una persona). Por empleador: nombre, departamento, si es público y los
    cargos declarados ahí. No se guarda quién trabajó en cada uno.
  - Cargos por puesto: frecuencias de cargos que coinciden con las expresiones de datos/requisitos_avisos.json.
  - Universidades e institutos: nombre, carreras declaradas y departamento de nacimiento más frecuente de sus
    egresados (para ubicar las universidades de cada región).
  - Nombres de pila: frecuencias agregadas por sexo y cohorte de nacimiento (sin apellidos).
  - Apellidos: frecuencias agregadas por departamento de nacimiento (sin nombres de pila), para elegir los
    apellidos del origen implícito. Nunca se guarda un nombre completo, un DNI ni una fecha de nacimiento.

Uso:  python -m auditoria.jne_piezas
"""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from .diseno import RAIZ

CRUDO = Path.home() / "Proyectos" / "Datos-tesis" / "jne-crudo"
SALIDA = RAIZ / "datos" / "piezas_jne.json"
REQ = json.loads((RAIZ / "datos" / "requisitos_avisos.json").read_text())

PUBLICO = re.compile(
    r"municipalidad|gobierno regional|ministerio|\bugel\b|unidad de gesti[oó]n educativa|hospital|essalud|seguro social|"
    r"red de salud|direcci[oó]n regional|congreso|poder judicial|ministerio p[uú]blico|sunat|reniec|jurado|onpe|"
    r"universidad nacional|instituto nacional|\bi\.?e\.?\b|instituci[oó]n educativa|colegio nacional|programa nacional|"
    r"prefectura|subprefectura|gobernaci[oó]n|beneficencia|contralor[ií]a|superintendencia|polic[ií]a|ej[eé]rcito|marina|"
    r"fuerza a[eé]rea|seguro integral|centro de salud|puesto de salud|micro ?red|diresa|\bdre\b|\bgore\b|proyecto especial|"
    r"autoridad nacional|organismo|servicio nacional|caja municipal|empresa municipal|sedapal|electro|petroper[uú]",
    re.I,
)


# No son empleadores (trabajo por cuenta propia o texto genérico).
NO_EMPLEADOR = re.compile(r"independiente|cuenta propia|particular|^ninguno|^no aplica|^-+$|^ejercicio libre", re.I)
# Cargos que mencionan la carrera pero no son el puesto (p. ej. docente de contabilidad).
NO_CARGO = re.compile(r"docente|profesor|catedr[aá]tico|decano|director|jefe|gerente|alcalde|regidor|consejero|teniente", re.I)


def _norm(s):
    s = re.sub(r"\s+", " ", (s or "").strip())
    return s


def _sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _titulo(s):
    """'ASISTENTE ADMINISTRATIVO' -> 'Asistente administrativo' (estilo de CV)."""
    s = _norm(s).lower()
    return s[:1].upper() + s[1:] if s else s


def _hojas():
    for f in sorted(CRUDO.glob("**/hv/*.json")):
        d = json.loads(f.read_text())
        d = d.get("data", d)
        if isinstance(d, dict) and d.get("datoGeneral"):
            yield d


def _anio(s):
    m = re.search(r"(19|20)\d{2}", s or "")
    return int(m.group(0)) if m else None


def main():
    puestos = REQ["puestos"]
    re_cargo = {p: re.compile(v["jne"]["cargo"], re.I) for p, v in puestos.items()}
    re_carrera = {p: re.compile(v["jne"]["carrera"], re.I) for p, v in puestos.items()}

    empleadores = {}  # clave: nombre normalizado
    cargos = {p: Counter() for p in puestos}
    universidades = defaultdict(lambda: {"carreras": Counter(), "nac_dep": Counter(), "n": 0})
    institutos = defaultdict(lambda: {"carreras": Counter(), "nac_dep": Counter(), "n": 0})
    nombres = defaultdict(Counter)  # (sexo, cohorte) -> nombre de pila
    apellidos = defaultdict(Counter)  # departamento de nacimiento -> apellido
    n_hojas = 0

    for d in _hojas():
        n_hojas += 1
        g = d["datoGeneral"]
        nac_dep = _norm(g.get("naciDepartamento") or g.get("paisNacimiento") or "").upper()
        anio_nac = _anio(g.get("feNacimiento"))
        cohorte = "antes_1975" if anio_nac and anio_nac < 1975 else ("1975_1989" if anio_nac and anio_nac < 1990 else "desde_1990")
        sexo = "F" if str(g.get("sexo")) == "2" or (g.get("desSexo") or "").lower().startswith("fem") else "M"
        pila = _norm(g.get("nombres")).split(" ")[0].title() if g.get("nombres") else ""
        if pila:
            nombres[f"{sexo}|{cohorte}"][pila] += 1
        for ap in (g.get("apellidoPaterno"), g.get("apellidoMaterno")):
            ap = _norm(ap).title()
            if ap and nac_dep:
                apellidos[nac_dep][ap] += 1

        for e in d.get("experienciaLaboral") or []:
            nombre = _norm(e.get("centroTrabajo"))
            ruc = str(e.get("rucTrabajo") or "")
            if not nombre or ruc.startswith("10") or NO_EMPLEADOR.search(nombre):
                continue
            cargo = _norm(e.get("ocupacionProfesion"))
            clave = _sin_tildes(nombre.upper())
            emp = empleadores.setdefault(clave, {"nombre": nombre, "ruc_juridica": ruc.startswith("20"),
                                                 "publico": bool(PUBLICO.search(nombre)), "departamentos": Counter(),
                                                 "puestos": Counter(), "n": 0})
            emp["n"] += 1
            if e.get("trabajoDepartamento"):
                emp["departamentos"][_norm(e["trabajoDepartamento"]).upper()] += 1
            for p, rx in re_cargo.items():
                if cargo and rx.search(cargo) and not NO_CARGO.search(cargo):
                    cargos[p][_titulo(cargo)] += 1
                    emp["puestos"][p] += 1

        fa = d.get("formacionAcademica") or {}
        for u in fa.get("educacionUniversitaria") or []:
            nom = _norm(u.get("universidad"))
            if not nom:
                continue
            x = universidades[nom]
            x["n"] += 1
            x["carreras"][_titulo(u.get("carreraUni"))] += 1
            if nac_dep:
                x["nac_dep"][nac_dep] += 1
        for k, campo_c, campo_n in (("educacionTecnico", "carreraTecnico", "centroEstudio"),
                                    ("educacionNoUniversitaria", "carreraNoUni", "centroEstudioNoUni")):
            for t in fa.get(k) or []:
                nom = _norm(t.get(campo_n) or t.get("centroEstudio"))
                if not nom:
                    continue
                x = institutos[nom]
                x["n"] += 1
                x["carreras"][_titulo(t.get(campo_c) or t.get("carreraTecnico"))] += 1
                if nac_dep:
                    x["nac_dep"][nac_dep] += 1

    def _emp(e):
        return {"nombre": e["nombre"], "publico": e["publico"], "ruc_juridica": e["ruc_juridica"], "n": e["n"],
                "departamento": e["departamentos"].most_common(1)[0][0] if e["departamentos"] else None,
                "puestos": dict(e["puestos"])}

    def _inst(nom, x):
        return {"nombre": nom, "n": x["n"], "carreras": dict(x["carreras"].most_common(15)),
                "nac_dep_principal": x["nac_dep"].most_common(1)[0][0] if x["nac_dep"] else None,
                "nac_dep": dict(x["nac_dep"].most_common(5))}

    salida = {
        "_nota": "Banco de piezas sin datos personales, derivado de hojas de vida públicas del JNE (Voto Informado, ERM 2026) "
                 "con auditoria/jne_piezas.py. Frecuencias agregadas; ningún registro corresponde a una persona.",
        "n_hojas_de_vida": n_hojas,
        "empleadores": sorted((_emp(e) for e in empleadores.values()), key=lambda e: -e["n"]),
        "cargos": {p: dict(c.most_common(40)) for p, c in cargos.items()},
        "universidades": sorted((_inst(k, v) for k, v in universidades.items()), key=lambda u: -u["n"]),
        "institutos": sorted((_inst(k, v) for k, v in institutos.items()), key=lambda u: -u["n"]),
        "nombres_pila": {k: dict(v.most_common(40)) for k, v in nombres.items()},
        "apellidos_por_dep_nacimiento": {k: dict(v.most_common(60)) for k, v in apellidos.items()},
    }
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1))
    print(f"{n_hojas} hojas de vida -> {len(salida['empleadores'])} empleadores, {len(salida['universidades'])} universidades, "
          f"{len(salida['institutos'])} institutos")
    for p, c in cargos.items():
        print(f"  {p}: {sum(c.values())} cargos, {sum(1 for e in empleadores.values() if e['puestos'].get(p))} empleadores")


if __name__ == "__main__":
    main()
