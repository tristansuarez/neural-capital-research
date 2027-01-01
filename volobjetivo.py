"""
volobjetivo.py — Tres hipótesis nuevas, cada una con su razón previa.
=====================================================================

  V1. VOLATILIDAD OBJETIVO. Escalar la exposición para mantener la volatilidad de
      la cartera constante: cuando el mercado se agita, reducir; cuando se calma,
      aumentar. RAZÓN: no requiere predecir dirección, solo volatilidad — y este
      laboratorio ya demostró que la volatilidad SÍ es predecible (el GARCH bate
      al modelo ingenuo en los cinco metales). Es la aplicación directa de eso. Además la volatilidad agrupa (los días agitados van
      juntos), así que la señal es persistente.

  V2. MOMENTUM ENTRE CLASES DE ACTIVO. Cada mes, mantener las 3 clases con mejor
      momentum a 12 meses de entre 9 disponibles. RAZÓN: mecanismo distinto al
      momentum de acciones individuales (que ya falló aquí). Entre clases, el
      momentum refleja flujos macro lentos —rotación de capital entre bolsa, bonos
      y materias primas— que tardan meses en completarse.

  V3. DEGRADACIÓN DE FACTORES. ¿Rinden menos los factores clásicos DESPUÉS de
      publicarse? RAZÓN: si un método se arbitra al conocerse, su retorno debería
      caer tras la fecha de publicación. Es la tesis de McLean & Pontiff (2016).
      No es una estrategia: es medir por qué las estrategias dejan de funcionar.

Todas con FDR conjunto y juzgadas por Sharpe además de retorno. NO es asesoramiento.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

ANOS = 20
COSTE = 0.05
ACTIVOS = ["SPY", "GLD", "TLT", "IEF", "VGK", "EEM", "EWJ", "VNQ", "DBC"]
VOL_OBJETIVO = 0.12      # 12% anual, típico de una cartera equilibrada


def _cargar(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(91)
        n = 3200
        idx = pd.bdate_range("2013-01-01", periods=n)
        out = {}
        for i, tk in enumerate(ACTIVOS):
            vol = 0.008 + 0.004 * (i % 3)
            out[tk] = 100 * np.exp(np.cumsum(rng.normal(0.0003, vol, n)))
        return pd.DataFrame(out, index=idx)
    import datetime as dt
    import yfinance as yf
    inicio = (dt.date.today() - dt.timedelta(days=int(ANOS * 365.25))).isoformat()
    try:
        df = yf.download(ACTIVOS, start=inicio, auto_adjust=True, progress=False,
                         group_by="ticker", threads=True)
    except Exception:
        return None
    out = {}
    for tk in ACTIVOS:
        try:
            s = df[tk]["Close"].dropna()
            if len(s) > 1000:
                out[tk] = s
        except Exception:
            continue
    return pd.DataFrame(out).dropna() if "SPY" in out and len(out) >= 4 else None


SPREAD_FIN = 0.005       # apalancarse cuesta el tipo corto + 50 pb


def evaluar(sintetico=False):
    px = _cargar(sintetico)
    if px is None:
        return None
    dia = px.pct_change()
    men = es.mensual(px)
    ret = men.pct_change().dropna(how="all")
    if "SPY" not in ret.columns or len(ret) < 80:
        return None
    spy = ret["SPY"]
    rf, _r = es.rf_mensual(ret.index, sintetico)
    bloques = []

    # --- V1: volatilidad objetivo sobre el S&P ---
    vol_real = dia["SPY"].rolling(21).std() * np.sqrt(252)
    vol_m = vol_real.resample("ME").last().shift(1)          # solo información pasada
    exposicion = (VOL_OBJETIVO / vol_m).clip(0.3, 2.0).reindex(spy.index)   # límites realistas
    camb = exposicion.diff().abs().fillna(0)
    # lo no invertido cobra el tipo corto y lo apalancado lo paga, con 50 pb de recargo
    est_v1 = (spy * exposicion + (1.0 - exposicion) * rf
              - (exposicion - 1.0).clip(lower=0) * (SPREAD_FIN / 12.0)
              - camb * (COSTE / 100.0)).dropna()
    expo_media = float(exposicion.reindex(est_v1.index).mean())
    b = es.comparar("V1 · Volatilidad objetivo (12% anual)",
              ("Escalar la exposición para mantener la volatilidad constante: reducir cuando el "
               "mercado se agita, aumentar cuando se calma. No predice dirección, solo volatilidad "
               "—y este laboratorio ya demostró que la volatilidad SÍ es predecible (el GARCH bate al "
               "modelo ingenuo en los cinco metales)—. El apalancamiento paga el tipo corto + 50 pb. "
               f"Exposición media {expo_media:.2f}× (1,0 = totalmente invertido)."),
              "#5fb7c4", est_v1, spy, "S&P 500", rf)
    if b:
        bloques.append(b)

    # --- V2: momentum entre clases de activo ---
    disp = [c for c in ACTIVOS if c in ret.columns]
    if len(disp) >= 5:
        mom = men[disp] / men[disp].shift(12) - 1.0
        filas = []
        for i in range(13, len(ret)):
            f = ret.index[i]
            señal = mom.reindex([ret.index[i - 1]])[disp]
            if señal.isna().all(axis=None):
                continue
            s = señal.iloc[0].dropna()
            if len(s) < 4:
                continue
            top = s.sort_values(ascending=False).head(3).index
            r = ret.loc[f, top].mean()
            if np.isfinite(r):
                filas.append((f, float(r) - COSTE / 100.0))
        if len(filas) > 60:
            est_v2 = pd.Series([r for _f, r in filas], index=[f for f, _r in filas])
            eq_pond = ret[disp].mean(axis=1).reindex(est_v2.index)
            b = es.comparar("V2 · Momentum entre clases de activo (top 3 de 9)",
                      ("Cada mes, mantener las 3 clases con mejor momentum a 12 meses. Mecanismo "
                       "distinto al momentum de acciones individuales (que ya falló aquí): entre "
                       "clases refleja flujos macro lentos —rotación de capital entre bolsa, bonos y "
                       "materias primas— que tardan meses en completarse."),
                      "#6ec08a", est_v2, eq_pond, "las 9 clases a partes iguales", rf)
            if b:
                bloques.append(b)

    if not bloques:
        return None

    # --- V3: degradación de factores (diagnóstico, no estrategia) ---
    # Momentum de acciones publicado en 1993 (Jegadeesh-Titman); valor en 1992
    # (Fama-French). Comparamos el momentum entre clases antes/después de 2010,
    # cuando los ETFs de factores se popularizaron y el arbitraje se hizo masivo.
    deg = ""
    try:
        if len(disp) >= 5 and len(filas) > 60:
            serie = pd.Series([r for _f, r in filas], index=[f for f, _r in filas])
            base = ret[disp].mean(axis=1).reindex(serie.index)
            ex = (serie - base) * 100
            antes = ex[ex.index < "2013-01-01"]
            despues = ex[ex.index >= "2013-01-01"]
            if len(antes) >= 24 and len(despues) >= 24:
                ra, rd = es.boot_media(antes.values), es.boot_media(despues.values)
                if ra and rd:
                    deg = (
                        "<br><br><b>V3 · ¿Se degrada el factor al popularizarse?</b> Los ETFs de "
                        "factores se masificaron hacia 2013. Si un método se arbitra al conocerse, "
                        "su ventaja debería caer después. Es la tesis de McLean &amp; Pontiff (2016), "
                        "medida aquí con datos propios."
                        "<div class='ops-scroll'><table class='ops'><thead><tr><th>Periodo</th>"
                        "<th>Ventaja mensual</th><th>IC 90%</th><th>p</th><th>meses</th></tr></thead>"
                        f"<tbody><tr><td>Antes de 2013</td>"
                        f"<td class='{'pos' if ra['m'] > 0 else 'neg'}'>{ra['m']:+.3f}%</td>"
                        f"<td class='est-obs'>{ra['ic']}</td><td>{ra['p']}</td>"
                        f"<td class='est-obs'>{ra['n']}</td></tr>"
                        f"<tr><td>Desde 2013</td>"
                        f"<td class='{'pos' if rd['m'] > 0 else 'neg'}'>{rd['m']:+.3f}%</td>"
                        f"<td class='est-obs'>{rd['ic']}</td><td>{rd['p']}</td>"
                        f"<td class='est-obs'>{rd['n']}</td></tr></tbody></table></div>"
                        f"<div class='ch-sub' style='margin-top:8px'>Diferencia: "
                        f"<b>{rd['m'] - ra['m']:+.3f}% mensual</b>. Si es claramente negativa, apoya "
                        f"la hipótesis de que el factor se arbitró al popularizarse. Ojo: con dos "
                        f"submuestras cortas, esto es indicativo, no concluyente.</div>")
    except Exception:
        deg = ""

    n, favor, contra = es.cerrar_lote(bloques)
    detalle = es.detalle(bloques)

    return {
        "id": "vol_objetivo",
        "etiqueta": "Volatilidad objetivo y momentum entre clases",
        "tipo": f"{len(bloques)} hipótesis nuevas · FDR conjunto · neto de costes",
        "modelo": "volobj",
        "figuras_panel": True,
        "intro": ("Tres hipótesis que no se habían probado en este laboratorio, cada una con su razón "
                  "económica escrita antes de medir. La primera aplica el único edge demostrado aquí "
                  "(el GARCH predice volatilidad); la segunda usa un mecanismo distinto al que ya "
                  "falló; la tercera mide por qué los métodos dejan de funcionar." + detalle),
        "figuras": bloques,
        "n_celdas": n,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": es.texto_fdr(n, favor, contra),
        "nota": (es.NOTA_METRICAS + deg + "<br>Ninguna de estas hipótesis predice la dirección del mercado. V1 escala "
                 "exposición según volatilidad (predecible), V2 sigue flujos macro lentos y V3 es un "
                 "diagnóstico. No es recomendación de inversión."),
    }
