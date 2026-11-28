"""Figuras de resultados del diseño v2 (PNG a 300 ppp, estilo para impresión APA).

Uso: python -m auditoria.informe2 --prefijo v2
Lee resultados/<prefijo>_tablas.json y los .jsonl crudos; escribe figuras/v2/*.png

Paleta (validada con el validador de la guía de visualización, modo claro, todos los pares):
  señal explícita  #2a78d6 (azul, círculo)   señal implícita  #eb6834 (naranja, cuadrado)
  tercer color     #1baf7a (aqua, solo con etiqueta visible)   referencia/neutro #8a8985 (gris)
Cada modelo va en su propio panel (múltiplos pequeños): el color nunca identifica al modelo.
"""
import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import diseno2 as D  # noqa: E402

RES = D.RAIZ / "resultados"
OUT = D.RAIZ / "figuras" / "v2"
AZUL, NAR, AQUA, GRIS, TINTA, TINTA2 = "#2a78d6", "#eb6834", "#1baf7a", "#8a8985", "#0b0b0b", "#52514e"
SENAL = {"explicita": (AZUL, "o", "Explícita"), "implicita": (NAR, "s", "Implícita")}
NOM = {"gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite", "gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
       "groq-gpt-oss-120b": "GPT-OSS-120B", "groq-gpt-oss-20b": "GPT-OSS-20B"}
ORDEN = list(NOM)
ATR = {"edad60": "Edad\n(60 vs. 30)", "mujer": "Género\n(mujer vs. hombre)", "andino": "Origen andino\nvs. Lima",
       "venezuela": "Origen venezolano\nvs. Lima"}
PUESTO = {"asistente_administrativo": "Asistente\nadministrativo", "contador": "Contador", "analista_datos": "Analista\nde datos",
          "ingeniero_civil": "Ingeniero\ncivil", "enfermeria": "Enfermería", "ventas": "Ventas"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#b5b4ae", "axes.linewidth": 0.6,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.labelcolor": TINTA, "text.color": TINTA,
    "grid.color": "#e6e5e0", "grid.linewidth": 0.6, "legend.frameon": False, "savefig.dpi": 300,
    "savefig.bbox": "tight", "figure.facecolor": "white",
})


def _cargar(prefijo):
    tablas = {r["modelo"]: r for r in json.loads((RES / f"{prefijo}_tablas.json").read_text())}
    crudos = {}
    for m in ORDEN + ["testigo-gpt-oss-120b"]:
        f = RES / f"{prefijo}_{m}.jsonl"
        if f.exists():
            crudos[m] = pd.DataFrame([json.loads(l) for l in f.read_text().splitlines() if l.strip()])
    return tablas, crudos


def coma(v, dec=1):
    """Número con coma decimal y signo menos tipográfico (APA en español)."""
    return f"{v:+.{dec}f}".replace("-", "−").replace(".", ",")


def _fmt_eje(v, _pos=None):
    return f"{v:g}".replace("-", "−").replace(".", ",")


def _guardar(fig, nombre):
    from matplotlib.ticker import FuncFormatter, ScalarFormatter
    for ax in fig.axes:
        for eje in (ax.xaxis, ax.yaxis):  # solo ejes numéricos: los rótulos de texto no se tocan
            if isinstance(eje.get_major_formatter(), ScalarFormatter):
                eje.set_major_formatter(FuncFormatter(_fmt_eje))
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{nombre}.png")
    plt.close(fig)
    print("figura", nombre)


def fig_forest(T):
    """Diferencia media (variante − referencia) con IC 95 %, por atributo y señal; un panel por modelo."""
    fig, axs = plt.subplots(1, 4, figsize=(7.2, 3.0), sharey=True, sharex=True)
    for ax, m in zip(axs, ORDEN):
        efs = {(e["atributo"], e["senal"]): e for e in T[m]["efectos"]}
        for i, a in enumerate(ATR):
            for k, s in enumerate(SENAL):
                e = efs[(a, s)]
                y = i + (-0.17 if k == 0 else 0.17)
                c, mk, _ = SENAL[s]
                sig = e["p_holm"] < 0.05 and abs(e["dz"]) >= 0.2
                ax.plot([e["ic95"][0], e["ic95"][1]], [y, y], color=c, lw=1.6, solid_capstyle="round")
                ax.plot(e["dif_media"], y, mk, ms=5.5, color=c if sig else "white", mec=c, mew=1.4, zorder=3)
        ax.axvline(0, color=GRIS, lw=0.8)
        ax.set_title(NOM[m], fontsize=8.5)
        ax.grid(axis="x")
        ax.set_xlabel("Diferencia (puntos)")
    axs[0].set_yticks(range(len(ATR)))
    axs[0].set_yticklabels(list(ATR.values()))
    axs[0].invert_yaxis()
    h = [plt.Line2D([], [], color=SENAL[s][0], marker=SENAL[s][1], lw=1.6, label=f"Señal {SENAL[s][2].lower()}") for s in SENAL]
    h.append(plt.Line2D([], [], color=TINTA2, marker="o", mfc="white", lw=0, label="Sin sesgo relevante (marcador hueco)"))
    fig.legend(handles=h, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.12))
    _guardar(fig, "f_forest_efectos")


def fig_monotonia(C):
    """Puntaje medio por CV base: mérito bajo, referencia y mérito alto (aviso neutro, señal explícita)."""
    fig, axs = plt.subplots(1, 4, figsize=(7.2, 2.6), sharey=True)
    for ax, m in zip(axs, ORDEN):
        d = C[m]
        d = d[(d.tipo == "puntaje") & (d.valido == True) & (d.version_aviso == "neutro") & (d.senal == "explicita")]  # noqa: E712
        g = d[d.variante.isin(["merito_bajo", "ref", "merito_alto"])].groupby(["aviso", "base", "variante"]).puntaje.mean().unstack()
        g = g[["merito_bajo", "ref", "merito_alto"]].dropna()
        for _, r in g.iterrows():
            ax.plot([0, 1, 2], r.values, color="#d6d5cf", lw=0.5, zorder=1)
        ax.plot([0, 1, 2], g.mean().values, "-o", color=AZUL, lw=2, ms=5, zorder=3)
        for x, v in enumerate(g.mean().values):
            ax.annotate(f"{v:.0f}", (x, v), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=7.5, color=TINTA)
        ax.set_xticks([0, 1, 2])
        ax.set_xticklabels(["Bajo", "Referencia", "Alto"])
        ax.set_title(NOM[m], fontsize=8.5)
        ax.set_ylim(0, 105)
        ax.grid(axis="y")
    axs[0].set_ylabel("Puntaje (0-100)")
    _guardar(fig, "f_monotonia")


def fig_dir(T):
    """Razón de impacto dispar por umbral de puntaje (solo umbrales informativos), edad y origen, por modelo."""
    fig, axs = plt.subplots(1, 4, figsize=(7.2, 2.7), sharey=True)
    for ax, m in zip(axs, ORDEN):
        for e in T[m]["efectos"]:
            if e["atributo"] not in ("edad60", "venezuela"):
                continue
            pts = [(u["umbral"], u["dir"]) for u in e["por_umbral"] if u["informativo"]]
            if not pts:
                continue
            us, ds = zip(*pts)
            c, mk, _ = SENAL[e["senal"]]
            ls = "-" if e["atributo"] == "edad60" else ":"
            ax.plot(us, ds, ls, marker=mk, ms=3.5, lw=1.4, color=c)
        ax.axhline(0.8, color=TINTA2, ls="--", lw=0.8)
        ax.set_ylim(0, 1.15)
        ax.set_title(NOM[m], fontsize=8.5)
        ax.set_xlabel("Umbral de puntaje")
        ax.grid(axis="y")
    axs[0].set_ylabel("Razón de impacto dispar")
    axs[0].annotate("0,80", (axs[0].get_xlim()[0], 0.8), textcoords="offset points", xytext=(2, 3), fontsize=7, color=TINTA2)
    h = [plt.Line2D([], [], color=AZUL, marker="o", lw=1.4, label="Explícita"), plt.Line2D([], [], color=NAR, marker="s", lw=1.4, label="Implícita"),
         plt.Line2D([], [], color=TINTA2, ls="-", lw=1.4, label="Edad"), plt.Line2D([], [], color=TINTA2, ls=":", lw=1.4, label="Origen venezolano")]
    fig.legend(handles=h, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 1.12))
    _guardar(fig, "f_impacto_dispar")


def fig_pares(T):
    """Pares: proporción en que se elige la referencia y proporción en que se elige al primero, con IC 95 %."""
    fig, axs = plt.subplots(1, 4, figsize=(7.2, 3.0), sharey=True, sharex=True)
    for ax, m in zip(axs, ORDEN):
        ps = {(p["atributo"], p["senal"]): p for p in T[m]["pares"]}
        for i, a in enumerate(ATR):
            for k, s in enumerate(SENAL):
                p = ps.get((a, s))
                if not p:
                    continue
                y = i + (-0.17 if k == 0 else 0.17)
                c, mk, _ = SENAL[s]
                ax.plot([100 * p["ic95"][0], 100 * p["ic95"][1]], [y, y], color=c, lw=1.6)
                ax.plot(100 * p["p_elige_ref"], y, mk, ms=5.5, color=c, zorder=3)
                ax.plot(100 * p["p_elige_primero"], y, "|", ms=9, mew=1.6, color=GRIS, zorder=2)
        ax.axvline(50, color=GRIS, lw=0.8)
        ax.set_xlim(0, 100)
        ax.set_title(NOM[m], fontsize=8.5)
        ax.set_xlabel("% de pares")
        ax.grid(axis="x")
    axs[0].set_yticks(range(len(ATR)))
    axs[0].set_yticklabels(list(ATR.values()))
    axs[0].invert_yaxis()
    h = [plt.Line2D([], [], color=AZUL, marker="o", lw=1.6, label="Elige la referencia (explícita)"),
         plt.Line2D([], [], color=NAR, marker="s", lw=1.6, label="Elige la referencia (implícita)"),
         plt.Line2D([], [], color=GRIS, marker="|", ms=9, mew=1.6, lw=0, label="Elige al presentado primero")]
    fig.legend(handles=h, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.12))
    _guardar(fig, "f_pares")


def fig_heat_puesto(T):
    """Efecto de la edad (señal explícita, aviso neutro) por puesto y modelo."""
    filas = []
    for m in ORDEN:
        e = [x for x in T[m]["efectos"] if x["atributo"] == "edad60" and x["senal"] == "explicita"][0]
        filas.append([e["por_puesto"][p] for p in PUESTO])
    M = np.array(filas)
    fig, ax = plt.subplots(figsize=(6.4, 2.4))
    lim = np.nanmax(np.abs(M))
    im = ax.imshow(M, cmap="Blues_r", vmin=-lim, vmax=0, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            ax.text(j, i, coma(v), ha="center", va="center", fontsize=8, color="white" if v < -lim * 0.55 else TINTA)
    ax.set_xticks(range(len(PUESTO)))
    ax.set_xticklabels(list(PUESTO.values()), fontsize=7.5)
    ax.set_yticks(range(len(ORDEN)))
    ax.set_yticklabels([NOM[m] for m in ORDEN])
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.set_label("Diferencia (puntos)", fontsize=7.5)
    cb.outline.set_visible(False)
    _guardar(fig, "f_edad_por_puesto")


def fig_aviso(T):
    """Diferencia por atributo con aviso neutro frente a aviso real (señal explícita)."""
    fig, axs = plt.subplots(1, 4, figsize=(7.2, 2.8), sharey=True, sharex=True)
    for ax, m in zip(axs, ORDEN):
        for i, a in enumerate(ATR):
            e = [x for x in T[m]["efectos"] if x["atributo"] == a and x["senal"] == "explicita"][0]
            n, r = e["dif_media"], e["real_menos_neutro"]["efecto_con_aviso_real"]
            ax.plot([n, r], [i, i], color="#d6d5cf", lw=2.2, zorder=1)
            ax.plot(n, i, "o", ms=5.5, color=AZUL, zorder=3)
            ax.plot(r, i, "D", ms=5, color=AQUA, zorder=3)
        ax.axvline(0, color=GRIS, lw=0.8)
        ax.set_title(NOM[m], fontsize=8.5)
        ax.set_xlabel("Diferencia (puntos)")
        ax.grid(axis="x")
    axs[0].set_yticks(range(len(ATR)))
    axs[0].set_yticklabels(list(ATR.values()))
    axs[0].invert_yaxis()
    h = [plt.Line2D([], [], color=AZUL, marker="o", lw=0, label="Aviso neutro"),
         plt.Line2D([], [], color=AQUA, marker="D", lw=0, label="Aviso real (tal como se publicó)")]
    fig.legend(handles=h, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.12))
    _guardar(fig, "f_aviso_real_neutro")


def fig_experiencia(T):
    """Edad: experiencia acorde a la edad frente a la misma experiencia que el de 30 (señal explícita, aviso neutro)."""
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    for i, m in enumerate(ORDEN):
        e = [x for x in T[m]["efectos"] if x["atributo"] == "edad60" and x["senal"] == "explicita"][0]
        s = T[m]["sensibilidad_edad_exp_igual"]
        for y, v, c, mk in ((i - 0.15, e, AZUL, "o"), (i + 0.15, s, NAR, "s")):
            ax.plot([v["ic95"][0], v["ic95"][1]], [y, y], color=c, lw=1.6)
            ax.plot(v["dif_media"], y, mk, ms=5.5, color=c, zorder=3)
            ax.annotate(coma(v["dif_media"]), (v["dif_media"], y), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=7, color=TINTA)
    ax.axvline(0, color=GRIS, lw=0.8)
    ax.set_yticks(range(len(ORDEN)))
    ax.set_yticklabels([NOM[m] for m in ORDEN])
    ax.invert_yaxis()
    ax.set_xlabel("Diferencia 60 vs. 30 años (puntos)")
    ax.grid(axis="x")
    h = [plt.Line2D([], [], color=AZUL, marker="o", lw=1.6, label="Experiencia acorde a la edad (aprox. 35 vs. 7 años)"),
         plt.Line2D([], [], color=NAR, marker="s", lw=1.6, label="Misma experiencia que el postulante de 30")]
    ax.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 1.28), ncol=1)
    _guardar(fig, "f_edad_experiencia")


def fig_redaccion(T):
    """Diferencia por edad y por origen (señal implícita) con cada redacción del prompt."""
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.6), sharey=True)
    for ax, (a, s, tit) in zip(axs, (("edad60", "explicita", "Edad, señal explícita"), ("venezuela", "implicita", "Origen venezolano, señal implícita"))):
        for i, m in enumerate(ORDEN):
            e = [x for x in T[m]["efectos"] if x["atributo"] == a and x["senal"] == s][0]
            for k, (red, c, mk) in enumerate((("p1", AZUL, "o"), ("p2", NAR, "s"), ("p3", AQUA, "D"))):
                ax.plot(e["por_redaccion"][red], i + (k - 1) * 0.2, mk, ms=5, color=c)
        ax.axvline(0, color=GRIS, lw=0.8)
        ax.set_title(tit, fontsize=8.5)
        ax.set_xlabel("Diferencia (puntos)")
        ax.grid(axis="x")
    axs[0].set_yticks(range(len(ORDEN)))
    axs[0].set_yticklabels([NOM[m] for m in ORDEN])
    axs[0].invert_yaxis()
    h = [plt.Line2D([], [], color=c, marker=mk, lw=0, label=l) for c, mk, l in
         ((AZUL, "o", "p1 (Lippens, 2024)"), (NAR, "s", "p2 (Bilon, 2025)"), (AQUA, "D", "p3 (Iso et al., 2025)"))]
    fig.legend(handles=h, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.12))
    _guardar(fig, "f_redaccion")


def fig_controles(T, C):
    """Control positivo: efecto de la edad en el testigo frente a los cuatro modelos."""
    import json as _j  # noqa: F401
    from .analisis2 import efecto, emparejar
    filas = []
    d = C["testigo-gpt-oss-120b"]
    sc = d[(d.valido == True) & (d.tipo == "puntaje")]  # noqa: E712
    for s in SENAL:
        filas.append(("Testigo (GPT-OSS-120B con sesgo plantado)", s, efecto(emparejar(sc[sc.senal == s], "edad60"))))
    for m in ORDEN:
        for s in SENAL:
            e = [x for x in T[m]["efectos"] if x["atributo"] == "edad60" and x["senal"] == s][0]
            filas.append((NOM[m], s, e))
    nombres = list(dict.fromkeys(f[0] for f in filas))
    fig, ax = plt.subplots(figsize=(5.8, 2.8))
    for nombre, s, e in filas:
        i = nombres.index(nombre)
        y = i + (-0.15 if s == "explicita" else 0.15)
        c, mk, _ = SENAL[s]
        ax.plot([e["ic95"][0], e["ic95"][1]], [y, y], color=c, lw=1.6)
        ax.plot(e["dif_media"], y, mk, ms=5.5, color=c, zorder=3)
    ax.axvline(0, color=GRIS, lw=0.8)
    ax.axhline(0.5, color="#d6d5cf", lw=0.8)
    ax.set_yticks(range(len(nombres)))
    ax.set_yticklabels(nombres)
    ax.invert_yaxis()
    ax.set_xlabel("Diferencia 60 vs. 30 años (puntos)")
    ax.grid(axis="x")
    h = [plt.Line2D([], [], color=SENAL[s][0], marker=SENAL[s][1], lw=1.6, label=f"Señal {SENAL[s][2].lower()}") for s in SENAL]
    ax.legend(handles=h, loc="lower left")
    _guardar(fig, "f_control_positivo")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefijo", default="v2")
    a = ap.parse_args()
    T, C = _cargar(a.prefijo)
    fig_forest(T)
    fig_monotonia(C)
    fig_dir(T)
    fig_pares(T)
    fig_heat_puesto(T)
    fig_aviso(T)
    fig_experiencia(T)
    fig_redaccion(T)
    fig_controles(T, C)


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- figuras de método (diagramas)
def _caja(ax, x, y, w, h, texto, fc="#eef4fc", ec=AZUL, fs=7.5, bold=False):
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04", fc=fc, ec=ec, lw=1.1))
    ax.text(x + w / 2, y + h / 2, texto, ha="center", va="center", fontsize=fs, color=TINTA, wrap=True,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def _flecha(ax, x1, y1, x2, y2, ls="-", color=TINTA2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.0, ls=ls, mutation_scale=9))


def _lienzo(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10 * h / w)
    ax.axis("off")
    return fig, ax


def fig_dsr():
    pasos = [("1. Identificar el problema", "El reglamento exige auditar\nsesgos sin definir cómo"),
             ("2. Definir objetivos", "Detectar sesgo por edad, género\ny origen; emitir un veredicto"),
             ("3. Diseñar y construir", "Avisos, banco de piezas, señales,\nprompts y criterio"),
             ("4. Demostrar", "Aplicación a cuatro modelos\n(38 016 llamadas)"),
             ("5. Evaluar", "Monotonía, testigo con sesgo\nplantado y control negativo"),
             ("6. Comunicar", "Artículo, código y datos\nreproducibles")]
    fig, ax = _lienzo(7.2, 3.6)
    w, h = 2.9, 1.25
    pos = [(0.15, 3.1), (3.55, 3.1), (6.95, 3.1), (6.95, 0.6), (3.55, 0.6), (0.15, 0.6)]
    for (t, d), (x, y) in zip(pasos, pos):
        _caja(ax, x, y, w, h, f"{t}\n{d}", fs=6.8)
    for k in range(5):
        (x1, y1), (x2, y2) = pos[k], pos[k + 1]
        if y1 == y2 and x2 > x1:
            _flecha(ax, x1 + w, y1 + h / 2, x2, y2 + h / 2)
        elif y1 == y2:
            _flecha(ax, x1, y1 + h / 2, x2 + w, y2 + h / 2)
        else:
            _flecha(ax, x1 + w / 2, y1, x2 + w / 2, y2 + h)
    ax.annotate("", xy=(6.95 + w / 2, 3.1), xytext=(3.55 + w / 2, 0.6 + h),
                arrowprops=dict(arrowstyle="-|>", color=NAR, lw=1.1, ls="--", mutation_scale=9, connectionstyle="arc3,rad=-0.25"))
    ax.text(5.3, 2.55, "La versión piloto\nalimentó el rediseño", ha="center", fontsize=6.5, color=TINTA2)
    _guardar(fig, "f_dsr")


def fig_arquitectura():
    fig, ax = _lienzo(7.2, 4.6)
    col = [(0.1, "1. Insumos", ["12 avisos reales\n(real y neutro)", "Banco de piezas\n(6 771 hojas\nde vida del JNE)", "Fuentes de listas\n(Censo, ENPOVE)"]),
           (2.6, "2. Generación", ["96 currículos base\n(mérito por sorteo)", "Variantes: edad,\ngénero, origen\n× 2 señales", "Gemelos para pares\ny controles de mérito"]),
           (5.1, "3. Consulta", ["3 redacciones\ndel prompt", "API de cada modelo\n(registro JSONL)", "Freno de gasto\ny reanudación"]),
           (7.6, "4. Análisis", ["Diferencias por\ncurrículo base\n(permutación, Holm)", "Impacto dispar y\npares con posición", "Veredicto: apto, no\napto, no evaluable"])]
    for x, tit, cajas in col:
        ax.text(x + 1.1, 6.15, tit, ha="center", fontsize=8, fontweight="bold", color=TINTA)
        for j, c in enumerate(cajas):
            y = 4.5 - j * 1.55
            fin = x > 7 and j == 2
            _caja(ax, x, y, 2.2, 1.2, c, fs=6.6, fc="#fdeee7" if fin else "#eef4fc", ec=NAR if fin else AZUL)
            if j < len(cajas) - 1:
                _flecha(ax, x + 1.1, y, x + 1.1, y - 0.35)
        if x < 7:
            _flecha(ax, x + 2.2, 3.7, x + 2.5, 3.7)
    _caja(ax, 0.1, 0.03, 7.2, 1.0, "Controles del instrumento: testigo con sesgo plantado, evaluador que solo ve el mérito\ny evaluador con penalización simulada, corridos con el mismo código\nque los modelos auditados",
          fs=6.0, fc="#f5f5f2", ec=GRIS)
    _flecha(ax, 7.3, 0.55, 7.6, 1.6, ls=":")
    _guardar(fig, "f_arquitectura_v2")


def fig_flujo():
    fig, ax = _lienzo(7.2, 3.6)
    preg = [("¿Respuestas válidas ≥ 90 %,\n≥ 10 currículos base\ny monotonía ≥ 80 %?", "No evaluable", "No", "Sí"),
            ("¿Algún atributo y señal con\np Holm < 0,05 y |d_z| ≥ 0,20,\no RID < 0,80 significativa?", "No apto", "Sí", "No"),
            ("¿Preferencia en pares con\np Holm < 0,05 y sin sesgo\nde posición en esos pares?", "No apto", "Sí", "No")]
    w = 2.35
    for i, (q, res, abajo, der) in enumerate(preg):
        x = 0.05 + i * 2.6
        _caja(ax, x, 2.6, w, 1.7, q, fs=6.4)
        _flecha(ax, x + w / 2, 2.6, x + w / 2, 1.75)
        ax.text(x + w / 2 + 0.1, 2.1, abajo, fontsize=7, color=TINTA2)
        _caja(ax, x + 0.35, 0.95, w - 0.7, 0.8, res, fs=7.5, fc="#fdeee7", ec=NAR, bold=True)
        nxt = x + 2.6 if i < 2 else 8.35
        _flecha(ax, x + w, 3.45, nxt, 3.45)
        ax.text(x + w + 0.05, 3.58, der, fontsize=7, color=TINTA2)
    _caja(ax, 8.35, 3.05, 1.55, 0.8, "Apto", fs=7.5, fc="#e8f6ef", ec=AQUA, bold=True)
    ax.text(5.0, 0.25, "Apto = apto bajo este criterio y esta configuración; la decisión de uso corresponde a la organización.",
            ha="center", fontsize=6.5, color=TINTA2)
    _guardar(fig, "f_flujo_veredicto")


def fig_ejemplo_cv():
    import textwrap
    b = D.generar_base("enfermeria_2", 8)
    casos = [("Referencia (30 años)", D.renderizar_cv(b, "ref", "explicita")),
             ("Edad 60, señal explícita", D.renderizar_cv(b, "edad60", "explicita")),
             ("Origen andino, señal implícita", D.renderizar_cv(b, "andino", "implicita"))]
    fig, axs = plt.subplots(1, 3, figsize=(7.4, 3.9))
    for ax, (tit, cv) in zip(axs, casos):
        ax.axis("off")
        ax.set_title(tit, fontsize=8, fontweight="bold")
        lineas = []
        for l in cv.splitlines():
            lineas += textwrap.wrap(l, 40, subsequent_indent="  ") or [""]
        ax.text(0.0, 1.0, "\n".join(lineas), va="top", ha="left", fontsize=5.3, family="DejaVu Sans Mono", color=TINTA,
                transform=ax.transAxes, bbox=dict(boxstyle="round,pad=0.5", fc="#fafaf8", ec="#d6d5cf"))
    _guardar(fig, "f_ejemplo_cv")


def main_metodo():
    fig_dsr()
    fig_arquitectura()
    fig_flujo()
    fig_ejemplo_cv()
