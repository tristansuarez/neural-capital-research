"""
registro.py — Valoración de los registros en vivo (forward-tests), común a todos.
=================================================================================
Regla única, sin información del futuro: lo que se registra se COMPRA al cierre de la
primera sesión que termina después de haberlo registrado, y se mantiene hasta la
entrada de la selección siguiente. Precios ajustados por dividendos, también para el
rival. Si una elegida no tiene precio, se dice cuál es; no se rellena ni se calla.

Hasta enero de 2027 cada registro se valoraba con los precios de su propio CSV, y una
minera que salía de la selección al mes siguiente dejaba de contar: no estaba su
precio de salida. Precisamente las que peor lo habían hecho desaparecían de la cuenta.
"""
from __future__ import annotations
import datetime as dt

import numpy as np
import pandas as pd

import estadistica as es

SPREAD_FIN = 0.005        # lo apalancado paga el tipo corto + 50 pb
MESES_PARA_MEDIR = 24     # antes de esto no se calcula ningún p-valor


def sesion_entrada(registrado, sesiones):
    """Primera sesión que CIERRA (16:00 de Nueva York) después del instante de registro."""
    t = pd.Timestamp(registrado)
    t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert("America/New_York")
    dia = pd.Timestamp(t.date())
    if t.hour >= 16:
        dia += pd.Timedelta(days=1)
    post = sesiones[sesiones >= dia]
    return post[0] if len(post) else None


def precios(tickers, desde, sintetico=False):
    """Cierres diarios ajustados desde unos días antes de la primera entrada."""
    tickers = sorted(set(tickers))
    ini = (pd.Timestamp(desde) - pd.Timedelta(days=10)).date()
    if sintetico:
        idx = pd.bdate_range(ini, dt.date.today())
        rng = np.random.default_rng(5)
        return pd.DataFrame({t: 50 * np.exp(np.cumsum(rng.normal(3e-4, 0.02, len(idx)))) for t in tickers}, idx)
    import yfinance as yf
    df = yf.download(tickers, start=ini.isoformat(), auto_adjust=True, progress=False,
                     group_by="ticker", threads=True)
    out = {}
    for t in tickers:
        try:
            s = pd.to_numeric(df[t]["Close"], errors="coerce").dropna()
            if len(s):
                out[t] = s
        except Exception:
            continue
    px = pd.DataFrame(out).sort_index()
    # Un festivo puede llegar como una fila que solo traen los futuros o las divisas, o repetida.
    return px[px.index.dayofweek < 5]


def valorar(tramos, px, rf_d, coste_pct=0.05):
    """`tramos`: [(fecha de entrada, {ticker: peso})] en orden. Devuelve (curva diaria que empieza
    en 1 en la primera entrada, lista de huecos). Peso total < 1: el resto cobra el tipo corto;
    > 1: la diferencia lo paga, con recargo."""
    curva, huecos, valor, antes = {}, [], 1.0, {}
    p = px.ffill()
    for k, (ini, pesos) in enumerate(tramos):
        fin = tramos[k + 1][0] if k + 1 < len(tramos) else p.index[-1]
        faltan = [t for t in pesos if t not in p or not np.isfinite(p.at[ini, t])]
        huecos += [(ini, t) for t in faltan]
        vivos = {t: w for t, w in pesos.items() if t not in faltan}
        if not vivos:
            continue
        esc = sum(pesos.values()) / sum(vivos.values())      # el peso que falta se reparte
        w = {t: v * esc for t, v in vivos.items()}
        rota = sum(abs(w.get(t, 0) - antes.get(t, 0)) for t in set(w) | set(antes))
        valor *= 1.0 - rota * coste_pct / 100.0
        dias = p.index[(p.index >= ini) & (p.index <= fin)]
        caja = 1.0 - sum(w.values())
        tipo = rf_d.reindex(dias).ffill().fillna(0.0) + (SPREAD_FIN / 252.0 if caja < 0 else 0.0)
        tipo.iloc[0] = 0.0
        serie = sum(x * p.loc[dias, t] / p.at[ini, t] for t, x in w.items()) + caja * (1.0 + tipo).cumprod()
        for d, v in (valor * serie).items():
            curva[d] = float(v)
        antes = {t: float(x * p.at[dias[-1], t] / p.at[ini, t] / serie.iloc[-1]) for t, x in w.items()}
        valor *= float(serie.iloc[-1])
    return pd.Series(curva).sort_index(), huecos


def por_tramos(curva, entradas):
    """Retorno (%) de una curva entre entradas consecutivas; el último tramo sigue abierto."""
    cortes = [d for d in entradas if d in curva.index]
    if curva.index[-1] > cortes[-1]:
        cortes.append(curva.index[-1])
    return [(a, b, (curva[b] / curva[a] - 1.0) * 100.0) for a, b in zip(cortes, cortes[1:])]


def puntos_curva(s, max_puntos=260):
    paso = max(1, len(s) // max_puntos)
    s = s.iloc[::-paso].iloc[::-1]
    return [{"fecha": d.strftime("%Y-%m-%d"), "valor": round(float(v), 4)} for d, v in s.items()]


def significancia(difs_mes, que):
    """Con menos de dos años de registro no se finge precisión: se dice cuánto falta."""
    r = es.boot_media(difs_mes, bloque=3, minimo=MESES_PARA_MEDIR)
    if r:
        return {"p_valor": r["p"], "ic90": r["ic"], "etiqueta": f"diferencia mensual frente a {que} (pts)"}
    return {"p_valor": None, "ic90": None, "pendiente": True,
            "etiqueta": f"{len(difs_mes)} de los {MESES_PARA_MEDIR} meses mínimos para medir la significación"}
