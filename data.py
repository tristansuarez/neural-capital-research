"""
Capa de datos del laboratorio.

Descarga precios de cierre diarios. Fuente primaria Yahoo Finance (yfinance);
si falla, respaldo en Stooq (descarga CSV directa, sin clave). Cachea en disco
para no depender de la red en cada ejecucion.

Nota: en GitHub Actions hay salida a internet libre, asi que aqui funcionara.
En entornos con red restringida usa cargar_sinteticos() para probar el motor.

La cache solo se sustituye por una serie que no sea peor: si Yahoo devuelve un historico
truncado se usa la cache y queda anotado en AVISOS, que run_lab publica en la web.
"""

from __future__ import annotations
import io
import os
import datetime as dt
import numpy as np
import pandas as pd

import config

AVISOS: list[str] = []


def _desde_yahoo(ticker: str, anos: int) -> pd.Series | None:
    try:
        import yfinance as yf
    except ImportError:
        return None
    try:
        fin = dt.date.today()
        ini = fin - dt.timedelta(days=int(anos * 365.25) + 5)
        df = yf.download(ticker, start=ini.isoformat(), end=fin.isoformat(),
                         progress=False, auto_adjust=True)
        if df is None or df.empty:
            return None
        col = "Close" if "Close" in df.columns else df.columns[0]
        s = df[col].copy()
        if isinstance(s, pd.DataFrame):
            s = s.iloc[:, 0]
        s.index = pd.to_datetime(s.index)
        return s.dropna()
    except Exception:
        return None


def _desde_stooq(ticker: str) -> pd.Series | None:
    try:
        import urllib.request
        url = f"https://stooq.com/q/d/l/?s={ticker}&i=d"
        with urllib.request.urlopen(url, timeout=30) as r:
            raw = r.read().decode("utf-8")
        df = pd.read_csv(io.StringIO(raw))
        if "Close" not in df.columns or df.empty:
            return None
        df["Date"] = pd.to_datetime(df["Date"])
        return df.set_index("Date")["Close"].dropna()
    except Exception:
        return None


def cargar_activo(nombre: str, anos: int | None = None) -> pd.Series:
    """Carga un activo (cache -> Yahoo -> Stooq)."""
    anos = anos or config.ANOS_HISTORICO
    os.makedirs(config.CACHE_DIR, exist_ok=True)
    sufijo = "" if anos == config.ANOS_HISTORICO else f"_{anos}a"
    cache = os.path.join(config.CACHE_DIR, f"{nombre}{sufijo}.csv")

    cfg = config.ACTIVOS[nombre]
    guardada = None
    if os.path.exists(cache):
        try:
            guardada = pd.read_csv(cache, index_col=0, parse_dates=True).iloc[:, 0].dropna()
        except Exception:
            guardada = None

    s = _desde_yahoo(cfg["yahoo"], anos)
    if s is None or _truncada(s, guardada):
        alt = _desde_stooq(cfg["stooq"])
        if alt is not None and not _truncada(alt, guardada):
            s = alt
            _avisa(f"{nombre}: Yahoo no respondió bien; datos de Stooq.")
        elif guardada is not None:
            s = guardada
            _avisa(f"{nombre}: sin datos nuevos fiables; se usa la copia del {guardada.index[-1]:%d/%m/%Y}.")
    if s is None:
        raise RuntimeError(f"No se pudo obtener datos de '{nombre}'")

    s = s.sort_index()
    s = s[s > 0]
    s.name = nombre
    if s is not guardada:
        s.to_frame().to_csv(cache)
    return s


def _avisa(txt):
    if txt not in AVISOS:
        AVISOS.append(txt)


def _truncada(s, guardada):
    """¿La descarga trae claramente menos historia que la copia que ya teníamos?"""
    if s is None or len(s) == 0:
        return True
    return guardada is not None and len(s) < 0.9 * len(guardada)


def cargar_panel(activos: list[str], anos: int | None = None) -> pd.DataFrame:
    """Carga varios activos alineados por fecha (solo dias comunes)."""
    series = [cargar_activo(a, anos) for a in activos]
    df = pd.concat(series, axis=1).dropna()
    df.columns = activos
    return df


def cargar_sinteticos(n: int = 3000, seed: int = 1) -> pd.DataFrame:
    """
    Genera un par oro-plata COINTEGRADO sintetico para probar el motor en
    entornos sin red. La respuesta correcta es conocida: existe reversion.
    """
    rng = np.random.default_rng(seed)
    fechas = pd.bdate_range("2013-01-01", periods=n)
    # plata: paseo aleatorio en logs
    log_plata = np.cumsum(rng.normal(0, 0.012, n)) + np.log(23)
    # spread estacionario (OU) que ata el oro a la plata
    spread = np.zeros(n)
    for t in range(1, n):
        spread[t] = 0.97 * spread[t-1] + rng.normal(0, 0.01)
    beta = 1.0
    log_oro = np.log(80) + beta * log_plata + spread  # oro cointegrado con plata
    df = pd.DataFrame({"oro": np.exp(log_oro), "plata": np.exp(log_plata)},
                      index=fechas)
    return df


def limpia_ohlc(d, nombre=""):
    """Quita las velas imposibles: sin precio o con un precio cero (Yahoo las sirve a veces, sobre
    todo en valores que van a dejar de cotizar)."""
    p = d[["Open", "High", "Low", "Close"]]
    buena = p.notna().all(axis=1) & (p > 0).all(axis=1)
    ceros = int((p.notna().all(axis=1) & ~buena).sum())
    if ceros:
        print(f"  {nombre}: {ceros} vela(s) con precio cero, descartadas")
    return d[buena]


def descargar_ohlcv(tickers, desde, lote=40, **kw):
    """{ticker: DataFrame OHLCV ajustado} en descargas por lotes: una petición por cada 40 valores en
    vez de una por valor. Los que fallan en el lote se reintentan una vez de uno en uno."""
    import time
    import yfinance as yf
    tickers, out = list(dict.fromkeys(tickers)), {}

    def guarda(tk, d):
        if d is None or getattr(d, "empty", True):
            return
        if isinstance(d.columns, pd.MultiIndex):
            d = d.copy()
            d.columns = d.columns.get_level_values(0)
        d = limpia_ohlc(d, tk)
        if len(d):
            out[tk] = d

    for j in range(0, len(tickers), lote):
        trozo = tickers[j:j + lote]
        try:
            df = yf.download(trozo, start=desde, auto_adjust=True, progress=False,
                             group_by="ticker", threads=True, **kw)
        except Exception:
            df = None
        for tk in trozo:
            try:
                guarda(tk, df[tk])
            except Exception:
                pass
        time.sleep(1)
    faltan = [t for t in tickers if t not in out]
    for tk in faltan[:60]:                 # si falta medio universo, el problema es Yahoo: no insistir
        try:
            guarda(tk, yf.download(tk, start=desde, auto_adjust=True, progress=False, **kw))
        except Exception:
            pass
    return out
