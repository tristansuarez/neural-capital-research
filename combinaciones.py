"""
combinaciones.py — Exprimir lo que ha funcionado, con FDR sobre TODO lo probado.
===============================================================================
Dos frentes, ambos con corrección conjunta por multiple-testing:

  A) ESTACIONALIDAD DEL ORO con historia larga. R1 (rotar al oro en agosto-
     septiembre) dio +1,4 puntos anuales pero con solo 20 años y 40 rotaciones:
     insuficiente. Aquí se usa toda la historia conjunta que dan las fuentes
     gratuitas (el futuro del oro, desde 2000) y varias ventanas de meses, con FDR.

  B) COMBINACIONES DEFENSIVAS. Lo que más ha reducido las caídas en el laboratorio es
     la gestión de riesgo (cartera permanente, rotación defensiva, momentum de
     serie temporal). Aquí se combinan entre sí para ver si se suman o se estorban.

AVISO METODOLÓGICO: probar muchas combinaciones garantiza encontrar «ganadoras»
por azar. Por eso el FDR se aplica al CONJUNTO de todas las probadas, y se reporta
cuántas se probaron. Una combinación que solo destaca sin corregir no vale nada.
NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

COSTE = 0.05
VENTANAS_MES = {
    "ago-sep": [8, 9],
    "ago-oct": [8, 9, 10],
    "may-oct": [5, 6, 7, 8, 9, 10],
    "sep": [9],
}


def _cargar_largo(sintetico=False):
    """Oro y bolsa con la máxima historia disponible. Prueba varias fuentes y se
    queda con la que dé más años; declara explícitamente cuántos consiguió."""
    if sintetico:
        rng = np.random.default_rng(53)
        n = 600
        idx = pd.date_range("1976-01-31", periods=n, freq="ME")
        return pd.DataFrame({
            "bolsa": 100 * np.exp(np.cumsum(rng.normal(0.007, 0.042, n))),
            "oro": 100 * np.exp(np.cumsum(rng.normal(0.005, 0.05, n))),
        }, index=idx)
    import yfinance as yf

    def _mejor(tickers):
        """La serie DIARIA más larga, llevada a fin de mes. La vela mensual de Yahoo para el futuro
        del oro tiene 47 meses en blanco, y con ellos se perdía un tercio de la muestra."""
        mejor = None
        for tk in tickers:
            try:
                df = yf.download(tk, period="max", interval="1d", auto_adjust=True, progress=False)
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                s = es.mensual(pd.to_numeric(df["Close"], errors="coerce").dropna())
                if mejor is None or len(s) > len(mejor):
                    mejor = s
            except Exception:
                continue
        return mejor

    bolsa = _mejor(["^GSPC", "^SPX", "SPY"])
    # IAU y GLD son ETFs (2005+); GC=F futuro (2000+); ^XAU índice minero (1983+)
    oro = _mejor(["GC=F", "GLD", "IAU"])
    if bolsa is None or oro is None:
        return None
    df = pd.DataFrame({"bolsa": bolsa, "oro": oro}).dropna()
    return df if len(df) > 200 else None


def _cargar_etfs(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(57)
        n = 3000
        idx = pd.bdate_range("2014-01-01", periods=n)
        return pd.DataFrame({tk: 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.011, n)))
                             for tk in ("SPY", "GLD", "TLT", "XLU", "XLP")}, index=idx)
    import datetime as dt
    import yfinance as yf
    inicio = (dt.date.today() - dt.timedelta(days=int(20 * 365.25))).isoformat()
    tks = ["SPY", "GLD", "TLT", "XLU", "XLP"]
    try:
        df = yf.download(tks, start=inicio, auto_adjust=True, progress=False,
                         group_by="ticker", threads=True)
    except Exception:
        return None
    out = {}
    for tk in tks:
        try:
            s = df[tk]["Close"].dropna()
            if len(s) > 1000:
                out[tk] = s
        except Exception:
            continue
    return pd.DataFrame(out).ffill() if len(out) >= 4 else None


def evaluar_combinaciones(sintetico=False):
    bloques = []
    ctrl_txt = ""

    # ---------- A) Estacionalidad del oro con historia larga ----------
    largo = _cargar_largo(sintetico)
    anios_largo = 0
    if largo is not None and len(largo) > 240:
        men = largo
        ret = men.pct_change().dropna()
        anios_largo = round(len(ret) / 12)
        bolsa, oro = ret["bolsa"], ret["oro"]
        rf, _r = es.rf_mensual(ret.index, sintetico)
        # CONTROL CLAVE: ¿es estacionalidad o simplemente que el oro subió mucho?
        # Se compara el retorno del oro en los meses "buenos" contra el oro en el
        # resto del año. Si el oro rinde igual todo el año, la ventaja de rotar no
        # es estacional: es solo que el oro subió en ese periodo.
        ctrl = []
        for etq, meses in VENTANAS_MES.items():
            m = np.isin(ret.index.month, meses)
            if m.sum() < 24 or (~m).sum() < 24:
                continue
            dif = (oro.values[m].mean() - oro.values[~m].mean()) * 100
            # unidad: el año (los meses buenos de un mismo año comparten ciclo del oro)
            r = es.boot_grupos((oro.values[m] - oro.values[~m].mean()) * 100, ret.index.year[m])
            if r:
                ctrl.append(f"<tr><td>{etq}</td><td>{oro.values[m].mean()*100:+.2f}%</td>"
                            f"<td>{oro.values[~m].mean()*100:+.2f}%</td>"
                            f"<td class='{'pos' if dif > 0 else 'neg'}'>{dif:+.2f}%</td>"
                            f"<td class='{'pos' if r['p'] <= 0.10 else 'est-obs'}'>{r['p']}</td></tr>")
        ctrl_txt = ("".join(ctrl) if ctrl else "")
        for etq, meses in VENTANAS_MES.items():
            enmes = np.isin(ret.index.month, meses)
            est = pd.Series(np.where(enmes, oro.values, bolsa.values), index=ret.index)
            est = est - (COSTE / 100.0) * pd.Series(
                np.abs(np.diff(np.concatenate([[0], enmes.astype(float)]))), index=ret.index)
            b = es.comparar(f"A · Rotar al oro en {etq} ({anios_largo} años)",
                            (f"Rotar de bolsa a oro durante {etq} y volver el resto del año, con toda la "
                             f"historia conjunta disponible: {anios_largo} años."), "#e8b23a", est, bolsa,
                            "S&P 500 sin dividendos", rf)
            if b:
                bloques.append(b)

    # ---------- B) Combinaciones defensivas ----------
    px = _cargar_etfs(sintetico)
    if px is not None and "SPY" in px.columns:
        men = es.mensual(px)
        ret = men.pct_change()
        spy = ret["SPY"]
        rf, _r = es.rf_mensual(ret.index, sintetico)
        x = (men["SPY"] - men["SPY"].rolling(10).mean()).shift(1)
        s = es.senal(x > 0, x)                          # NaN hasta que hay media de 10 meses
        def segun(dentro, fuera):
            return es.conmutar(s, dentro, fuera, COSTE)
        defens = ((ret["XLU"] + ret["XLP"]) / 2.0) if {"XLU", "XLP"} <= set(ret.columns) else None
        perm = es.cartera_fija(ret, {"SPY": 1, "GLD": 1, "TLT": 1}, coste_pct=COSTE) if {"GLD", "TLT"} <= set(ret.columns) else None

        combos = []
        if defens is not None and perm is not None:
            combos.append(("B1 · Defensivos + permanente (mitad y mitad)",
                           segun(spy, defens) * 0.5 + perm * 0.5,
                           "Combina rotación defensiva con cartera permanente al 50%."))
            combos.append(("B2 · Permanente con filtro de tendencia",
                           segun(perm, (ret["GLD"] + ret["TLT"]) / 2.0),
                           "Cartera permanente que sale de la bolsa cuando la tendencia se rompe."))
        if defens is not None and "GLD" in ret.columns:
            combos.append(("B3 · Defensivos + oro al romperse la tendencia",
                           segun(spy, (defens + ret["GLD"]) / 2.0),
                           "Al romperse la tendencia, mitad defensivos y mitad oro."))
        if perm is not None:
            combos.append(("B4 · Permanente con más peso en bolsa (50/25/25)",
                           es.cartera_fija(ret, {"SPY": 0.5, "GLD": 0.25, "TLT": 0.25}, coste_pct=COSTE),
                           "Cartera permanente menos conservadora, con la mitad en bolsa."))
        if defens is not None and "GLD" in ret.columns:
            combos.append(("B5 · Bolsa + oro fijo (75/25)",
                           es.cartera_fija(ret, {"SPY": 0.75, "GLD": 0.25}, coste_pct=COSTE),
                           "Lo más simple que existe: bolsa con una cuarta parte en oro, sin señales "
                           "ni momentos de entrada. Sirve para saber si las señales aportan algo sobre diversificar."))
            combos.append(("B6 · Defensivos+oro con estacionalidad de agosto-sep",
                           es.conmutar(s.where(~np.isin(ret.index.month, [8, 9]), 0.0).where(s.notna()),
                                       spy, (defens + ret["GLD"]) / 2.0, COSTE),
                           "Combina las dos cosas que mejor han salido: rotación defensiva con oro, "
                           "más el sesgo estacional de agosto-septiembre."))
        for nombre, est, razon in combos:
            b = es.comparar(nombre, razon, "#5fb7c4", est, spy, "S&P 500", rf)
            if b:
                bloques.append(b)

    if not bloques:
        return None

    n, favor, contra = es.cerrar_lote(bloques)
    detalle = es.detalle(bloques)
    ctrl_bloque = ""
    if ctrl_txt:
        ctrl_bloque = ("<b>¿Estacionalidad o simplemente que el oro subió?</b> Se compara el retorno "
                       "del ORO en los meses «buenos» contra el resto del año. Si rinde igual todo el "
                       "año, rotar no aporta por estacionalidad: solo se beneficia de que el oro subió."
                       "<div class='ops-scroll'><table class='ops'><thead><tr><th>Ventana</th>"
                       "<th>Oro en esos meses</th><th>Oro resto del año</th><th>Diferencia</th>"
                       f"<th>p</th></tr></thead><tbody>{ctrl_txt}</tbody></table></div><br>")
    return {
        "id": "combinaciones",
        "etiqueta": "Combinaciones y estacionalidad larga",
        "tipo": f"{len(bloques)} variantes probadas · FDR conjunto · vs comprar y mantener",
        "modelo": "combi",
        "figuras_panel": True,
        "intro": ("Dos frentes: la estacionalidad del oro con toda la historia disponible (la prueba "
                  "que le faltaba), y combinaciones de lo que más ha reducido las caídas —diversificación y "
                  "rotación defensiva—. «Ventaja» positiva = bate a comprar y "
                  "mantener." + detalle),
        "figuras": bloques,
        "n_celdas": n,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": es.texto_fdr(n, favor, contra) + (
            f" Son {len(bloques)} variantes probadas a la vez: una que destaque sin corregir no vale "
            f"nada, es la trampa que este laboratorio lleva demostrando una y otra vez."),
        "nota": (ctrl_bloque + es.NOTA_METRICAS + "Recuerda mirar CAGR, caída máxima y Sharpe además del exceso: en todo este "
                 "laboratorio, lo que ha aportado valor no ha sido predecir sino gestionar riesgo, "
                 "y eso no se ve en el exceso de retorno. No es recomendación de inversión."),
    }
