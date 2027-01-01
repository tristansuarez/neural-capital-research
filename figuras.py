"""
figuras.py — Detección de figuras técnicas + backtest honesto (event study).
============================================================================
Recorre una muestra del S&P 500 (velas diarias), detecta figuras de chartismo con
REGLAS FIJAS (pivotes, pendientes, tolerancias) y, para cada tipo, mide fuera de
muestra el retorno tras la ruptura frente a la tasa base del propio valor, a varios
horizontes. Igual que el event-study de KONCORDE, pero con figuras de gráfico.

Honestidad por delante:
  - Reglas geométricas fijas y reproducibles, no "ojo" subjetivo. No coincidirán
    exactamente con lo que dibujaría una persona, pero son objetivas y sin sesgo.
  - Cada figura se mide como EXCESO sobre la tasa base del valor, y orientada a su
    dirección: una figura alcista "funciona" si el precio sube; una bajista, si baja.
  - Se corrige por MULTIPLE-TESTING (Benjamini-Hochberg, FDR): se prueban muchas
    figuras x horizontes a la vez, así que algo "sale significativo" solo por azar.
    Sin esa corrección, el resultado engaña.
  - La literatura y nuestro propio KONCORDE anticipan que casi ninguna figura tendrá
    edge fiable. Esto lo MIDE, no lo promete.

NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

HZ_FIG = [5, 10, 21, 42, 63]
LAB_FIG = {5: "1 sem", 10: "2 sem", 21: "1 mes", 42: "2 meses", 63: "3 meses"}

# Horizontes intradía (en velas de 1 hora; ~6,5 velas por sesión)
HZ_FIG_INTRA = [3, 7, 14, 35, 70]
LAB_FIG_INTRA = {3: "½ día", 7: "1 día", 14: "2 días", 35: "1 sem", 70: "2 sem"}

# Horizontes mensuales (en velas de 1 mes)
HZ_FIG_MENSUAL = [1, 2, 3, 6, 12]
LAB_FIG_MENSUAL = {1: "1 mes", 2: "2 meses", 3: "3 meses", 6: "6 meses", 12: "1 año"}

# tipo -> (nombre legible, dirección por defecto, color, sesgo)
FIGURAS = {
    "ruptura_resistencia":       ("Ruptura de resistencia", +1, "#5fb7c4"),
    "ruptura_soporte":           ("Ruptura de soporte",     -1, "#d2566a"),
    "ruptura_tendencia_bajista": ("Ruptura de línea bajista (al alza)", +1, "#6ec08a"),
    "ruptura_tendencia_alcista": ("Ruptura de línea alcista (a la baja)", -1, "#d08a5a"),
    "doble_suelo":               ("Doble suelo", +1, "#b48ad6"),
    "doble_techo":               ("Doble techo", -1, "#e8b23a"),
    "compresion":                ("Compresión (squeeze)", 0, "#88c0d0"),
}


# --------------------------- detección ---------------------------
def _rupturas(h, l, c, k=5, tol=0.03, win=60, buf=0.005):
    """Genera (tipo, direccion, a, b, j, nivel_en_j): dos pivotes seguidos y la vela que rompe.

    CAUSAL: un pivote en b solo se conoce cuando han pasado k velas más, así que una ruptura
    anterior a b+k no era operable. Si el precio rompe antes de que el pivote se confirme, el
    evento se descarta (hasta enero de 2027 se contaba, y era mirar al futuro)."""
    n = len(c)
    if n < 3 * k + 10:
        return
    ph = [i for i in range(k, n - k) if h[i] == max(h[i - k:i + k + 1])]
    pl = [i for i in range(k, n - k) if l[i] == min(l[i - k:i + k + 1])]

    def primera(b, rompe):
        for j in range(b + 1, min(b + win, n)):
            if rompe(j):
                return j if j >= b + k else None
        return None

    # Doble techo / doble suelo: dos pivotes a precio similar + ruptura del cuello
    for a, b in zip(ph, ph[1:]):
        if 10 <= b - a <= win and abs(h[a] - h[b]) / h[a] < tol:
            cuello = float(l[a:b + 1].min())
            j = primera(b, lambda j: c[j] < cuello * (1 - buf))
            if j is not None:
                yield "doble_techo", -1, a, b, j, cuello
    for a, b in zip(pl, pl[1:]):
        if 10 <= b - a <= win and abs(l[a] - l[b]) / l[a] < tol:
            cuello = float(h[a:b + 1].max())
            j = primera(b, lambda j: c[j] > cuello * (1 + buf))
            if j is not None:
                yield "doble_suelo", +1, a, b, j, cuello

    # Líneas de tendencia / resistencia y soporte (par de pivotes -> recta -> ruptura)
    for a, b in zip(ph, ph[1:]):
        if 5 <= b - a <= win:
            m = (h[b] - h[a]) / (b - a)
            j = primera(b, lambda j: c[j] > (h[b] + m * (j - b)) * (1 + buf))
            if j is not None:
                yield ("ruptura_tendencia_bajista" if m < 0 else "ruptura_resistencia"), +1, a, b, j, \
                    float(h[b] + m * (j - b))
    for a, b in zip(pl, pl[1:]):
        if 5 <= b - a <= win:
            m = (l[b] - l[a]) / (b - a)
            j = primera(b, lambda j: c[j] < (l[b] + m * (j - b)) * (1 - buf))
            if j is not None:
                yield ("ruptura_tendencia_alcista" if m > 0 else "ruptura_soporte"), -1, a, b, j, \
                    float(l[b] + m * (j - b))


def detectar(h, l, c, **kw):
    """Lista de eventos (idx_ruptura, tipo, direccion)."""
    return [(j, tipo, d) for tipo, d, _a, _b, j, _n in _rupturas(h, l, c, **kw)]


def detectar_geom(h, l, c, **kw):
    """Como detectar(), pero con la geometría (en índices de vela) para dibujarla."""
    out = []
    for tipo, d, a, b, j, nivel in _rupturas(h, l, c, **kw):
        nombre, _dd, color = FIGURAS[tipo]
        fin = {"k": "break", "x": int(j), "y": float(c[j])}
        if tipo.startswith("doble"):
            v = h if tipo == "doble_techo" else l
            trazos = [{"k": "pico", "x": int(a), "y": float(v[a])},
                      {"k": "pico", "x": int(b), "y": float(v[b])},
                      {"k": "hline", "y": nivel, "x0": int(a), "x1": int(j)}, fin]
        else:
            v = h if d > 0 else l
            trazos = [{"k": "line", "x0": int(a), "y0": float(v[a]), "x1": int(j), "y1": nivel}, fin]
        out.append({"tipo": tipo, "nombre": nombre, "color": color, "dir": d, "break": int(j),
                    "trazos": trazos})
    return out


def _exportar_ticker(O, H, L, C, fechas=None, n_velas=160, max_figs=5, umbral_fuerza=40):
    """Últimas n_velas (OHLC) + figuras DECISIVAS visibles, reindexadas a la ventana.
    Solo figuras con fuerza suficiente, una por ruptura (la más fuerte) y limitadas,
    para que el gráfico se lea en vez de llenarse de líneas débiles solapadas."""
    n = len(C); s = max(0, n - n_velas)
    velas = [[round(float(O[i]), 2), round(float(H[i]), 2),
              round(float(L[i]), 2), round(float(C[i]), 2)] for i in range(s, n)]
    etiquetas = list(fechas[s:n]) if fechas is not None else None

    # una figura por barra de ruptura: nos quedamos con la más fuerte
    mejor = {}
    for f in detectar_geom(H, L, C):
        j = f["break"]
        if j < s:
            continue
        fz = fuerza_figura(H, L, C, j)
        if fz < umbral_fuerza:
            continue
        if j not in mejor or fz > mejor[j][0]:
            mejor[j] = (fz, f)

    seleccion = sorted(mejor.values(), key=lambda x: -x[0])[:max_figs]
    out = []
    for fz, f in seleccion:
        tr = []
        for t in f["trazos"]:
            t = dict(t)
            for kx in ("x", "x0", "x1"):
                if kx in t:
                    t[kx] = int(t[kx] - s)
            for ky in ("y", "y0", "y1"):
                if ky in t:
                    t[ky] = round(float(t[ky]), 2)
            tr.append(t)
        out.append({"tipo": f["tipo"], "nombre": f["nombre"], "color": f["color"],
                    "dir": f["dir"], "break": int(f["break"] - s), "fuerza": int(fz), "trazos": tr})
    out.sort(key=lambda x: x["break"])
    return {"velas": velas, "fechas": etiquetas, "figuras": out}


# --------------------------- compresión (squeeze) + fuerza ---------------------------
def _ratio_compresion(h, l, c, corto=10, largo=50):
    """Rango medio reciente (corto) / rango medio normal (largo). <1 = contraído."""
    tr = np.maximum(np.asarray(h, float) - np.asarray(l, float), 1e-9)
    s = pd.Series(tr)
    return (s.rolling(corto).mean() / s.rolling(largo).mean()).values


def eventos_compresion(h, l, c, corto=10, largo=50, thr=0.55, buf=0.005, win=40):
    """Eventos para el backtest: cuando una compresión fuerte ROMPE su rango (arriba/abajo).

    Máquina de estados, vela a vela: se arma con la primera vela comprimida, vigila ese rango
    hasta que rompe o caduca, y solo entonces puede armarse otra. (La versión anterior elegía la
    vela de partida sabiendo si acabaría rompiendo, y contaba la misma ruptura varias veces.)"""
    n = len(c)
    ratio = _ratio_compresion(h, l, c, corto, largo)
    ev, i = [], largo
    while i < n:
        if not np.isfinite(ratio[i]) or ratio[i] >= thr:
            i += 1
            continue
        alto = float(np.max(h[i - corto + 1:i + 1])) * (1 + buf)
        bajo = float(np.min(l[i - corto + 1:i + 1])) * (1 - buf)
        fin = i + win
        for j in range(i + 1, min(i + win, n)):
            if c[j] > alto or c[j] < bajo:
                ev.append((j, "compresion", +1 if c[j] > alto else -1))
                fin = max(j, i + corto)
                break
        i = fin + 1
    return ev


def radar_compresion(h, l, c, corto=10, largo=50, thr=0.60):
    """Estado ACTUAL: si el valor está fuertemente comprimido y aún DENTRO del rango
    (sin haber roto), devuelve su fuerza (0-100). Si no, None."""
    h = np.asarray(h, float); l = np.asarray(l, float); c = np.asarray(c, float)
    if len(c) < largo + corto:
        return None
    ratio = _ratio_compresion(h, l, c, corto, largo)
    if len(ratio) == 0 or not np.isfinite(ratio[-1]):
        return None
    r = float(ratio[-1])
    box_hi = float(np.max(h[-corto:])); box_lo = float(np.min(l[-corto:]))
    if r >= thr or not (box_lo <= c[-1] <= box_hi):
        return None
    return {"fuerza": round(min(100.0, 100.0 * (1.0 - r))), "ratio": round(r, 2),
            "box_hi": round(box_hi, 2), "box_lo": round(box_lo, 2)}


def fuerza_figura(h, l, c, i, lookback=20):
    """Decisión de la ruptura: tamaño del movimiento del día frente al ATR reciente (0-100)."""
    h = np.asarray(h, float); l = np.asarray(l, float); c = np.asarray(c, float)
    if i <= 0:
        return 0.0
    j0 = max(0, i - lookback)
    atr = float(np.nanmean(np.maximum(h[j0:i + 1] - l[j0:i + 1], 1e-9)))
    if atr <= 0:
        return 0.0
    return float(min(100.0, round(100.0 * abs(c[i] - c[i - 1]) / (3.0 * atr))))


# --------------------------- datos ---------------------------
def _ohlc_sintetico(seed, n=2600):
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.012, n)
    c = 100 * np.exp(np.cumsum(r))
    ruido = np.abs(rng.normal(0, 0.006, n)) * c
    h = c + ruido; l = c - ruido
    o = np.empty(n); o[0] = c[0]; o[1:] = c[:-1]      # apertura ≈ cierre anterior
    o = np.clip(o, l, h)
    return o, h, l, c


def _orden(idx):
    """Índice temporal -> segundos UTC: el calendario común de todos los valores."""
    idx = pd.DatetimeIndex(idx)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    return ((idx - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).values


def _muestra_sintetica(n_tickers=25):
    for s in range(n_tickers):
        o, h, l, c = _ohlc_sintetico(1000 + s)
        yield f"SYN{s}", (o, h, l, c, None, np.arange(len(c)))


def _muestra_real(n_tickers, anos):
    import datetime as dt
    import yfinance as yf
    import escaner_senales_telegram as esc
    inicio = (dt.date.today() - dt.timedelta(days=int(anos * 365.25))).isoformat()
    tickers = esc.obtener_sp500()[:n_tickers]
    for tk in tickers:
        try:
            df = yf.download(tk, start=inicio, auto_adjust=True, progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if df.empty or len(df) < 300:
                continue
            fechas = [d.strftime("%Y-%m-%d") for d in df.index]
            yield tk, (df["Open"].values, df["High"].values, df["Low"].values,
                       df["Close"].values, fechas, _orden(df.index))
        except Exception:
            continue


def _muestra_mensual(n_tickers=60, anos=15):
    """Velas mensuales (interval='1mo'). Pocas barras (~180 en 15 años) pero suficientes."""
    import datetime as dt
    import yfinance as yf
    import escaner_senales_telegram as esc
    inicio = (dt.date.today() - dt.timedelta(days=int(anos * 365.25))).isoformat()
    for tk in esc.obtener_sp500()[:n_tickers]:
        try:
            df = yf.download(tk, start=inicio, interval="1mo", auto_adjust=True, progress=False)
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            df = df.dropna()
            if df.empty or len(df) < 40:
                continue
            fechas = [d.strftime("%Y-%m") for d in df.index]
            yield tk, (df["Open"].values, df["High"].values, df["Low"].values,
                       df["Close"].values, fechas, _orden(df.index))
        except Exception:
            continue


def _muestra_intradia(n_tickers=60, period="2y"):
    """Velas de 1 hora por lotes (Yahoo da ~730 días de histórico horario).
    Universo y lotes acotados + pausa entre lotes para no saturar Yahoo."""
    import time
    import yfinance as yf
    import escaner_senales_telegram as esc
    tickers = esc.obtener_sp500()[:n_tickers]
    for j in range(0, len(tickers), 20):
        chunk = tickers[j:j + 20]
        df = None
        for intento in range(2):
            try:
                df = yf.download(chunk, period=period, interval="1h", group_by="ticker",
                                 auto_adjust=True, progress=False, threads=True)
                if df is not None and not df.empty:
                    break
            except Exception:
                df = None
            time.sleep(5)
        if df is None or df.empty:
            continue
        for tk in chunk:
            try:
                sub = df[tk].dropna()
                if len(sub) < 200:
                    continue
                fechas = [d.strftime("%m-%d %Hh") for d in sub.index]
                yield tk, (sub["Open"].values, sub["High"].values, sub["Low"].values,
                           sub["Close"].values, fechas, _orden(sub.index))
            except Exception:
                continue
        time.sleep(2)


# --------------------------- backtest ---------------------------
def backtest_figuras(sintetico=False, n_tickers=60, anos=10, intradia=False, mensual=False, graf=None):
    if mensual:
        hz, lab = HZ_FIG_MENSUAL, LAB_FIG_MENSUAL
        fuente = _muestra_sintetica(n_tickers=20) if sintetico else _muestra_mensual()
        id_exp, etiqueta = "figuras_mensual", "Figuras técnicas · mensual"
        tipo_txt_fmt = "Chartismo mensual · velas 1 mes · event study · {u} valores · ~15 años"
        intro_extra = (" Detección sobre velas mensuales; la ventaja se mide a horizontes de "
                       "meses a un año. Con tan pocas velas, las figuras son escasas y lentas.")
    elif intradia:
        hz, lab = HZ_FIG_INTRA, LAB_FIG_INTRA
        fuente = _muestra_sintetica(n_tickers=20) if sintetico else _muestra_intradia()
        id_exp, etiqueta = "figuras_intradia", "Figuras técnicas · intradía (1h)"
        tipo_txt_fmt = "Chartismo intradía · velas 1h · event study · {u} valores · ~2 años"
        intro_extra = (" Detección sobre velas de 1 hora; la ventaja se mide a horizontes intradía "
                       "y de pocos días. El histórico horario gratuito llega a ~2 años.")
    else:
        hz, lab = HZ_FIG, LAB_FIG
        fuente = _muestra_sintetica() if sintetico else _muestra_real(n_tickers, anos)
        id_exp, etiqueta = "figuras_tecnicas", "Figuras técnicas (S&P 500)"
        tipo_txt_fmt = "Chartismo · event study · {u} valores · backtest %d años" % anos
        intro_extra = ""

    est = es.EstudioEventos(hz)
    try:
        for _tk, (O, H, L, C, fechas, orden) in fuente:
            H = np.asarray(H, float); L = np.asarray(L, float); C = np.asarray(C, float)
            try:
                ev = detectar(H, L, C) + eventos_compresion(H, L, C)
            except Exception:
                continue
            por_tipo = {}
            for (i, tipo, d) in sorted(set(ev)):      # una ruptura cuenta una vez por tipo
                por_tipo.setdefault(tipo, []).append((i, d))
            est.añade(_tk, orden, C, por_tipo)
            if graf is not None:
                try:
                    graf[_tk] = _exportar_ticker(np.asarray(O, float), H, L, C, fechas)
                except Exception:
                    pass
    except Exception as e:
        print(f"   (figuras: {e})", flush=True)
        return None
    tickers_usados = list(est.datos)
    usados = len(tickers_usados)

    res = est.mide()
    figuras = []
    for tipo, (nombre, _dir, color) in FIGURAS.items():
        pts = [es.punto(lab[h], res[(tipo, h)]) for h in hz if res.get((tipo, h))]
        if pts:
            figuras.append({"tipo": tipo, "nombre": nombre, "color": color,
                            "n_eventos": est.n_eventos(tipo), "puntos": pts})
    if not figuras:
        return None
    n_celdas, favor, contra = es.cerrar_lote(figuras)
    return {
        "id": id_exp,
        "etiqueta": etiqueta,
        "tipo": tipo_txt_fmt.format(u=usados),
        "modelo": "figuras",
        "figuras_panel": True,
        "tickers": sorted(tickers_usados),
        "intro": ("Cada figura se detecta con reglas fijas y se mide su retorno tras la ruptura, "
                  "orientado a su dirección (alcista = sube; bajista = baja), frente a la tasa base "
                  "del valor. «Ventaja» positiva = la figura funciona en su sentido." + intro_extra),
        "figuras": figuras,
        "n_celdas": n_celdas,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": (f"Se han evaluado {n_celdas} combinaciones figura×horizonte. Tras corregir por "
                     f"multiple-testing (Benjamini-Hochberg, FDR 10%), <b>{favor}</b> sobreviven a favor "
                     f"de la figura y <b>{contra}</b> en su contra. La columna «cruda» marca lo que parece "
                     f"significativo sin corregir; la diferencia es la trampa del data mining."),
        "nota": ("Estudio de eventos histórico con reglas reproducibles. Una figura solo cuenta cuando su "
                 "último pivote ya está confirmado (cinco velas después): antes no era operable. La "
                 "significancia se mide con una prueba de rotación —todas las señales se desplazan juntas "
                 "por el calendario—, porque varias acciones que rompen el mismo día son casi un solo "
                 "dato. Universo: miembros ACTUALES del S&P 500, con el sesgo de supervivencia que eso "
                 "implica. No es recomendación de inversión."),
    }
