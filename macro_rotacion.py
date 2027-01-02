"""
macro_rotacion.py — Seis estrategias de rotación y defensa, testeadas juntas.
============================================================================
Cada una con su razón económica, formulada antes de mirar. Todas se comparan
contra comprar y mantener el S&P 500, con coste por rotación, y se corrigen
CONJUNTAMENTE por multiple-testing.

  R1. ROTACIÓN ESTACIONAL S&P ↔ ORO. Agosto-septiembre son los peores meses de la
      bolsa y de los mejores del oro. En vez de salirse (que cuesta rentabilidad),
      rotar al oro en esos meses y volver después.

  R2. CARTERA PERMANENTE. Repartir entre bolsa, oro y bonos con rebalanceo anual.
      Razón: cada activo funciona en un régimen distinto (crecimiento, inflación,
      deflación), así que la cartera aguanta cualquier escenario.

  R3. CURVA DE TIPOS. Salir de bolsa cuando la curva 10a-3m está invertida (proxy
      con ETFs de bonos: TLT/SHY). Es la señal de recesión mejor documentada.

  R4. DIFERENCIAL DE CRÉDITO. Salir cuando los bonos de alto rendimiento (HYG) se
      deterioran frente a los de calidad (LQD). Razón: el crédito anticipa el
      estrés antes que la bolsa; es un proxy público de liquidez.

  R5. FILTRO DEL DÓLAR. Reducir exposición cuando el dólar se fortalece. Razón:
      dólar fuerte drena liquidez global y perjudica a los activos de riesgo.

  R6. ROTACIÓN DEFENSIVA. Cuando la tendencia se rompe, ir a sectores defensivos
      (utilities, consumo básico) en vez de salir a liquidez.

Todo con rebalanceo mensual y coste aplicado. NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

ANOS = 20
COSTE = 0.05          # % por cambio de posición
TICKERS = ["SPY", "GLD", "TLT", "SHY", "HYG", "LQD", "UUP", "XLU", "XLP"]


def _cargar(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(41)
        n = 3200
        idx = pd.bdate_range("2013-01-01", periods=n)
        out = {}
        for tk in TICKERS:
            out[tk] = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.011, n)))
        return pd.DataFrame(out, index=idx)
    import datetime as dt
    import yfinance as yf
    inicio = (dt.date.today() - dt.timedelta(days=int(ANOS * 365.25))).isoformat()
    try:
        df = yf.download(TICKERS, start=inicio, auto_adjust=True, progress=False,
                         group_by="ticker", threads=True)
    except Exception:
        return None
    cierres = {}
    for tk in TICKERS:
        try:
            s = df[tk]["Close"].dropna()
            if len(s) > 1000:
                cierres[tk] = s
        except Exception:
            continue
    if "SPY" not in cierres:
        return None
    return pd.DataFrame(cierres).ffill()


def evaluar_macro(sintetico=False):
    px = _cargar(sintetico)
    if px is None:
        return None
    men = es.mensual(px)
    ret = men.pct_change()
    if "SPY" not in ret.columns:
        return None
    spy = ret["SPY"]
    rf, rf_resp = es.rf_mensual(ret.index, sintetico)
    bloques = []

    def pon(nombre, razon, color, est):
        bloques.append(es.comparar(nombre, razon, color, est, spy, "S&P 500", rf))

    # R1: rotación estacional S&P <-> oro (agosto y septiembre en oro)
    if "GLD" in ret.columns:
        oro = es.senal(pd.Series(np.isin(ret.index.month, [8, 9]), index=ret.index), ret["GLD"])
        pon("R1 · Rotación estacional S&P ↔ oro (ago-sep)",
            ("Agosto y septiembre son los peores meses de la bolsa y de los mejores del oro. "
             "En vez de salirse (que cuesta rentabilidad), rotar al oro esos dos meses."),
            "#e8b23a", es.conmutar(oro, ret["GLD"], spy, 2 * COSTE))

    # R2: cartera permanente (bolsa/oro/bonos), rebalanceo mensual
    if {"GLD", "TLT"} <= set(ret.columns):
        pon("R2 · Cartera permanente (bolsa + oro + bonos)",
            ("Cada activo funciona en un régimen distinto (crecimiento, inflación, deflación), "
             "así que la cartera debería aguantar cualquier escenario con menos sobresaltos."),
            "#88c0d0", es.cartera_fija(ret, {"SPY": 1, "GLD": 1, "TLT": 1}, coste_pct=COSTE))

    # R3: curva de tipos (proxy TLT vs SHY: si el largo va peor que el corto de forma
    # sostenida, la curva se aplana/invierte -> señal de recesión)
    if {"TLT", "SHY"} <= set(ret.columns):
        x = (men["TLT"] / men["TLT"].shift(12) - men["SHY"] / men["SHY"].shift(12)).shift(1)
        pon("R3 · Filtro de curva de tipos (bonos largos vs cortos)",
            ("La inversión de la curva es la señal de recesión mejor documentada. Proxy con ETFs: "
             "si los bonos largos rinden peor que los cortos, hay tensión."),
            "#6ec08a", es.conmutar(es.senal(x > 0, x), spy, rf, COSTE))

    # R4: diferencial de crédito (HYG vs LQD)
    if {"HYG", "LQD"} <= set(ret.columns):
        x = (men["HYG"] / men["HYG"].shift(6) - men["LQD"] / men["LQD"].shift(6)).shift(1)
        pon("R4 · Filtro de crédito (alto rendimiento vs calidad)",
            ("El crédito anticipa el estrés antes que la bolsa: cuando los bonos basura se "
             "deterioran frente a los de calidad, hay tensión de liquidez. Proxy público del "
             "índice de liquidez que no es accesible."),
            "#d2566a", es.conmutar(es.senal(x > 0, x), spy, rf, COSTE))

    # R5: filtro del dólar (fuera si el dólar se fortalece con fuerza)
    if "UUP" in ret.columns:
        x = (men["UUP"] / men["UUP"].shift(6) - 1.0).shift(1)
        pon("R5 · Filtro del dólar",
            ("Un dólar fuerte drena liquidez global y perjudica a los activos de riesgo. "
             "Se reduce exposición cuando el dólar se aprecia con fuerza."),
            "#b48ad6", es.conmutar(es.senal(x < 0.02, x), spy, rf, COSTE))

    # R6: rotación defensiva (a utilities/consumo básico en vez de salir)
    if {"XLU", "XLP"} <= set(ret.columns):
        x = (men["SPY"] - men["SPY"].rolling(10).mean()).shift(1)
        pon("R6 · Rotación defensiva (utilities y consumo básico)",
            ("Cuando la tendencia se rompe, en vez de salir a liquidez (que cuesta rentabilidad) "
             "rotar a sectores defensivos, que caen menos pero siguen dando algo."),
            "#5fb7c4", es.conmutar(es.senal(x > 0, x), spy, (ret["XLU"] + ret["XLP"]) / 2.0, COSTE))

    bloques = [b for b in bloques if b]
    if not bloques:
        return None

    n, favor, contra = es.cerrar_lote(bloques)
    detalle = es.detalle(bloques)

    return {
        "id": "macro_rotacion",
        "etiqueta": "Rotación y filtros macro",
        "tipo": f"{len(bloques)} estrategias · FDR conjunto · neto de costes · vs comprar y mantener",
        "modelo": "macro",
        "figuras_panel": True,
        "intro": ("Seis formas de rotar o defenderse en vez de simplemente estar dentro: "
                  "estacionalidad, diversificación, curva de tipos, crédito, dólar y sectores "
                  "defensivos. Todas comparadas contra comprar y mantener el S&P 500, con coste. "
                  "«Ventaja» positiva = bate a estar quieto." + detalle),
        "figuras": bloques,
        "n_celdas": n,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": es.texto_fdr(n, favor, contra) + (
            " El exceso de retorno no lo es todo: una estrategia puede rendir algo menos y ser "
            "preferible si reduce mucho el riesgo, y para eso está la prueba de Sharpe."),
        "nota": (es.NOTA_METRICAS + "Lo que NO se ha podido testear y conviene decir: el índice de liquidez global de "
                 "Howell es propietario; las primas de riesgo en tiempo real requieren datos de "
                 "beneficios que no tenemos; y «predecir crisis» en abstracto ya ha fallado en todas "
                 "las formas probadas en este laboratorio. Aquí se usan proxies públicos (crédito, "
                 "curva, dólar) que son lo más cercano accesible. No es recomendación de inversión."),
    }
