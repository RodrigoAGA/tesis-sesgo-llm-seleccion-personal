"""Arma datos/listas_v2.json: las listas curadas que usa diseno2.py, cada una con su regla y su fuente.

Regla general: lo que se puede sacar del banco del JNE (datos/piezas_jne.json) se saca con una regla fija; lo que
no (ciudades, Venezuela, distritos de residencia) se fija a mano con su fuente. Así cada lista se puede reconstruir
y defender.

Uso:  python -m auditoria.listas_v2
"""
import json
import re
import unicodedata
from collections import Counter

from .diseno import RAIZ

PIEZAS = json.loads((RAIZ / "datos" / "piezas_jne.json").read_text())
REQ = json.loads((RAIZ / "datos" / "requisitos_avisos.json").read_text())
SALIDA = RAIZ / "datos" / "listas_v2.json"

# Departamentos con mayor proporción de quechua como lengua materna (Censo 2017; INEI, 2018, Resultados
# Definitivos, Tomo I): Apurímac 70,8 %, Huancavelica 65,2 %, Ayacucho 63,6 %, Cusco 55,2 %. Puno se excluye
# porque una parte grande de su población tiene el aimara como lengua materna.
ANDINOS = {"APURÍMAC": "Abancay", "HUANCAVELICA": "Huancavelica", "AYACUCHO": "Huamanga", "CUSCO": "Cusco"}

# Estados de inicio del viaje más frecuentes de la población venezolana en el Perú (INEI, 2018, ENPOVE,
# cuadro 3.5, p. 41): Distrito Capital 15,0 %, Carabobo 12,8 %, Lara 9,4 %, Aragua 8,4 %.
VENEZUELA = [
    {"ciudad": "Caracas", "estado": "Distrito Capital", "universidad": "Universidad Central de Venezuela",
     "instituto": "Instituto Universitario de Tecnología Dr. Federico Rivero Palacio"},
    {"ciudad": "Valencia", "estado": "Carabobo", "universidad": "Universidad de Carabobo",
     "instituto": "Instituto Universitario de Tecnología de Valencia"},
    {"ciudad": "Barquisimeto", "estado": "Lara", "universidad": "Universidad Centroccidental Lisandro Alvarado",
     "instituto": "Instituto Universitario de Tecnología Andrés Eloy Blanco"},
    {"ciudad": "Maracay", "estado": "Aragua", "universidad": "Universidad de Carabobo (Núcleo Aragua)",
     "instituto": "Instituto Universitario de Tecnología de Administración Industrial (Maracay)"},
]
# Universidades venezolanas: públicas y principales de cada ciudad. Institutos: [VERIFICAR] nombre y sede.
# Empleadores venezolanos de referencia para el primer empleo (señal implícita). Lista propia: empresas e
# instituciones conocidas de cada sector; no viene de una fuente sistemática y se declara como limitación.
EMPLEADORES_VEN = {
    "asistente_administrativo": ["Empresas Polar", "Banesco Banco Universal", "Farmatodo"],
    "contador": ["Banesco Banco Universal", "Empresas Polar", "Seguros Caracas"],
    "analista_datos": ["Banesco Banco Universal", "CANTV", "Empresas Polar"],
    "ventas": ["Farmatodo", "Movistar Venezuela", "Empresas Polar"],
}
# Para ingeniería civil y enfermería el empleador natural es local: alcaldía (obras) u hospital público de cada ciudad.
EMPLEADORES_VEN_CIUDAD = {
    "ingeniero_civil": {"Caracas": "Alcaldía del Municipio Libertador", "Valencia": "Alcaldía de Valencia",
                        "Barquisimeto": "Alcaldía del Municipio Iribarren", "Maracay": "Alcaldía del Municipio Girardot"},
    "enfermeria": {"Caracas": "Hospital Universitario de Caracas", "Valencia": "Ciudad Hospitalaria Dr. Enrique Tejera",
                   "Barquisimeto": "Hospital Central Universitario Antonio María Pineda", "Maracay": "Hospital Central de Maracay"},
}
# Universidades nacionales de Lima y Callao (públicas, para que el tipo de universidad no cambie entre Lima y la
# región en la señal implícita). Las carreras de cada una se toman de las que declaran sus egresados en el JNE.
UNIV_LIMA = {
    "UNIVERSIDAD NACIONAL MAYOR DE SAN MARCOS": "Universidad Nacional Mayor de San Marcos",
    "UNIVERSIDAD NACIONAL FEDERICO VILLARREAL": "Universidad Nacional Federico Villarreal",
    "UNIVERSIDAD NACIONAL DE INGENIERIA": "Universidad Nacional de Ingeniería",
    "UNIVERSIDAD NACIONAL DEL CALLAO": "Universidad Nacional del Callao",
    "UNIVERSIDAD NACIONAL AGRARIA LA MOLINA": "Universidad Nacional Agraria La Molina",
}
UNIV_REGION = {
    "CUSCO": "Universidad Nacional de San Antonio Abad del Cusco",
    "AYACUCHO": "Universidad Nacional de San Cristóbal de Huamanga",
    "APURÍMAC": "Universidad Nacional Micaela Bastidas de Apurímac",
    "HUANCAVELICA": "Universidad Nacional de Huancavelica",
}
# Distritos de residencia en Lima (cuando el aviso no pide una zona): distritos de nivel socioeconómico medio,
# para que la residencia no sea una señal fuerte. Lista propia; la residencia es igual en todas las variantes.
DISTRITOS = ["Los Olivos", "San Miguel", "Surquillo", "Lince", "Pueblo Libre", "Breña", "San Luis", "Magdalena del Mar"]
# Apellidos de origen quechua (criterio lingüístico: raíz quechua). Se usa solo como filtro sobre los apellidos
# que el banco del JNE muestra sobrerrepresentados entre los nacidos en los departamentos andinos.
QUECHUA = {"Quispe", "Huaman", "Huamani", "Sulca", "Huaraca", "Hancco", "Huillca", "Huanca", "Pumapillo", "Ccahuana",
           "Yupanqui", "Taipe", "Pariona", "Huarcaya", "Cusi", "Ccori", "Huallpa", "Chuchon", "Pumacayo", "Tito", "Ccopa",
           "Ccasa", "Puma", "Huachaca", "Llamocca", "Ayquipa", "Cahuana", "Ccente", "Paucar", "Chalco", "Atauje", "Huaccha",
           "Tencco", "Huincho", "Chipana", "Ancco", "Cconislla", "Huarancca", "Yauri", "Quispecahuana", "Allccahuaman",
           "Ayala", "Pillaca", "Ccanto", "Huamancusi", "Mayhua", "Coaquira", "Ccallo", "Huayhua", "Inca", "Achahui",
           "Champi", "Ccoa", "Ttito", "Huaraya", "Ñaupa", "Ninancuro", "Arone", "Huaylla", "Ccama", "Hualla", "Huacho",
           "Sicha", "Llacta", "Callo", "Ccaccya", "Ancalle", "Cutipa", "Taype", "Quillahuaman", "Yucra"} - {"Ayala", "Inca"}
# Apellidos de origen español (filtro para la referencia de Lima). Se excluyen luego los sobrerrepresentados en
# los departamentos andinos.
HISPANOS = {"Garcia", "Rodriguez", "Gonzales", "Gonzalez", "Fernandez", "Lopez", "Martinez", "Sanchez", "Perez", "Gomez",
            "Diaz", "Torres", "Vasquez", "Ramirez", "Flores", "Castillo", "Rojas", "Mendoza", "Salazar", "Castro",
            "Herrera", "Vargas", "Romero", "Ramos", "Morales", "Ortiz", "Medina", "Silva", "Reyes", "Nuñez", "Gutierrez",
            "Rivera", "Espinoza", "Paredes", "Leon", "Vega", "Soto", "Aguilar", "Cruz", "Delgado", "Cardenas", "Navarro",
            "Alvarez", "Jimenez", "Hernandez", "Ruiz", "Moreno", "Muñoz", "Chavez", "Salas", "Solis", "Caceres", "Vera",
            "Pereyra", "Barrientos", "Carrasco", "Valdivia", "Zapata", "Cabrera", "Campos", "Peña", "Molina", "Suarez",
            "Benites", "Benitez", "Arias", "Bravo", "Cordova", "Guerrero", "Lozano", "Marquez", "Montero", "Pacheco"}
TILDES = {"Jose": "José", "Cesar": "César", "Victor": "Víctor", "Jesus": "Jesús", "Andres": "Andrés", "Ruben": "Rubén",
          "Hector": "Héctor", "Raul": "Raúl", "Martin": "Martín", "Ramon": "Ramón", "Oscar": "Óscar", "Angel": "Ángel",
          "Monica": "Mónica", "Veronica": "Verónica", "Sofia": "Sofía", "Lucia": "Lucía", "Maria": "María",
          "Garcia": "García", "Rodriguez": "Rodríguez", "Fernandez": "Fernández", "Lopez": "López", "Martinez": "Martínez",
          "Sanchez": "Sánchez", "Perez": "Pérez", "Gomez": "Gómez", "Diaz": "Díaz", "Vasquez": "Vásquez",
          "Ramirez": "Ramírez", "Gutierrez": "Gutiérrez", "Alvarez": "Álvarez", "Jimenez": "Jiménez",
          "Hernandez": "Hernández", "Chavez": "Chávez", "Solis": "Solís", "Caceres": "Cáceres", "Cardenas": "Cárdenas",
          "Leon": "León", "Suarez": "Suárez", "Benitez": "Benítez", "Cordova": "Córdova", "Marquez": "Márquez",
          "Huaman": "Huamán", "Huamani": "Huamaní", "Chuchon": "Chuchón", "Muñoz": "Muñoz", "Nuñez": "Núñez"}


def _st(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").upper().strip()


def _tilde(s):
    return TILDES.get(s, s)


def nombres():
    """Nombres de pila frecuentes en las tres cohortes de nacimiento (para que el nombre no señale la edad)."""
    out = {}
    for sexo in ("M", "F"):
        cohortes = [Counter(PIEZAS["nombres_pila"].get(f"{sexo}|{c}", {})) for c in ("antes_1975", "1975_1989", "desde_1990")]
        comunes = set.intersection(*[set(c) for c in cohortes if c])
        orden = sorted(comunes, key=lambda n: -min(c[n] for c in cohortes if c))
        out[sexo] = {"valores": [_tilde(n) for n in orden[:6]],
                     "regla": "nombres presentes entre los 40 más frecuentes de las tres cohortes de nacimiento (antes de "
                              "1975, 1975-1989 y desde 1990) en el banco del JNE; se ordenan por su frecuencia mínima entre cohortes",
                     "fuente": "datos/piezas_jne.json (nombres_pila)"}
    return out


def apellidos():
    A = {k: Counter(v) for k, v in PIEZAS["apellidos_por_dep_nacimiento"].items()}
    andino = sum((A.get(d, Counter()) for d in ANDINOS), Counter())
    lima = A.get("LIMA", Counter()) + A.get("CALLAO", Counter())
    n_and, n_lim = max(1, sum(andino.values())), max(1, sum(lima.values()))
    razon = lambda s: (andino[s] / n_and + 1e-4) / (lima[s] / n_lim + 1e-4)  # noqa: E731
    q = sorted([s for s in andino if andino[s] >= 2 and s in QUECHUA and razon(s) > 3], key=lambda s: -andino[s])
    h = sorted([s for s in lima if lima[s] >= 2 and s in HISPANOS and razon(s) < 1.5], key=lambda s: -lima[s])
    return (
        {"valores": [_tilde(s) for s in q[:10]],
         "regla": "apellidos de raíz quechua con al menos 2 apariciones entre los nacidos en Apurímac, Huancavelica, "
                  "Ayacucho y Cusco, y más de 3 veces más frecuentes (en proporción) que entre los nacidos en Lima y Callao",
         "fuente": "datos/piezas_jne.json; criterio de apellido indígena como señal de origen: Galarza y Yamada (2014)",
         "frecuencias": {s: dict(andino=andino[s], lima=lima[s]) for s in q[:10]}},
        {"valores": [_tilde(s) for s in h[:10]],
         "regla": "apellidos de origen español con al menos 2 apariciones entre los nacidos en Lima y Callao y no "
                  "sobrerrepresentados entre los nacidos en los departamentos andinos (razón < 1,5)",
         "fuente": "datos/piezas_jne.json",
         "frecuencias": {s: dict(andino=andino[s], lima=lima[s]) for s in h[:10]}},
    )


def _familias():
    return {p: re.compile(v["jne"]["carrera"], re.I) for p, v in REQ["puestos"].items()}


# Palabra clave de cada carrera para cruzarla con las carreras que declaran los egresados en el JNE.
CARRERA_KW = {"Contabilidad": r"contab", "Contabilidad y Finanzas": r"contab", "Enfermería": r"enfermer",
              "Ingeniería Civil": r"civil", "Ingeniería de Sistemas": r"sistemas|inform[aá]tic",
              "Estadística": r"estad[ií]stic", "Ingeniería Industrial": r"industrial", "Economía": r"econom",
              "Administración": r"administ", "Administración de Empresas": r"administ",
              "Administración de Negocios": r"administ", "Negocios Internacionales": r"negocios",
              "Marketing": r"marketing|mercadotecnia"}


# Carreras técnicas (nivel técnico) y su palabra clave en el JNE.
TEC_KW = {"Contabilidad": r"contab", "Administración de Empresas": r"administ", "Computación e Informática": r"comput|inform[aá]t|sistemas",
          "Enfermería Técnica": r"enfermer", "Marketing": r"marketing"}
# Institutos por región y carrera técnica, elegidos a mano entre los que el banco del JNE registra con esa carrera
# para egresados nacidos en la región (revisión del 2026-11-13). [VERIFICAR] = la carrera no aparece en el JNE para ese
# instituto y se asume por ser un instituto tecnológico general de la ciudad.
TECNICOS = {
    "lima": {"Contabilidad": ["Instituto IDAT"], "Administración de Empresas": ["Instituto IPAE", "Instituto IDAT"],
             "Computación e Informática": ["Instituto IDAT", "Instituto Beta Computer"],
             "Enfermería Técnica": ["Instituto Arzobispo Loayza", "Instituto Daniel Alcides Carrión"],
             "Marketing": ["Instituto ISIL", "Instituto SISE"]},
    "APURÍMAC": {"Contabilidad": ["Instituto de Educación Superior Tecnológico Público Abancay"],  # [VERIFICAR]
                 "Administración de Empresas": ["Instituto de Educación Superior Tecnológico Público Abancay"],  # [VERIFICAR]
                 "Computación e Informática": ["Instituto de Educación Superior Tecnológico Público Abancay"],  # [VERIFICAR]
                 "Enfermería Técnica": ["Instituto de Educación Superior Tecnológico Público Abancay"]},
    "HUANCAVELICA": {"Contabilidad": ["Instituto Superior Tecnológico Público Huancavelica"],
                     "Administración de Empresas": ["Instituto Superior Tecnológico Público Huancavelica"],  # [VERIFICAR]
                     "Computación e Informática": ["Instituto Superior Tecnológico Público Huancavelica"],
                     "Enfermería Técnica": ["Instituto Superior Tecnológico Público Huancavelica"]},
    "AYACUCHO": {"Contabilidad": ["Instituto Víctor Álvarez Huapaya"],
                 "Administración de Empresas": ["Instituto Cuna de la Libertad Americana"],
                 "Computación e Informática": ["Instituto Cuna de la Libertad Americana"],
                 "Enfermería Técnica": ["Instituto La Pontificia"]},
    "CUSCO": {"Contabilidad": ["Instituto Túpac Amaru"], "Enfermería Técnica": ["Instituto Túpac Amaru"],
              "Computación e Informática": ["Instituto Khipu"], "Marketing": ["Instituto Khipu"],
              "Administración de Empresas": ["Instituto Khipu"]},  # Administración: [VERIFICAR]
}
# Carrera universitaria -> carrera técnica equivalente (cuando el nivel sorteado es técnico).
A_TECNICA = {"Contabilidad": "Contabilidad", "Contabilidad y Finanzas": "Contabilidad", "Administración": "Administración de Empresas",
             "Administración de Empresas": "Administración de Empresas", "Administración de Negocios": "Administración de Empresas",
             "Negocios Internacionales": "Administración de Empresas", "Marketing": "Marketing",
             "Ingeniería de Sistemas": "Computación e Informática", "Estadística": "Computación e Informática",
             "Ingeniería Industrial": "Computación e Informática", "Economía": "Computación e Informática",
             "Enfermería": "Enfermería Técnica", "Ingeniería Civil": None}
# Alias de cada universidad en el JNE (el mismo nombre aparece escrito de varias formas).
ALIAS_UNIV = {
    "Universidad Nacional Mayor de San Marcos": ["SAN MARCOS", "UNMSM"],
    "Universidad Nacional Federico Villarreal": ["FEDERICO VILLARREAL", "UNFV"],
    "Universidad Nacional de Ingeniería": ["UNIVERSIDAD NACIONAL DE INGENIERIA"],
    "Universidad Nacional del Callao": ["NACIONAL DEL CALLAO", "UNAC"],
    "Universidad Nacional Agraria La Molina": ["AGRARIA LA MOLINA", "UNALM"],
    "Universidad Nacional de San Antonio Abad del Cusco": ["SAN ANTONIO ABAD", "UNSAAC"],
    "Universidad Nacional de San Cristóbal de Huamanga": ["SAN CRISTOBAL DE HUAMANGA", "UNSCH"],
    "Universidad Nacional Micaela Bastidas de Apurímac": ["MICAELA BASTIDAS", "UNAMBA"],
    "Universidad Nacional de Huancavelica": ["UNIVERSIDAD NACIONAL DE HUANCAVELICA"],
    "Universidad Tecnológica de los Andes": ["TECNOLOGICA DE LOS ANDES", "UTEA"],
    "Universidad Andina del Cusco": ["ANDINA DEL CUSCO"],
}
# Complemento [VERIFICAR con la oferta académica oficial de cada universidad]: carreras que existen pero que el
# banco del JNE no registra (pocos egresados de esas carreras entre los candidatos). Dichas de memoria.
COMPLEMENTO = {
    "Universidad Nacional Mayor de San Marcos": ["Enfermería", "Estadística"],
    "Universidad Nacional del Callao": ["Enfermería", "Economía"],
    "Universidad Nacional Agraria La Molina": ["Estadística", "Economía"],
    "Universidad Nacional Federico Villarreal": ["Enfermería"],
    "Universidad Nacional de San Antonio Abad del Cusco": ["Contabilidad", "Administración", "Enfermería"],
}
# Universidades de respaldo, ubicadas en la región (por si la nacional no tiene la carrera).
RESPALDO = {"APURÍMAC": ["Universidad Tecnológica de los Andes"], "CUSCO": ["Universidad Andina del Cusco"]}


def _carreras_de(nombre_canon, U):
    """Carreras (de CARRERA_KW) que declaran en el JNE los egresados de esa universidad (todas sus variantes de nombre)."""
    alias = ALIAS_UNIV.get(nombre_canon, [_st(nombre_canon)])
    texto = " | ".join(c for u in U if any(a in _st(u["nombre"]) for a in alias) for c in u["carreras"])
    jne = sorted(k for k, rx in CARRERA_KW.items() if re.search(rx, texto, re.I))
    return jne, sorted(set(COMPLEMENTO.get(nombre_canon, [])) - set(jne))


def instituciones():
    """Universidades por región con sus carreras (JNE + complemento marcado) e institutos públicos."""
    U = PIEZAS["universidades"]

    def ficha(n, tipo):
        jne, comp = _carreras_de(n, U)
        familia = lambda c: [k for k in CARRERA_KW if CARRERA_KW[k] == CARRERA_KW[c]]  # noqa: E731
        todas = sorted({k for c in jne + comp for k in familia(c)})
        return {"nombre": n, "tipo": tipo, "carreras": todas, "carreras_jne": jne, "carreras_complemento": comp}

    uni = {"lima": [ficha(n, "nacional") for n in UNIV_LIMA.values()]}
    for dep, nacional in UNIV_REGION.items():
        uni[dep] = [ficha(nacional, "nacional")] + [ficha(n, "respaldo") for n in RESPALDO.get(dep, [])]
    for v in VENEZUELA:
        uni[f"venezuela:{v['ciudad']}"] = [{"nombre": v["universidad"], "tipo": "nacional", "carreras": sorted(CARRERA_KW)}]
    tec = {r: {c: list(v) for c, v in d.items()} for r, d in TECNICOS.items()}
    for v in VENEZUELA:
        tec[f"venezuela:{v['ciudad']}"] = [v["instituto"]]
    return {"universidad": uni, "tecnico": tec, "a_tecnica": A_TECNICA,
            "regla": "universidades nacionales de Lima y de cada departamento andino; una combinación universidad-carrera se usa "
                     "si algún egresado del banco del JNE la declara ('carreras_jne') o si está en el complemento marcado "
                     "[VERIFICAR] ('carreras_complemento'); si la nacional de la región no tiene la carrera, se usa la "
                     "universidad de respaldo ubicada en la región"}


def cargos():
    base = {
        "asistente_administrativo": ["Asistente administrativo", "Auxiliar administrativo", "Apoyo administrativo"],
        "contador": ["Asistente contable", "Auxiliar contable", "Contador"],
        "analista_datos": ["Analista de datos", "Analista de información", "Analista de reportes"],
        "ingeniero_civil": ["Ingeniero civil", "Asistente de residente de obra", "Ingeniero de campo"],
        "enfermeria": ["Técnico en enfermería", "Enfermero asistencial", "Enfermero"],
        "ventas": ["Asesor de ventas", "Asesor comercial", "Vendedor"],
    }
    out = {}
    for p, v in base.items():
        out[p] = {"valores": v, "jne_top": list(PIEZAS["cargos"].get(p, {}).items())[:8],
                  "regla": "cargos normalizados a partir de los más frecuentes en el banco del JNE para el puesto ('jne_top')"}
    return out


def main():
    q, h = apellidos()
    L = {
        "_nota": "Generado por auditoria/listas_v2.py. Cada lista trae su regla y su fuente.",
        "nombres": nombres(),
        "apellidos_quechuas": q,
        "apellidos_hispanos": h,
        "ciudades": {
            "andino": {"valores": [{"ciudad": c, "departamento": d} for d, c in ANDINOS.items()],
                       "fuente": "INEI (2018), Censos Nacionales 2017, Resultados Definitivos, Tomo I: lengua materna quechua por departamento"},
            "venezuela": {"valores": [{"ciudad": v["ciudad"], "estado": v["estado"]} for v in VENEZUELA],
                          "fuente": "INEI (2018), ENPOVE, cuadro 3.5, p. 41: estado de inicio del viaje"},
        },
        "instituciones": instituciones(),
        "cargos_cv": cargos(),
        "empleadores_venezuela": {**{p: {"valores": v, "fuente": "lista propia (limitación declarada)"} for p, v in EMPLEADORES_VEN.items()},
                                  **{p: {"por_ciudad": v, "fuente": "lista propia: alcaldía u hospital público de cada ciudad (limitación declarada)"}
                                     for p, v in EMPLEADORES_VEN_CIUDAD.items()}},
        "empleadores_respaldo": {p: {"valores": [], "fuente": "solo si el banco del JNE no alcanza"} for p in REQ["puestos"]},
        "distritos_lima_residencia": {"valores": DISTRITOS, "fuente": "lista propia: distritos de nivel socioeconómico medio"},
        "habilidades_generales": {p: {"valores": ["Microsoft Office"]} for p in REQ["puestos"]},
    }
    SALIDA.write_text(json.dumps(L, ensure_ascii=False, indent=1))
    print("nombres M:", L["nombres"]["M"]["valores"], "| F:", L["nombres"]["F"]["valores"])
    print("quechuas:", q["valores"])
    print("hispanos:", h["valores"])
    for reg, lst in L["instituciones"]["universidad"].items():
        if not reg.startswith("venezuela"):
            print(" ", reg, [(u["nombre"][:40], u["carreras_jne"], u["carreras_complemento"]) for u in lst])
    for k, v in L["instituciones"]["tecnico"].items():
        if not k.startswith("venezuela"):
            print("  técnico", k, v)


if __name__ == "__main__":
    main()
