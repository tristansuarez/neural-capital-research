"""
horizonte.py
============
Bloques de "ventaja segun el horizonte" para los modelos donde tiene sentido.

La pregunta es siempre la misma: ¿hasta que plazo sobrevive lo que el modelo
aporta? Donde el intervalo de confianza cruza el cero, se acabo la ventaja. El eje
cambia segun el modelo (exceso de retorno en el par y en KONCORDE; mejora de
prevision en GARCH), pero la lectura es identica.

NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es


# ======================= PAR ORO-PLATA (reversión) ======================= #
HZ_PAR = [5, 10, 21, 63, 126]
LAB_PAR = {5: "1 sem", 10: "2 sem", 21: "1 mes", 63: "3 meses", 126: "6 meses"}


def z_par(la, lb_, ventana=252):
    """Regresión móvil de un log-precio sobre otro: (beta, z del residuo de hoy), con los datos hasta cada día.

    El residuo de toda la ventana se mide con la beta de ESE día. Hasta enero de 2027 se encadenaban los
    residuos de cada día con su propia beta: como el nivel del log-precio multiplica cualquier cambio de la
    beta, la z reflejaba sobre todo esos cambios y no que los precios se hubieran separado."""
    a, b = pd.Series(np.asarray(la, float)), pd.Series(np.asarray(lb_, float))
    ma, mb = a.rolling(ventana).mean(), b.rolling(ventana).mean()
    va, vb = a.rolling(ventana).var(), b.rolling(ventana).var()
    beta = a.rolling(ventana).cov(b) / vb
    sd = np.sqrt(np.maximum(va - beta ** 2 * vb, 0.0))
    return beta.values, ((a - ma - beta * (b - mb)) / sd.where(sd > 1e-9)).values


def horizonte_par(panel, a="oro", b="plata", titulo_par="par", z_entry=1.5, lb=252, gap=5):
    """Tras una divergencia de >=z_entry sigmas, retorno de apostar a la reversión a h días."""
    df = panel.dropna()
    if not {a, b}.issubset(df.columns) or len(df) < lb + 200:
        return None
    la, lb_ = np.log(df[a].values.astype(float)), np.log(df[b].values.astype(float))
    bt, zz = z_par(la, lb_, lb)                        # solo con lo sabido cada día
    n = len(zz)

    ev, last = np.zeros(n), -10 ** 9
    for t in range(lb, n):
        if np.isfinite(zz[t]) and abs(zz[t]) >= z_entry and (t - last) >= gap:
            ev[t] = -np.sign(zz[t]); last = t          # apuesta a que el spread vuelve

    puntos = []
    for h in HZ_PAR:
        # P&L de lo que de verdad se abre en t: dos patas con la beta CONGELADA en la entrada, por
        # unidad de capital bruto. (Antes se restaban spreads calculados con betas distintas.)
        fut = np.full(n, np.nan)
        b0 = bt[:-h]
        fut[:-h] = ((la[h:] - la[:-h]) - b0 * (lb_[h:] - lb_[:-h])) / (1.0 + np.abs(b0)) * 100.0
        r = es.prueba_eventos(ev[lb:], fut[lb:], solape=h, min_eventos=20)
        if r and r["ic"][0] is not None:
            puntos.append({"h": h, **es.punto(LAB_PAR[h], r)})
    if not puntos:
        return None
    return {
        "titulo": f"Reversión del {titulo_par} según el horizonte",
        "sub": (f"Tras una divergencia de ≥1,5σ entre {a} y {b}, retorno medio de apostar a que el "
                f"spread vuelve a su media, a cada plazo. Si la barra no toca el cero, la reversión "
                f"aporta a ese horizonte."),
        "unidad": "%",
        "puntos": puntos,
        "nota": ("Barras por encima de cero = el spread revirtió; por debajo = siguió alejándose, es decir, "
                 "apostar a la reversión perdió dinero a ese plazo. La beta queda congelada en la entrada y el "
                 "resultado se expresa por unidad de capital bruto, sin costes."),
    }


# ======================= KONCORDE (event study) ======================= #
HZ_KON = [5, 10, 21, 42, 63]
LAB_KON = {5: "1 sem", 10: "2 sem", 21: "1 mes", 42: "2 meses", 63: "3 meses"}


def horizonte_koncorde(sintetico=False, n_tickers=40, anos=8):
    """Tras una señal de compra KONCORDE, exceso de retorno del valor vs su tasa base, a h días."""
    if sintetico:
        return None
    try:
        import datetime as dt
        import yfinance as yf
        import escaner as esc
    except Exception:
        return None

    inicio = (dt.date.today() - dt.timedelta(days=int(anos * 365.25))).isoformat()
    try:
        tickers = esc.obtener_sp500()[:n_tickers]
    except Exception:
        return None
    try:
        regimen = esc.regimen_alcista(inicio)          # serie booleana (NVI del S&P)
    except Exception:
        regimen = None

    est = es.EstudioEventos(HZ_KON, min_eventos=50)
    for tk in tickers:
        try:
            df = yf.download(tk, start=inicio, auto_adjust=True, progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 300:
                continue
            k = esc.koncorde(df)
        except Exception:
            continue
        c = k["Close"].values
        marron, media = k["marron"].values, k["media"].values
        azul, verde = k["azul"].values, k["verde"].values
        fechas = k.index
        m = len(c)
        señales = []
        for i in range(1, m):
            if not (np.isfinite(marron[i]) and np.isfinite(media[i])):
                continue
            cruce = (marron[i] > media[i]) and (marron[i - 1] <= media[i - 1])
            if not (cruce and azul[i] > 0 and verde[i] > 0):
                continue
            if regimen is not None:
                try:
                    if not bool(regimen.reindex([fechas[i]], method="ffill").iloc[0]):
                        continue
                except Exception:
                    pass
            señales.append((i, +1))
        est.añade(tk, es.dias_ordinales(fechas), c, {"compra": señales})
    tickers_usados = list(est.datos)
    usados = len(tickers_usados)

    res = est.mide()
    puntos = [{"h": h, **es.punto(LAB_KON[h], res[("compra", h)])} for h in HZ_KON
              if res.get(("compra", h)) and res[("compra", h)]["ic"][0] is not None]
    if not puntos:
        return None
    return {
        "titulo": f"KONCORDE: exceso de retorno según el horizonte · backtest {anos} años",
        "sub": (f"Tras una señal de compra, retorno medio del valor frente a su tasa base, a cada "
                f"plazo ({usados} valores del S&P 500). Si la barra no toca el cero, la señal "
                f"anticipa retorno excedente a ese horizonte."),
        "unidad": "%",
        "puntos": puntos,
        "tickers": sorted(tickers_usados),
        "nota": (("Es un estudio de eventos histórico, distinto del forward-test en vivo de más arriba. ")
                 + ("El intervalo abraza el cero en todos los plazos: confirma a Fosback, las señales de "
                    "volumen a corto sobre acciones individuales no dan exceso fiable."
                    if all(p["ic_lo"] <= 0 <= p["ic_hi"] for p in puntos) else
                    "Algún plazo no abraza el cero; ojo, son varias pruebas a la vez y esta vista no "
                    "lleva corrección por multiplicidad.")),
    }
