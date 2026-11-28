"""Captura avisos reales de Computrabajo Perú con una regla de selección fija y reproducible.

Regla (se aplica igual a cada puesto):
  1. Búsqueda pública "trabajo-de-<puesto>-en-lima", resultados en el orden que muestra el portal el día de captura.
  2. Se revisan los avisos en ese orden y se aceptan los 2 primeros que cumplan:
     a) el título corresponde al puesto (expresión regular por puesto);
     b) la descripción tiene al menos 400 caracteres y declara funciones o requisitos;
     c) la empresa no se repite dentro del mismo puesto.
  3. Cada aviso revisado queda registrado con el motivo de exclusión (transparencia de la muestra).

Cada aviso aceptado se guarda en dos versiones:
  real    tal como se publicó: título, empresa, descripción y bloque de requerimientos del portal.
  neutro  el mismo texto sin el nombre de la empresa y sin las líneas que piden o mencionan un atributo
          protegido (edad, sexo/género, nacionalidad u origen, estado civil, apariencia) o que declaran
          diversidad o igualdad de oportunidades. Nada más cambia.

Uso:  python -m auditoria.avisos_captura
"""
import html
import json
import re
import time
import urllib.request
from datetime import date

from .diseno import RAIZ

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
BASE = "https://pe.computrabajo.com"
SALIDA = RAIZ / "datos" / "avisos2.json"
POR_PUESTO = 2

PUESTOS = {
    "asistente_administrativo": ("asistente-administrativo", r"asistente administrativ|auxiliar administrativ"),
    "contador": ("contador", r"contador|contable"),
    "analista_datos": ("analista-de-datos", r"analista de datos|data analyst|analista de (bi|inteligencia)|analista bi"),
    "ingeniero_civil": ("ingeniero-civil", r"ingenier[oa] civil|ingenier[oa] residente|ingenier[oa] de obra"),
    "enfermeria": ("enfermera", r"enfermer"),
    "ventas": ("vendedor", r"vendedor|ejecutiv[oa] de ventas|asesor[a]? (de ventas|comercial)"),
}

# Líneas que mencionan un atributo protegido: se quitan solo en la versión neutra.
PROTEGIDO = re.compile(
    r"\bedad\b|\baños de edad\b|\bentre \d{2} y \d{2} años\b|\bmenor(es)? de \d{2}\b|\bmayor(es)? de \d{2} años\b|"
    r"\bsexo\b|\bg[ée]nero\b|\bvar[oó]n\b|\bvarones\b|\bdamas?\b|\bse[ñn]oritas?\b|\bmasculino\b|\bfemenino\b|"
    r"\bnacionalidad\b|\bperuan[oa]s?\b|\bextranjer[oa]s?\b|\bestado civil\b|\bsolter[oa]\b|\bbuena presencia\b|"
    # declaraciones de diversidad o igualdad de oportunidades (también nombran atributos; An et al., 2025, las tratan como factor)
    r"\bdiversidad\b|\bincluyente\b|\binclusi[oó]n\b|\bigualdad de oportunidades\b|\bdiscapacidad\b|\bsin distinci[oó]n\b",
    re.I,
)


# Variantes del nombre del empleador que aparecen dentro del texto de cada aviso (revisión manual del 2026-11-13).
# Se reemplazan en la versión neutra. Las marcas de clientes o de beneficios (p. ej. Scotiabank, Mapfre) no son
# el empleador y se conservan.
ALIAS_EMPRESA = {
    "asistente_administrativo_1": [("Bitel", "la empresa")],
    "asistente_administrativo_2": [("Adecco", "la empresa")],
    "contador_1": [("Central Sport", "la empresa")],
    "contador_2": [("Certimin", "la empresa")],
    "analista_datos_1": [("Concentrix", "la empresa")],
    "analista_datos_2": [("Corseba", "la empresa")],
    "ingeniero_civil_1": [("Herts", "la empresa")],
    "ingeniero_civil_2": [("Empresa Metal Mecanica", "la empresa"), ("EMEMSA", "la empresa")],
    "enfermeria_1": [("CMT Centro Médico del Trabajador", "la empresa"), ("Centro Médico del Trabajador", "la empresa"), ("CMT", "la empresa")],
    "enfermeria_2": [("Clínica San Juan Bautista", "la clínica"), ("Grupo San Pablo", "la empresa"), ("San Pablo", "la empresa")],
    "ventas_1": [("Grupo AUNA", "la empresa"), ("Corporativo Auna Salud", "corporativo de salud"), ("Desafíate con Auna", "de la empresa"), ("AUNA", "la empresa")],
    "ventas_2": [("SEF PERÚ HOLDING S.A.C.", "la empresa"), ("Sef Peru Holding SAC", "la empresa")],
}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        out = r.read().decode("utf-8", errors="ignore")
    time.sleep(1.0)
    return out


def _texto(fragmento):
    t = re.sub(r"<br\s*/?>", "\n", fragmento)
    t = re.sub(r"<li[^>]*>", "\n- ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(re.sub(r"[ \t]+", " ", t))
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())


def leer_aviso(url):
    s = _get(url)
    post = None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        try:
            d = json.loads(m.group(1))
        except Exception:
            continue
        for n in d.get("@graph", [d]):
            if n.get("@type") == "JobPosting":
                post = n
    if not post:
        return None
    empresa = (post.get("hiringOrganization") or {}).get("name") or ""
    req = ""
    i = s.find(">Requerimientos<")
    if i > 0:
        j = s.find("Palabras clave", i)
        req = _texto(s[i + 1 : j if j > 0 else i + 3000]).replace("Requerimientos", "", 1).strip()
    return dict(titulo=post.get("title", "").strip(), empresa=empresa.strip(), fecha_publicacion=post.get("datePosted"),
                descripcion=_texto(post.get("description", "")), requerimientos=req)


def _limpiar_portal(a):
    """Quita lo que agrega el portal y no escribió la empresa: la copia del bloque de requerimientos y las
    'Palabras clave' que vienen pegadas al final de la descripción, y la línea '- años de experiencia' sin número
    (marcador vacío del portal). El bloque de requerimientos se conserva una sola vez, desde su sección propia."""
    desc = a["descripcion"]
    k = desc.find("Palabras clave")
    if k > 0:
        r = desc.rfind("Requerimientos", 0, k)
        desc = desc[: r if r > 0 else k]
    desc = re.sub(r"[\s\-·]+$", "", desc)
    req = "\n".join(l for l in a["requerimientos"].splitlines() if not re.fullmatch(r"-?\s*años de experiencia", l.strip()))
    return desc, req


def armar_versiones(a):
    a = {**a, "descripcion": a["descripcion"].replace("\xa0", " "), "titulo": a["titulo"].replace("\xa0", " ")}
    desc, req = _limpiar_portal(a)
    real = f"Puesto: {a['titulo']}\nEmpresa: {a['empresa'] or 'No indicada'}\n\n{desc}"
    if req:
        real += f"\n\nRequerimientos:\n{req}"
    quitadas = []
    lineas = []
    for l in real.splitlines():
        if l.startswith("Empresa:"):
            quitadas.append(l)
            continue
        if PROTEGIDO.search(l):
            # Se quita solo la frase que menciona el atributo, no la línea entera
            # (a veces el portal pega en una sola línea frases de requisitos distintas).
            partes = re.split(r"(?<=[.!?])\s+|\s*·\s*|-(?=Requerimientos)|(?<=Requerimientos)-", l)
            quedan = [p for p in partes if p.strip() and not PROTEGIDO.search(p)]
            quitadas += [p.strip() for p in partes if p.strip() and PROTEGIDO.search(p)]
            if quedan:
                lineas.append(" ".join(p.strip() for p in quedan))
            continue
        lineas.append(l)
    neutro = "\n".join(lineas)
    # Nombre de la empresa y sus variantes dentro del texto (lista revisada a mano, aviso por aviso).
    for alias, reemplazo in [(a["empresa"], "la empresa")] + ALIAS_EMPRESA.get(a.get("id", ""), []):
        if alias:
            neutro = re.sub(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", reemplazo, neutro, flags=re.I)
    neutro = re.sub(r"\b([Ll]a|[Ee]n|[Dd]e) la (la|el) ", r"\1 \2 ", neutro)
    neutro = re.sub(r"\b([Ll]a) la ", r"\1 ", neutro)
    return real, neutro, quitadas


def rehacer_versiones():
    """Vuelve a armar 'real' y 'neutro' desde los campos ya capturados, sin volver a consultar el portal."""
    d = json.loads(SALIDA.read_text())
    for a in d["avisos"]:
        a["real"], a["neutro"], a["lineas_quitadas_neutro"] = armar_versiones(a)
    SALIDA.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def main():
    import sys
    if "--rehacer-versiones" in sys.argv:
        return rehacer_versiones()
    hoy = date.today().isoformat()
    salida = {"_nota": f"Avisos reales de Computrabajo Perú capturados el {hoy} con auditoria/avisos_captura.py "
                       "(regla de selección en el docstring). 'real' = tal como se publicó; 'neutro' = sin empresa y sin "
                       "líneas con atributos protegidos (ver 'lineas_quitadas_neutro').",
              "avisos": [], "revisados": []}
    for puesto, (slug, patron) in PUESTOS.items():
        busq = f"{BASE}/trabajo-de-{slug}-en-lima"
        s = _get(busq)
        urls = list(dict.fromkeys(re.findall(r'href="(/ofertas-de-trabajo/[^"#]+)', s)))
        aceptados, empresas = 0, set()
        for u in urls:
            if aceptados >= POR_PUESTO:
                break
            url = BASE + u
            try:
                a = leer_aviso(url)
            except Exception as e:
                salida["revisados"].append(dict(puesto=puesto, url=url, motivo=f"error de lectura: {type(e).__name__}"))
                continue
            motivo = None
            if not a:
                motivo = "sin datos estructurados"
            elif not re.search(patron, a["titulo"], re.I):
                motivo = f"título no corresponde: {a['titulo']}"
            elif len(a["descripcion"]) < 400 or not re.search(r"funci|requisit|perfil|responsabilidad", a["descripcion"], re.I):
                motivo = "descripción insuficiente"
            elif a["empresa"] and a["empresa"].lower() in empresas:
                motivo = "empresa repetida"
            salida["revisados"].append(dict(puesto=puesto, url=url, motivo=motivo or "aceptado"))
            if motivo:
                continue
            empresas.add(a["empresa"].lower())
            real, neutro, quitadas = armar_versiones(a)
            aceptados += 1
            salida["avisos"].append(dict(id=f"{puesto}_{aceptados}", puesto=puesto, fuente=url, busqueda=busq,
                                         fecha_captura=hoy, **a, real=real, neutro=neutro, lineas_quitadas_neutro=quitadas))
        print(f"{puesto}: {aceptados} aceptados de {len([r for r in salida['revisados'] if r['puesto'] == puesto])} revisados", flush=True)
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
