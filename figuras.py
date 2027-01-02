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
# Reglas tomadas de los manuales ANTES de medir nada (Murphy, caps. 4 y 5; Villahermosa, «Líneas»):
#   - Solo cuentan los giros con entidad: el precio debe retroceder 3 ATR para confirmar un techo o un
#     suelo. La fecha en que se confirma es la que se usa, nunca la del giro: no se mira al futuro.
#   - Soporte y resistencia son HORIZONTALES y necesitan al menos dos toques a la misma altura.
#   - Una línea de tendencia se traza con dos puntos, pero solo vale desde el TERCER toque, y no puede
#     atravesar el precio.
#   - Un doble techo viene de una subida previa, separa los dos techos al menos un mes y solo existe
#     cuando el precio cierra por debajo del valle que los separa. El doble suelo, al revés.
#   - Rompe un CIERRE al otro lado con un 1% de margen.
# (Hasta enero de 2027 bastaban dos picos seguidos cualesquiera: salían líneas que nadie dibujaría, y se
# llamaba «resistencia» a rectas inclinadas.)
ATR_GIRO = 3.0        # retroceso que confirma un giro, en ATR
ATR_TOQUE = 0.75      # lo que puede desviarse un toque de su línea
MARGEN = 0.01         # cierre al otro lado
MEMORIA = 250         # velas que dura viva una línea sin volver a tocarla
SEPARA = 20           # velas mínimas entre los dos techos, y de extremo a extremo de un nivel


def _atr(h, l, c, n=20):
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, prev) - np.minimum(l, prev)
    return pd.Series(tr).rolling(n, min_periods=5).mean().bfill().values


def giros(h, l, c, atr=None, mult=ATR_GIRO):
    """Techos y suelos con entidad: [(vela, precio, +1 techo / -1 suelo, vela en que se confirma)]."""
    atr = _atr(h, l, c) if atr is None else atr
    out, n = [], len(c)
    if n < 10:
        return out
    sube, ih, il = None, 0, 0
    for j in range(1, n):
        if sube is not False and h[j] >= h[ih]:
            ih = j
        if sube is not True and l[j] <= l[il]:
            il = j
        if sube is not False and j > ih and h[ih] - c[j] >= mult * atr[j]:
            out.append((ih, float(h[ih]), 1, j))
            sube, il = False, ih + 1 + int(np.argmin(l[ih + 1:j + 1]))
        elif sube is not True and j > il and c[j] - l[il] >= mult * atr[j]:
            out.append((il, float(l[il]), -1, j))
            sube, ih = True, il + 1 + int(np.argmax(h[il + 1:j + 1]))
    return out


def _rupturas(h, l, c, separa=SEPARA, memoria=MEMORIA, vivas=None):
    """Recorre las velas en orden y va soltando figuras completas: dicts con tipo, dir, vela de ruptura y
    geometría. Si se pasa la lista `vivas`, deja en ella los niveles y líneas aún sin romper."""
    h, l, c = (np.asarray(x, float) for x in (h, l, c))
    atr, n = _atr(h, l, c), len(c)
    por_vela = {}
    for g in giros(h, l, c, atr):
        por_vela.setdefault(g[3], []).append(g)
    hist = {1: [], -1: []}                    # giros confirmados de cada lado
    niveles, lineas, dobles = [], [], []
    for j in range(n):
        for (i, p, lado, _conf) in por_vela.get(j, []):
            tol = ATR_TOQUE * atr[i]
            # niveles horizontales: el giro se une a uno vivo a su altura, o abre otro
            mio = [v for v in niveles if v["lado"] == lado and abs(v["y"] - p) <= tol]
            if mio:
                v = min(mio, key=lambda v: abs(v["y"] - p))
                v["toques"].append((i, p))
                v["y"] = float(np.mean([y for _, y in v["toques"]]))
            else:
                niveles.append({"lado": lado, "y": p, "toques": [(i, p)]})
            # líneas de tendencia: suelos crecientes o techos decrecientes, con tercer toque
            for r in lineas:
                if r["lado"] == lado and abs(r["y0"] + r["m"] * (i - r["x0"]) - p) <= tol:
                    r["toques"].append((i, p))
            previos = [g for g in hist[lado] if i - g[0] <= memoria][-6:]
            mejor = None
            for a in range(len(previos)):
                for b in range(a + 1, len(previos)):
                    (x0, y0), (x1, y1) = previos[a], previos[b]
                    m = (y1 - y0) / (x1 - x0)
                    if m * lado >= 0 or i - x0 < 1.5 * separa or abs(m) * (i - x0) < ATR_GIRO * atr[i]:
                        continue                # mal inclinada, demasiado corta o casi horizontal
                    if abs(y0 + m * (i - x0) - p) > tol:
                        continue
                    t = np.arange(x0, j + 1)
                    recta = y0 + m * (t - x0)
                    fuera = (h[t] - recta) if lado > 0 else (recta - l[t])
                    if fuera.max() > ATR_TOQUE * atr[i] * 1.5:
                        continue                # atraviesa el precio
                    if mejor is None or x0 < mejor["x0"]:
                        mejor = {"lado": lado, "x0": x0, "y0": y0, "m": m, "toques": [(x0, y0), (x1, y1), (i, p)]}
            if mejor and not any(r["lado"] == lado and r["x0"] == mejor["x0"] and abs(r["m"] - mejor["m"]) < 1e-9 for r in lineas):
                lineas = [r for r in lineas if r["lado"] != lado or len(r["toques"]) > 3] + [mejor]
            # doble techo o suelo
            if hist[lado]:
                x0, y0 = hist[lado][-1]
                ini = max(0, x0 - 3 * separa)
                previa = (y0 - l[ini:x0 + 1].min()) if lado > 0 else (h[ini:x0 + 1].max() - y0)
                extremo = y0 >= h[ini:x0 + 1].max() if lado > 0 else y0 <= l[ini:x0 + 1].min()
                if separa <= i - x0 <= 6.5 * separa and abs(p - y0) / y0 <= 0.03 and extremo and previa >= 5 * atr[x0]:
                    tramo = l[x0:i + 1] if lado > 0 else h[x0:i + 1]
                    v = x0 + int(np.argmin(tramo) if lado > 0 else np.argmax(tramo))
                    dobles.append({"lado": lado, "a": (x0, y0), "v": (v, float(l[v] if lado > 0 else h[v])), "b": (i, p), "hasta": j + 3 * separa})
            hist[lado].append((i, p))
        # ¿qué rompe esta vela?
        quedan = []
        for v in niveles:
            tope = (max if v["lado"] > 0 else min)(y for _, y in v["toques"])
            if (c[j] - tope * (1 + MARGEN * v["lado"])) * v["lado"] > 0:
                if len(v["toques"]) >= 2 and v["toques"][-1][0] - v["toques"][0][0] >= separa:
                    yield {"tipo": "ruptura_resistencia" if v["lado"] > 0 else "ruptura_soporte", "dir": v["lado"], "j": j,
                           "y": v["y"], "toques": v["toques"]}
            elif j - v["toques"][-1][0] <= memoria:
                quedan.append(v)
        niveles = quedan
        rotas = [r for r in lineas if (c[j] - (r["y0"] + r["m"] * (j - r["x0"])) * (1 + MARGEN * r["lado"])) * r["lado"] > 0]
        if rotas:
            lineas = [r for r in lineas if r not in rotas]
            for lado in {r["lado"] for r in rotas}:
                r = max((r for r in rotas if r["lado"] == lado), key=lambda r: (len(r["toques"]), -r["x0"]))
                yield {"tipo": "ruptura_tendencia_bajista" if lado > 0 else "ruptura_tendencia_alcista", "dir": lado, "j": j,
                       "x0": r["x0"], "y0": r["y0"], "y1": float(r["y0"] + r["m"] * (j - r["x0"])), "toques": r["toques"]}
        lineas = [r for r in lineas if j - r["toques"][-1][0] <= memoria]
        sigue = []
        for d in dobles:
            s_, cuello = d["lado"], d["v"][1]
            if (c[j] - cuello * (1 - MARGEN * s_)) * s_ < 0:
                yield {"tipo": "doble_techo" if s_ > 0 else "doble_suelo", "dir": -s_, "j": j, "y": cuello,
                       "puntos": [d["a"], d["v"], d["b"]]}
            elif j <= d["hasta"] and (c[j] - max(d["a"][1] * s_, d["b"][1] * s_) * s_ * (1 + MARGEN * s_)) * s_ <= 0:
                sigue.append(d)
        dobles = sigue
    if vivas is not None:
        vivas += [v for v in niveles if len(v["toques"]) >= 2 and v["toques"][-1][0] - v["toques"][0][0] >= separa] + lineas


def detectar(h, l, c, **kw):
    """Lista de eventos (vela de ruptura, tipo, dirección)."""
    return [(f["j"], f["tipo"], f["dir"]) for f in _rupturas(h, l, c, **kw)]


def _trazos(f, c):
    """Geometría de una figura para dibujarla."""
    fin = {"k": "rompe", "x": int(f["j"]), "y": float(c[f["j"]]), "dir": int(f["dir"])}
    toques = [{"k": "toque", "x": int(x), "y": float(y)} for x, y in f.get("toques", [])]
    if "puntos" in f:
        pts = [*f["puntos"], (f["j"], float(c[f["j"]]))]
        return [{"k": "poli", "p": [[int(x), float(y)] for x, y in pts]},
                {"k": "nivel", "x0": int(f["puntos"][1][0]), "x1": int(f["j"]), "y": float(f["y"])}, fin]
    if "x0" in f:
        return [{"k": "linea", "x0": int(f["x0"]), "y0": float(f["y0"]), "x1": int(f["j"]), "y1": float(f["y1"])}, *toques, fin]
    return [{"k": "nivel", "x0": int(f["toques"][0][0]), "x1": int(f["j"]), "y": float(f["y"])}, *toques, fin]


def detectar_geom(h, l, c, **kw):
    """Como detectar(), con la geometría (en índices de vela) para dibujarla."""
    return [{"tipo": f["tipo"], "nombre": FIGURAS[f["tipo"]][0], "color": FIGURAS[f["tipo"]][2], "dir": f["dir"],
             "break": int(f["j"]), "toques": len(f.get("toques", [])), "trazos": _trazos(f, c)} for f in _rupturas(h, l, c, **kw)]


PRIORIDAD = {"doble_techo": 3, "doble_suelo": 3, "ruptura_tendencia_alcista": 2, "ruptura_tendencia_bajista": 2}


def _mueve(t, s):
    """Traslada un trazo `s` velas a la izquierda y redondea los precios."""
    t = dict(t)
    for k in ("x", "x0", "x1"):
        if k in t:
            t[k] = int(t[k]) - s
    for k in ("y", "y0", "y1"):
        if k in t:
            t[k] = round(float(t[k]), 2)
    if "p" in t:
        t["p"] = [[int(x) - s, round(float(y), 2)] for x, y in t["p"]]
    return t


def _inicio(f):
    return min(min((t[k] for k in ("x", "x0") if k in t), default=t["p"][0][0] if "p" in t else 0) for t in f["trazos"])


def _exportar_ticker(O, H, L, C, fechas=None, n_velas=250, max_figs=4, lejos=0.15, **kw):
    """Lo que se dibuja en el visor: las últimas velas, las figuras completas más recientes que caben
    enteras en la ventana (una por ruptura) y los niveles y líneas que siguen vivos cerca del precio."""
    O, H, L, C = (np.asarray(x, float) for x in (O, H, L, C))
    n = len(C)
    s = max(0, n - n_velas)
    vivas, figs = [], {}
    for f in _rupturas(H, L, C, vivas=vivas, **kw):
        g = {"tipo": f["tipo"], "nombre": FIGURAS[f["tipo"]][0], "color": FIGURAS[f["tipo"]][2], "dir": f["dir"],
             "break": int(f["j"]), "toques": len(f.get("toques", [])), "trazos": _trazos(f, C)}
        if _inicio(g) < s:
            continue
        ya = figs.get(g["break"])
        if ya is None or PRIORIDAD.get(g["tipo"], 1) > PRIORIDAD.get(ya["tipo"], 1):
            figs[g["break"]] = g
    out = [{**g, "break": g["break"] - s, "trazos": [_mueve(t, s) for t in g["trazos"]]}
           for g in sorted(figs.values(), key=lambda g: g["break"])[-max_figs:]]
    # lo que sigue vivo a menos de un 15% del precio: la resistencia y el soporte más cercanos y la línea de
    # tendencia con más toques de cada lado. Un nivel más lejano no dice nada hoy y aplasta el dibujo.
    vig, ult = [], n - 1
    for lado, nombre in ((1, "Resistencia"), (-1, "Soporte")):
        cerca = [v for v in vivas if "m" not in v and v["lado"] == lado and v["toques"][0][0] >= s and abs(v["y"] / C[-1] - 1) <= lejos]
        if cerca:
            v = min(cerca, key=lambda v: abs(v["y"] - C[-1]))
            vig.append({"nombre": nombre, "nivel": round(v["y"], 2), "toques": len(v["toques"]), "trazos": [_mueve(t, s) for t in (
                {"k": "nivel", "x0": v["toques"][0][0], "x1": ult, "y": v["y"]}, *({"k": "toque", "x": x, "y": y} for x, y in v["toques"]))]})
        lin = [v for v in vivas if "m" in v and v["lado"] == lado and v["x0"] >= s and abs((v["y0"] + v["m"] * (ult - v["x0"])) / C[-1] - 1) <= lejos]
        if lin:
            v = max(lin, key=lambda v: (len(v["toques"]), -v["x0"]))
            y1 = v["y0"] + v["m"] * (ult - v["x0"])
            vig.append({"nombre": "Línea bajista" if lado > 0 else "Línea alcista", "nivel": round(float(y1), 2), "toques": len(v["toques"]),
                        "trazos": [_mueve(t, s) for t in ({"k": "linea", "x0": v["x0"], "y0": v["y0"], "x1": ult, "y1": y1},
                                                          *({"k": "toque", "x": x, "y": y} for x, y in v["toques"]))]})
    return {"velas": [[round(float(x[i]), 2) for x in (O, H, L, C)] for i in range(s, n)],
            "fechas": list(fechas[s:n]) if fechas is not None else None, "figuras": out, "vigentes": vig}


# --------------------------- compresión (squeeze) ---------------------------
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
    import escaner as esc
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
    import escaner as esc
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
    import escaner as esc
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

    kw = {"separa": 4, "memoria": 60} if mensual else {}      # en velas mensuales, 20 velas serían casi dos años
    nombres = {}
    if graf is not None and not sintetico:
        import escaner
        nombres = {t: escaner.corto(n) for t, n, _s in escaner.tabla_sp500()}
    est = es.EstudioEventos(hz)
    try:
        for _tk, (O, H, L, C, fechas, orden) in fuente:
            H = np.asarray(H, float); L = np.asarray(L, float); C = np.asarray(C, float)
            try:
                ev = detectar(H, L, C, **kw) + eventos_compresion(H, L, C)
            except Exception:
                continue
            por_tipo = {}
            for (i, tipo, d) in sorted(set(ev)):      # una ruptura cuenta una vez por tipo
                por_tipo.setdefault(tipo, []).append((i, d))
            est.añade(_tk, orden, C, por_tipo)
            if graf is not None:
                try:
                    graf[_tk] = {"nombre": nombres.get(_tk, _tk), **_exportar_ticker(O, H, L, C, fechas, lejos=0.40 if mensual else 0.15, **kw)}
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
        if not usados:
            return None
        n = sum(est.n_eventos(t) for t in FIGURAS)
        return {"id": id_exp, "etiqueta": etiqueta, "tipo": tipo_txt_fmt.format(u=usados), "modelo": "figuras",
                "sin_datos": True, "sin_datos_txt": (
                    f"Con las reglas de los manuales solo aparecen {n} figuras completas en {usados} valores, menos de 30 de "
                    "cada tipo. No bastan para medir nada.")}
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
        "nota_fdr": (f"Se han evaluado {n_celdas} combinaciones figura×horizonte. Corrigiendo "
                     f"por haber hecho tantas (Benjamini-Hochberg, FDR 10%), <b>{favor}</b> quedan a favor "
                     f"de la figura y <b>{contra}</b> en su contra."),
        "nota": ("Las reglas son las de los manuales (Murphy): soporte y resistencia horizontales con dos toques o más, "
                 "líneas de tendencia con tres, un mes entre los dos techos y un cierre al otro lado con un 1% de margen. "
                 "Cada giro cuenta desde el día en que se confirma, no desde el día en que ocurrió. La "
                 "significancia se mide por fechas y tramos de calendario, no por señales sueltas: varias "
                 "acciones que rompen el mismo día son casi un solo "
                 "dato. Universo: miembros ACTUALES del S&P 500, con el sesgo de supervivencia que eso "
                 "implica. No es recomendación de inversión."),
    }
