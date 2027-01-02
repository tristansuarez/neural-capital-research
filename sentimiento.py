"""
sentimiento.py — Sentimiento extremo del mercado como señal CONTRARIA (VIX).
===========================================================================
Hipótesis formulada ANTES de mirar los datos (opinión contraria, Fosback):

  - Tras un MIEDO extremo  (VIX en su decil más ALTO de los últimos ~2 años),
    el S&P 500 tiende a REBOTAR en las semanas siguientes.
  - Tras una EUFORIA extrema (VIX en su decil más BAJO), tiende a CORREGIR.

Es UNA hipótesis con fundamento económico, no una expedición de pesca: acotamos
el espacio a una idea defendible, la medimos fuera de muestra como exceso sobre la
tasa base, corregimos por multiple-testing (Benjamini-Hochberg) y aceptamos el
veredicto salga como salga. NO es asesoramiento financiero.

«Ventaja» positiva = la hipótesis se cumple (el mercado sube tras miedo / baja tras
euforia), por encima de lo que hace de media.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy import stats

import data
import estadistica as es
from implied_vol import _cargar_indice

HZ = [5, 10, 21, 42, 63]
LAB = {5: "1 sem", 10: "2 sem", 21: "1 mes", 42: "2 meses", 63: "3 meses"}
W = 504          # ventana de referencia para los deciles (~2 años)
Q_ALTO = 0.90    # miedo extremo: VIX por encima del decil 90
Q_BAJO = 0.10    # euforia extrema: VIX por debajo del decil 10
GAP = 10         # separación mínima entre eventos (evita racimos)

SENALES = {
    "miedo":   (+1, "Miedo extremo (VIX alto) → rebote", "#6ec08a"),
    "euforia": (-1, "Euforia extrema (VIX bajo) → corrección", "#d2566a"),
}


def _sinteticos():
    rng = np.random.default_rng(11)
    n = 3000
    r = rng.normal(0.0003, 0.011, n)
    sp = pd.Series(100 * np.exp(np.cumsum(r)), index=pd.date_range("2010-01-01", periods=n))
    # VIX sintético: sube cuando el mercado cae (miedo), con algo de ruido
    vol20 = pd.Series(r).rolling(20).std().bfill().values * np.sqrt(252) * 100
    vix = pd.Series(np.clip(vol20 + rng.normal(0, 3, n) + 8, 6, 80), index=sp.index)
    return vix, sp


def _cargar():
    sp = data.cargar_panel(["sp500"])["sp500"]
    vix = _cargar_indice("^VIX")
    return vix, sp


def _prueba_continua(vv, p, base, W, hz=(21, 63)):
    """¿Predice el percentil del VIX de cada día el retorno futuro? {plazo: (correlación, p, bloques)}.
    Positiva = la hipótesis contraria se cumple. Las ventanas se solapan: miles de días son unas
    decenas de observaciones independientes, y con ellas se calcula la p."""
    rank = pd.Series(vv).rolling(W).apply(lambda a: float((a[:-1] < a[-1]).mean()), raw=True).values
    out = {}
    for h in hz:
        t = np.arange(W, len(vv) - h)
        t = t[np.isfinite(rank[t])]
        if len(t) < 200:
            continue
        rk, fe = rank[t], p[t + h] / p[t] - 1.0 - base[h]
        k = int(np.ceil(len(t) / (3 * h)))
        ini = np.random.default_rng(5).integers(0, len(t), size=(1500, k))
        idx = ((ini[:, :, None] + np.arange(3 * h)) % len(t)).reshape(1500, -1)
        cs = np.array([np.corrcoef(rk[i], fe[i])[0, 1] for i in idx])
        c = float(np.corrcoef(rk, fe)[0, 1])
        pv = max(es.p_dos_colas(cs), float(2 * stats.t.sf(abs(c) / cs.std(ddof=1), k - 1)))
        out[h] = (round(c, 2), round(pv, 3), k)
    return out


def backtest_sentimiento(sintetico=False):
    vix, sp = _sinteticos() if sintetico else _cargar()
    if vix is None or sp is None:
        return None
    df = pd.DataFrame({"sp": sp, "vix": vix}).dropna()
    if len(df) < W + 300:
        return None
    p = df["sp"].values
    v = pd.Series(df["vix"].values)
    n = len(df)

    hi = v.rolling(W).quantile(Q_ALTO).values
    lo = v.rolling(W).quantile(Q_BAJO).values
    base = {h: float(np.nanmean(p[h:] / p[:-h] - 1.0)) for h in HZ}

    eventos = {k: [] for k in SENALES}
    last = {k: -10 ** 9 for k in SENALES}
    vv = v.values
    for t in range(W, n):
        if not (np.isfinite(hi[t]) and np.isfinite(lo[t]) and np.isfinite(hi[t - 1])):
            continue
        # MIEDO: el VIX entra en su decil alto · EUFORIA: entra en su decil bajo
        if vv[t] > hi[t] and vv[t - 1] <= hi[t - 1] and (t - last["miedo"]) >= GAP:
            last["miedo"] = t
            eventos["miedo"].append((t, +1))
        if vv[t] < lo[t] and vv[t - 1] >= lo[t - 1] and (t - last["euforia"]) >= GAP:
            last["euforia"] = t
            eventos["euforia"].append((t, -1))

    # el calendario arranca cuando ya puede haber señal: así se compara lo comparable
    est = es.EstudioEventos(HZ, min_eventos=15)
    est.añade("sp500", np.arange(n - W), p[W:], {k: [(t - W, d) for t, d in e] for k, e in eventos.items()})
    res = est.mide()
    figs = []
    for k, (_d, nombre, color) in SENALES.items():
        pts = [es.punto(LAB[h], res[(k, h)]) for h in HZ if res.get((k, h))]
        if pts:
            figs.append({"tipo": k, "nombre": nombre, "color": color, "n_eventos": len(eventos[k]),
                         "puntos": pts})
    if not figs:
        return None
    n_celdas, favor, contra = es.cerrar_lote(figs)

    cont_txt = ""
    cont = _prueba_continua(vv, p, base, W)
    if cont:
        cont_txt = ("<br><br><b>Una prueba aparte, fuera del recuento:</b> ¿cuanto más alto el VIX, más sube la bolsa después? "
                    + "; ".join(f"a {'1 mes' if h == 21 else '3 meses'}, correlación {c:+.2f} (p = {pp}, unas {k} observaciones "
                                "independientes)" for h, (c, pp, k) in cont.items())
                    + ". En mercados simulados sin ningún efecto, esta prueba da falsos hallazgos el 18% de las veces "
                      "cuando promete un 10%: por sí sola no demuestra nada.")

    return {
        "id": "sentimiento_vix",
        "etiqueta": "Sentimiento extremo (VIX)",
        "tipo": "Opinión contraria · event study · S&P 500",
        "modelo": "sentimiento",
        "figuras_panel": True,
        "intro": ("Hipótesis contraria formulada de antemano: tras MIEDO extremo (VIX en su decil "
                  "más alto de los últimos ~2 años) el mercado tiende a rebotar; tras EUFORIA extrema "
                  "(decil más bajo), a corregir. «Ventaja» positiva = la hipótesis se cumple, por "
                  "encima de la tasa base del propio índice."),
        "figuras": figs,
        "n_celdas": n_celdas,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": (f"Se evalúan {n_celdas} combinaciones señal×horizonte. Corrigiendo por haber "
                     f"hecho tantas (Benjamini-Hochberg, FDR 10%), <b>{favor}</b> quedan a favor y "
                     f"<b>{contra}</b> en contra."),
        "nota": ("Es UNA hipótesis con fundamento (opinión contraria, Fosback), no una búsqueda a "
                 "ciegas. Aceptamos el veredicto sea cual sea. Ojo: aunque el efecto exista, suele ser "
                 "débil y comerse los costes. No es recomendación de inversión." + cont_txt),
    }


def estado_actual(sintetico=False):
    """¿Está el VIX en un extremo hoy? Devuelve dict con la señal contraria o None."""
    vix, sp = _sinteticos() if sintetico else _cargar()
    if vix is None:
        return None
    v = pd.Series(vix).dropna()
    if len(v) < W + 5:
        return None
    hi = float(v.rolling(W).quantile(Q_ALTO).iloc[-1])
    lo = float(v.rolling(W).quantile(Q_BAJO).iloc[-1])
    actual = float(v.iloc[-1])
    fecha = v.index[-1].strftime("%Y-%m-%d")
    pct = float((v.iloc[-W:] < actual).mean() * 100)
    if actual > hi:
        return {"senal": "miedo", "fecha": fecha, "vix": round(actual, 1), "percentil": round(pct),
                "lectura": "miedo extremo → sesgo contrario al alza"}
    if actual < lo:
        return {"senal": "euforia", "fecha": fecha, "vix": round(actual, 1), "percentil": round(pct),
                "lectura": "euforia extrema → sesgo contrario a la baja"}
    return {"senal": None, "fecha": fecha, "vix": round(actual, 1), "percentil": round(pct),
            "lectura": "sentimiento en zona normal"}
