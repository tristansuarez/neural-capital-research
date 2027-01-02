"""
Capa de datos del laboratorio.

Descarga precios de cierre diarios de Yahoo Finance (yfinance). Si falla, usa la ultima
copia buena guardada en data_cache y lo dice. Hasta enero de 2027 habia un segundo intento en
Stooq, pero esa web exige ahora un navegador que resuelva una prueba: llevaba tiempo sin servir.

Nota: en GitHub Actions hay salida a internet libre, asi que aqui funcionara.
En entornos con red restringida usa cargar_sinteticos() para probar el motor.

La cache solo se sustituye por una serie que no sea peor: si Yahoo devuelve un historico
truncado se usa la cache y queda anotado en AVISOS, que run_lab publica en la web.
"""

from __future__ import annotations
import os
import time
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


def cargar_activo(nombre: str, anos: int | None = None) -> pd.Series:
    """Carga un activo: Yahoo y, si no responde bien, la copia guardada."""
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
    if _truncada(s, guardada):                      # Yahoo falla a ratos: un segundo intento suele bastar
        time.sleep(3)
        s = _desde_yahoo(cfg["yahoo"], anos)
    if _truncada(s, guardada):
        s = None
        if guardada is not None:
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
    """¿La descarga trae claramente menos historia, o acaba antes, que la copia que ya teníamos?"""
    if s is None or len(s) == 0:
        return True
    return guardada is not None and (len(s) < 0.9 * len(guardada) or s.index[-1] < guardada.index[-1])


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
    d = d[buena]
    if "Volume" in d and len(d) > 2:          # precio suelto de un día sin negociación, a más de un 10% de la víspera y del día siguiente
        x = np.log(d["Close"].astype(float))
        a, b = x - x.shift(1), x - x.shift(-1)
        suelto = (d["Volume"] == 0) & (np.minimum(a.abs(), b.abs()) > 0.10) & (np.sign(a) == np.sign(b))
        if suelto.any():
            print(f"  {nombre}: {int(suelto.sum())} vela(s) sin negociación y con un precio imposible, descartadas")
            d = d[~suelto]
    return d


def agrupa(d, cada, hoy=None):
    """Velas semanales («S») o mensuales («M») a partir de las diarias. El periodo en curso no cuenta: una
    vela a medias puede dibujar una figura que desaparece al cerrarse."""
    per = d.index.tz_localize(None).to_period({"S": "W-FRI", "M": "M"}[cada]) if d.index.tz is not None else d.index.to_period({"S": "W-FRI", "M": "M"}[cada])
    como = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Adj Close": "last", "Volume": "sum"}
    g = d.groupby(per).agg({k: v for k, v in como.items() if k in d})
    g.index = pd.DatetimeIndex(pd.Series(d.index, index=d.index).groupby(per).last().values)      # fecha de su última sesión
    fin = per[-1].end_time.date()
    return g.iloc[:-1] if (hoy or dt.date.today()) <= fin else g


def descargar_ohlcv(tickers, desde=None, lote=40, cotizado=False, **kw):
    """{ticker: DataFrame OHLCV} en descargas por lotes: una petición por cada 40 valores en vez de una
    por valor. Los que fallan en el lote se reintentan una vez de uno en uno.

    Por defecto, precios ajustados por dividendos. Con `cotizado=True`, los que se ven en pantalla (con
    los desdoblamientos corregidos, pero sin descontar dividendos) más la columna «Adj Close» para
    medir rentabilidades."""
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
            df = yf.download(trozo, start=desde, auto_adjust=not cotizado, progress=False,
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
            guarda(tk, yf.download(tk, start=desde, auto_adjust=not cotizado, progress=False, **kw))
        except Exception:
            pass
    return out
