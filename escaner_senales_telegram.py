#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
escaner_senales_telegram.py
===========================
Escanea el S&P 500 buscando senales KONCORDE V3 (cruce de Blai5 + regimen de
Fosback) en la ULTIMA sesion disponible, registra cada senal en un CSV (para poder
medir a futuro si funciona, sin sesgo de supervivencia) y la PUBLICA en un canal
de Telegram (gratis).

FLUJO
-----
1. Python (determinista) calcula KONCORDE y detecta que valores dan senal HOY.
2. Cada senal NUEVA se guarda en senales_log.csv (ticker, sesion, precio, azul, verde).
3. Solo esas se publican, con lo que el registro lleva ganado o perdido frente al
   S&P 500. En festivo no hay sesion nueva y no se repite nada.

CONFIG (variables de entorno, NO escribir en el codigo)
-------------------------------------------------------
  TELEGRAM_TOKEN   token del bot de @BotFather   (export TELEGRAM_TOKEN='...')
  TELEGRAM_CHANNEL canal destino (def. @koncorde_signals)

USO
---
  python escaner_senales_telegram.py                 # solo detecta y redacta
  python escaner_senales_telegram.py --telegram      # ademas publica en el canal
  python escaner_senales_telegram.py --test-telegram # envia un mensaje de prueba y sale

HONESTIDAD
----------
El registro en vivo no muestra ventaja de esta senal sobre el S&P 500, y cada mensaje
lo dice con la cifra del dia.

NO es asesoramiento financiero.
"""

import argparse
import json
import logging
import os
import sys
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

# Silenciar los avisos de yfinance por tickers deslistados (ANSS, WBA, etc.)
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

try:
    import yfinance as yf
except ImportError:
    sys.exit("Falta yfinance. Instala con: pip install yfinance pandas numpy")

LOG_CSV = "senales_log.csv"
TG_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TG_CHANNEL = os.environ.get("TELEGRAM_CHANNEL", "@koncorde_signals")

# --- Jerarquia por POTENCIA (intensidad del indicador, NO rentabilidad esperada) ---
# La potencia = area azul (manos fuertes) + area verde (manos debiles) en la senal.
# Mide cuan intensa es la lectura del indicador, no cuanto subira el precio.
# Umbrales CALIBRADOS con una muestra real (potencias ~6 a ~43). Ajustables.
POTENCIA_ALTA = 28
POTENCIA_MEDIA = 17

# Jerarquia visual por tamano/poder: ballena > toro > pez.
EMOJI_NIVEL = {3: "🐋", 2: "🐂", 1: "🐟"}

def nivel_potencia(potencia):
    """Devuelve el nivel (3 alta, 2 media, 1 baja) segun la potencia del indicador."""
    if potencia >= POTENCIA_ALTA:
        return 3
    if potencia >= POTENCIA_MEDIA:
        return 2
    return 1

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


def obtener_sp500():
    """Obtiene la lista actualizada del S&P 500 desde Wikipedia.
    Si falla (p. ej. sin red o Wikipedia caida), devuelve la lista de respaldo."""
    url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    try:
        import io
        import requests
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        html = requests.get(url, headers=headers, timeout=30).text
        tablas = pd.read_html(io.StringIO(html))
        # yfinance usa "-" en vez de "." para acciones de clase (BRK.B -> BRK-B).
        tickers = (tablas[0]["Symbol"].astype(str)
                   .str.replace(".", "-", regex=False).tolist())
        if len(tickers) > 400:
            print(f" Lista S&P 500 obtenida de Wikipedia: {len(tickers)} valores.")
            return tickers
    except Exception as e:
        print(f" No se pudo obtener la lista de Wikipedia ({e}). Usando respaldo.")
    print(f" Usando lista de respaldo: {len(SP500_FALLBACK)} valores.")
    return SP500_FALLBACK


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


def koncorde(df):
    h, l, c, v = df["High"], df["Low"], df["Close"], df["Volume"]
    marron = (rsi(c) + mfi(h, l, c, v) + stoch_k(h, l, c) + boll_pct(c)) / 4.0 - 50.0
    media = marron.ewm(span=15, adjust=False).mean()
    nvi, pvi = nvi_pvi(c, v)
    nvim, pvim = nvi.ewm(span=9, adjust=False).mean(), pvi.ewm(span=9, adjust=False).mean()
    w = 90
    azul = (nvi - nvim) * 100 / (nvim.rolling(w).max() - nvim.rolling(w).min()).replace(0, np.nan)
    verde = (pvi - pvim) * 100 / (pvim.rolling(w).max() - pvim.rolling(w).min()).replace(0, np.nan)
    out = df.copy()
    out["azul"], out["verde"], out["marron"], out["media"] = azul, verde, marron, media
    return out


# --------------------------- Régimen Fosback --------------------------- #
def regimen_alcista(inicio):
    idx = yf.download("^GSPC", start=inicio, auto_adjust=True, progress=False)
    if isinstance(idx.columns, pd.MultiIndex):
        idx.columns = idx.columns.get_level_values(0)
    if idx.empty:
        return None
    nvi, _ = nvi_pvi(idx["Close"], idx["Volume"])
    return (nvi > nvi.rolling(252).mean())


# --------------------------- Mensaje --------------------------- #
def mensaje(senales):
    """Una linea por senal, de mas a menos intensidad, y el resultado medido del registro."""
    import avisos
    ses = avisos.fecha_es(senales[0]["fecha"])
    n = len(senales)
    lineas = [f"📊 SEÑALES KONCORDE · sesión del {ses}",
              f"{n} {'valor' if n == 1 else 'valores'} · intensidad del indicador: 🐋 alta · 🐂 media · 🐟 baja", ""]
    lineas += [f"{EMOJI_NIVEL[nivel_potencia(s['potencia'])]} {s['ticker']} · {avisos.num(s['precio'], 2, False)} $"
               for s in senales]
    e = avisos.experimento("koncorde")
    v = e.get("resumen_vivo")
    if v:
        p = v.get("p")
        lineas += ["", f"📏 Registro en vivo: {avisos.num(v['difs']['koncorde'])}% frente al S&P 500 en "
                       f"{avisos.num(v['operaciones'], 0, False)} señales"
                       + ("." if p is None else ", no distinguible del azar." if p > 0.10 else
                          ", una diferencia que el azar explica mal.")]
    return "\n".join(lineas)


def trocear_con_pie(cuerpo, pie="", limite=3800):
    """Parte 'cuerpo' por lineas en trozos <= limite y pega 'pie' SIEMPRE al ultimo
    trozo (asi el enlace nunca se queda en un mensaje suelto, mida lo que mida)."""
    trozos, actual, n = [], [], 0
    for ln in cuerpo.split("\n"):
        if actual and n + len(ln) + 1 > limite:
            trozos.append("\n".join(actual))
            actual, n = [], 0
        actual.append(ln)
        n += len(ln) + 1
    if actual:
        trozos.append("\n".join(actual))
    if not trozos:
        trozos = [""]
    if pie:
        trozos[-1] = trozos[-1].rstrip() + "\n\n" + pie
    return trozos


# --------------------------- Telegram publica --------------------------- #
def enviar_telegram(texto):
    """Publica 'texto' en el canal de Telegram. Devuelve (ok, detalle)."""
    if not TG_TOKEN:
        return False, "Falta TELEGRAM_TOKEN (export TELEGRAM_TOKEN='...')."
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    datos = urllib.parse.urlencode({
        "chat_id": TG_CHANNEL,
        "text": texto,
        "disable_web_page_preview": "true",
    }).encode()
    try:
        with urllib.request.urlopen(url, data=datos, timeout=30) as resp:
            r = json.loads(resp.read().decode())
            return (r.get("ok", False), "enviado" if r.get("ok") else str(r))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
            return False, f"{e.code}: {err.get('description', '')}"
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:
        return False, str(e)


# --------------------------- Registro CSV (forward-test) --------------------------- #
def registrar(senales):
    """Guarda las senales que no estaban y devuelve SOLO esas."""
    import avisos
    ya = {(r.get("ticker"), r.get("fecha")) for r in avisos.leer(LOG_CSV)}
    nuevas = [s for s in senales if (s["ticker"], s["fecha"]) not in ya]
    avisos.anexar(LOG_CSV, ["ticker", "fecha", "precio", "azul", "verde", "registrado", "origen"],
                  [[s["ticker"], s["fecha"], f"{s['precio']:.4f}", f"{s['azul']:.2f}", f"{s['verde']:.2f}",
                    avisos.ahora(), "escáner"] for s in nuevas])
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
    ap.add_argument("--sin-modelo", action="store_true", help=argparse.SUPPRESS)   # compatibilidad
    ap.add_argument("--telegram", action="store_true", help="Publicar las senales nuevas en el canal.")
    ap.add_argument("--test-telegram", action="store_true", help="Enviar un mensaje de prueba y salir.")
    args = ap.parse_args()
    avisos.REAL = args.telegram
    if args.test_telegram:
        ok, det = enviar_telegram("✅ Bot KONCORDE conectado.")
        sys.exit(0 if ok else "FALLO: " + det)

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
    print(f"{len(datos)} valores ({atrasados} sin la ultima vela) · {len(senales)} senales, {len(nuevas)} nuevas")
    if nuevas:
        avisos.publicar(mensaje(nuevas), args.telegram)


if __name__ == "__main__":
    main()
