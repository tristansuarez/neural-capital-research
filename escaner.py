#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
escaner.py — Registro diario de compras KONCORDE V3 en el S&P 500.
==================================================================
Calcula el indicador (Blai5, con el régimen de Fosback) en la última sesión y apunta cada
compra nueva en senales_log.csv, para medir a futuro si funciona sin sesgo de supervivencia.
No avisa a nadie: la señal no ha demostrado ventaja. Su resultado se ve en la web.

    python escaner.py              ensayo: calcula e imprime
    python escaner.py --guardar    apunta las compras nuevas
NO es asesoramiento financiero.
"""

import argparse
import functools
import logging
import sys

import numpy as np
import pandas as pd

# Silenciar los avisos de yfinance por tickers deslistados (ANSS, WBA, etc.)
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

try:
    import yfinance as yf
except ImportError:
    sys.exit("Falta yfinance. Instala con: pip install yfinance pandas numpy")

LOG_CSV = "senales_log.csv"
ORIGINAL = "fórmula de Blai5"      # columna «origen»: las anteriores son de la variante propia

# NASDAQ-100 (lista de partida; los componentes cambian con el tiempo).
NASDAQ100 = [
    "AAPL","MSFT","NVDA","AMZN","META","GOOGL","GOOG","TSLA","AVGO","COST",
    "PEP","NFLX","ADBE","AMD","CSCO","TMUS","INTC","CMCSA","QCOM","INTU",
    "AMGN","TXN","HON","AMAT","ISRG","BKNG","SBUX","MDLZ","ADI","GILD",
    "ADP","VRTX","REGN","LRCX","MU","PANW","SNPS","CDNS","MELI","PYPL",
    "ASML","KLAC","CRWD","MAR","ABNB","ORLY","CSX","CTAS","NXPI","FTNT",
    "WDAY","CHTR","MNST","ADSK","PCAR","PAYX","ROP","CPRT","ODFL","KDP",
    "MRVL","DXCM","AEP","FAST","ROST","BKR","KHC","EA","CEG","VRSK",
    "EXC","CTSH","XEL","DDOG","TTD","GEHC","IDXX","CCEP","ZS","ANSS",
    "ON","TEAM","DLTR","WBD","BIIB","ILMN","MDB","WBA","ARM","SMCI",
    "LULU","PDD","FANG","TTWO","GFS","SIRI","MRNA","LCID","ENPH","ALGN",
]

# Lista de respaldo del S&P 500 (grandes valores por sector). Se usa SOLO si la
# descarga de la lista actualizada desde Wikipedia falla, para que el bot nunca
# se quede sin universo que escanear.
SP500_FALLBACK = NASDAQ100 + [
    "JPM","V","JNJ","WMT","PG","XOM","HD","KO","CVX","MRK","BAC","DIS","MCD",
    "ABBV","LLY","UNH","MA","PFE","TMO","ABT","CRM","ACN","WFC","DHR","LIN",
    "NKE","TXN","NEE","PM","RTX","UNP","LOW","SPGI","GS","CAT","IBM","BA",
    "GE","MMM","AXP","BLK","ELV","DE","LMT","SYK","C","MDT","CB","MO","CI",
    "SO","DUK","BMY","UPS","T","VZ","CVS","TGT","CL","GD","NOC","USB","PNC",
    "MS","SCHW","BX","TFC","COF","AIG","MET","PRU","TRV","ALL","F","GM",
    "EOG","SLB","PSX","MPC","VLO","OXY","WMB","KMI","D","AEP","SRE","PEG",
    "ED","EIX","DOW","DD","NEM","FCX","APD","SHW","ECL","EMR","ETN","ITW",
    "PH","ROK","CMI","FDX","NSC","WM","RSG","MMC","AON","ICE","CME","PGR",
    "AFL","HUM","CNC","ZTS","BDX","BSX","EW","HCA","DVA","A","IQV","RMD",
]


def corto(nombre):
    """«Alphabet Inc. (Class A)» -> «Alphabet»."""
    import re
    nombre = re.sub(r"\s*\(.*?\)", "", nombre)
    return re.sub(r",?\s+(Inc\.?|Corporation|Corp\.?|Company|Co\.?|plc|PLC|Ltd\.?|Limited|N\.V\.|S\.A\.|& Co\.?|Group|Holdings?)$", "", nombre).strip()


@functools.lru_cache(maxsize=1)          # una sola petición a Wikipedia por ejecución
def tabla_sp500():
    """[(ticker, nombre, sector)] del S&P 500 según Wikipedia. Si falla, la lista de respaldo, sin nombres."""
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    try:
        import io
        import requests
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, timeout=30)
        r.raise_for_status()
        t = next(x for x in pd.read_html(io.StringIO(r.text)) if "Symbol" in x.columns and "Security" in x.columns)
        # yfinance usa "-" en vez de "." para las acciones de clase (BRK.B -> BRK-B)
        filas = [(str(a).replace(".", "-"), str(b), str(c)) for a, b, c in zip(t["Symbol"], t["Security"], t["GICS Sector"])]
        if len(filas) > 400:
            return filas
    except Exception as e:
        print(f" No se pudo obtener la lista de Wikipedia ({e}). Usando respaldo.")
    return [(t, t, "") for t in SP500_FALLBACK]


def obtener_sp500():
    return [t for t, _n, _s in tabla_sp500()]


# --------------------------- Indicadores --------------------------- #
def rsi(s, n=14):
    d = s.diff(); g = d.clip(lower=0.0); l = -d.clip(upper=0.0)
    ag = g.ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    al = l.ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + ag / al.replace(0, np.nan))


def mfi(h, l, c, v, n=14):
    tp = (h + l + c) / 3.0; flow = tp * v
    pos = flow.where(tp > tp.shift(1), 0.0).rolling(n).sum()
    neg = flow.where(tp < tp.shift(1), 0.0).rolling(n).sum()
    return 100 - 100 / (1 + pos / neg.replace(0, np.nan))


def stoch_k(h, l, c, n=21):
    ll = l.rolling(n).min(); hh = h.rolling(n).max()
    return 100 * (c - ll) / (hh - ll).replace(0, np.nan)


def boll_pct(c, n=25, k=2.0):
    mid = c.rolling(n).mean(); sd = c.rolling(n).std()
    return (c - (mid - k * sd)) / (2 * k * sd).replace(0, np.nan) * 100


def nvi_pvi(c, v):
    ret = c / c.shift(1)
    pvi = 1000.0 * ret.where(v > v.shift(1), 1.0).fillna(1.0).cumprod()
    nvi = 1000.0 * ret.where(v < v.shift(1), 1.0).fillna(1.0).cumprod()
    return nvi, pvi


def koncorde_propio(df):
    """La variante que se registró entre junio y diciembre de 2026. NO es el KONCORDE de Blai5: cambiaba los
    pesos, usaba medias de 9 en vez de 15 y no suavizaba el estocástico. Se conserva solo para cerrar y medir
    con su propia regla las señales que dio."""
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    marron = (rsi(c) + mfi(h, l, c, v) + stoch_k(h, l, c) + boll_pct(c)) / 4.0 - 50.0
    return _con_volumen(df, marron, marron.ewm(span=15, adjust=False).mean(), 9)


def koncorde(df):
    """KONCORDE de Blai5, con sus periodos: RSI 14 y Bollinger 25 sobre el precio medio de la vela, MFI 14,
    estocástico 21 suavizado 3, y medias de 15. marrón = (RSI + MFI + Bollinger + estocástico/3) / 2."""
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    tp = (df["Open"] + h + l + c) / 4.0
    estoc = (100 * (tp - l.rolling(21).min()) / (h.rolling(21).max() - l.rolling(21).min()).replace(0, np.nan)).rolling(3).mean()
    boll = (tp - tp.rolling(25).mean()) / (4 * tp.rolling(25).std(ddof=0)).replace(0, np.nan) * 100      # ancho = 2 x 2 desviaciones
    marron = (rsi(tp) + mfi(h, l, c, v) + boll + estoc / 3.0) / 2.0
    out = _con_volumen(df, marron, marron.ewm(span=15, adjust=False).mean(), 15)
    out["verde"] = out["verde"] + marron
    return out


def _con_volumen(df, marron, media, m, w=90):
    """Añade las curvas de volumen: azul (NVI, manos fuertes) y verde (PVI, manos débiles)."""
    nvi, pvi = nvi_pvi(df["Close"], df["Volume"])
    def osc(x):
        s = x.ewm(span=m, adjust=False).mean()
        return (x - s) * 100 / (s.rolling(w).max() - s.rolling(w).min()).replace(0, np.nan)
    return df.assign(azul=osc(nvi), verde=osc(pvi), marron=marron, media=media)


# --------------------------- Régimen Fosback --------------------------- #
def regimen_alcista(inicio):
    idx = yf.download("^GSPC", start=inicio, auto_adjust=True, progress=False)
    if isinstance(idx.columns, pd.MultiIndex):
        idx.columns = idx.columns.get_level_values(0)
    if idx.empty:
        return None
    nvi, _ = nvi_pvi(idx["Close"], idx["Volume"])
    return (nvi > nvi.rolling(252).mean())


# --------------------------- Registro CSV (forward-test) --------------------------- #
def registrar(senales):
    """Guarda las senales que no estaban y devuelve SOLO esas."""
    import avisos
    ya = {(r.get("ticker"), r.get("fecha")) for r in avisos.leer(LOG_CSV)}
    nuevas = [s for s in senales if (s["ticker"], s["fecha"]) not in ya]
    avisos.anexar(LOG_CSV, ["ticker", "fecha", "precio", "azul", "verde", "registrado", "origen"],
                  [[s["ticker"], s["fecha"], f"{s['precio']:.4f}", f"{s['azul']:.2f}", f"{s['verde']:.2f}",
                    avisos.ahora(), ORIGINAL] for s in nuevas])
    return nuevas


def es_senal(df, regimen):
    """V3 en la ULTIMA vela: cruce del marron sobre su media + azul>0 + verde>0 + regimen alcista."""
    m, med, azul, verde = (df[k].values for k in ("marron", "media", "azul", "verde"))
    return bool(m[-1] > med[-1] and m[-2] <= med[-2] and azul[-1] > 0 and verde[-1] > 0 and regimen)


def main():
    import avisos
    import data
    ap = argparse.ArgumentParser()
    ap.add_argument("--inicio", default="2022-01-01", help="Inicio de la ventana de calculo.")
    ap.add_argument("--tickers", nargs="*", default=None)
    ap.add_argument("--guardar", action="store_true", help="Apuntar las senales nuevas.")
    args = ap.parse_args()
    avisos.REAL = args.guardar

    tickers = args.tickers or obtener_sp500()
    regimen = regimen_alcista(args.inicio)
    if regimen is None or not len(regimen.dropna()):
        sys.exit("No se pudo descargar ^GSPC.")
    sesion, alcista = regimen.index[-1], bool(regimen.iloc[-1])
    print(f"Sesion {sesion:%Y-%m-%d} · regimen {'alcista' if alcista else 'NO alcista: V3 no dispara'}")

    datos = data.descargar_ohlcv(tickers, args.inicio)
    if len(datos) < 0.8 * len(tickers):
        sys.exit(f"Yahoo solo ha servido {len(datos)} de {len(tickers)} valores: no se publica a medias.")
    senales, atrasados = [], 0
    for tk, df in datos.items():
        if len(df) < 300:
            continue
        if df.index[-1] != sesion:
            atrasados += 1
            continue
        df = koncorde(df)
        if es_senal(df, alcista):
            u = df.iloc[-1]
            senales.append({"ticker": tk, "fecha": f"{sesion:%Y-%m-%d}", "precio": float(u["Close"]),
                            "azul": float(u["azul"]), "verde": float(u["verde"]),
                            "potencia": float(u["azul"] + u["verde"])})
    senales.sort(key=lambda s: -s["potencia"])
    nuevas = registrar(senales)
    print(f"{len(datos)} valores ({atrasados} sin la ultima vela) · {len(senales)} senales, {len(nuevas)} nuevas: "
          + (", ".join(s["ticker"] for s in nuevas) or "ninguna"))


if __name__ == "__main__":
    main()
