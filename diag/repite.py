"""Sustituye Yahoo y Wikipedia por la grabación del 1-ene-2027: el laboratorio corre sin red y siempre igual."""
import datetime as dt, glob, json, os, pickle, sys
import pandas as pd
import yfinance as yf
GRAB = os.environ.get("GRAB", "/tmp/claude-0/s/628707739658/scratchpad/grab")
_m = {}
for f in glob.glob(GRAB + "/*.pkl"):
    if os.path.basename(f).startswith("_"): continue
    k, r = pickle.load(open(f, "rb")); _m[k] = r
FALTAN = []
def clave(t, kw):
    t = t if isinstance(t, str) else ",".join(t)
    d = None
    if kw.get("start"):
        d = (dt.date.today() - dt.date.fromisoformat(str(kw["start"])[:10])).days if str(kw["start"]) > "1975" else "max"
    return json.dumps([t, kw.get("interval", "1d"), kw.get("period"), d, bool(kw.get("auto_adjust", True)), kw.get("group_by")])
def download(t, *a, **kw):
    k = clave(t, kw)
    if k in _m: return _m[k].copy()
    j = json.loads(k)                               # mismo valor con +-1 día de diferencia
    for d in (-1, 1, 2, -2):
        if isinstance(j[3], int):
            k2 = json.dumps(j[:3] + [j[3] + d] + j[4:])
            if k2 in _m: return _m[k2].copy()
    if j[0] == "^IRX":
        return next(r for kk, r in _m.items() if json.loads(kk)[0] == "^IRX").copy()
    if j[0] == "SPY" and isinstance(j[3], int):
        g = next(r for kk, r in _m.items() if json.loads(kk)[0].startswith("SPY,GLD,TLT,IEF") and json.loads(kk)[3] == 7305)
        g = g["SPY"]
        return g[g.index >= pd.Timestamp(str(kw["start"])[:10])].copy()
    ts = j[0].split(",")
    if j[2] == "5d":
        a = pd.read_pickle(GRAB + "/_mineras_aj.pkl")
        if j[0] in a.columns.get_level_values(0): return a[j[0]].dropna(how="all").tail(5).copy()
    if isinstance(j[3], int) and j[3] < 260:          # registros en vivo: precios de las mineras desde junio
        a = pd.read_pickle(GRAB + "/_mineras_aj.pkl")
        hay = [t for t in ts if t in a.columns.get_level_values(0)]
        if hay:
            r = a[a.index >= pd.Timestamp(str(kw["start"])[:10])]
            return r[hay].copy() if len(ts) > 1 else r[hay[0]].copy()
    if isinstance(j[3], int) and "," not in j[0]:   # mismo valor con otra profundidad: la más larga que haya
        c = [r for kk, r in _m.items() if json.loads(kk)[0] == j[0] and json.loads(kk)[1] == j[1] and json.loads(kk)[4] == j[4]]
        if c:
            r = max(c, key=len); return r[r.index >= pd.Timestamp(str(kw["start"])[:10])].copy()
    FALTAN.append(k); return pd.DataFrame()
yf.download = download
_fun = json.load(open(GRAB + "/fundamentales.json"))
class T:
    def __init__(self, t): self.t = t
    @property
    def info(self): return dict(_fun.get(self.t) or {})
yf.Ticker = T
import escaner_senales_telegram as esc
_l = sorted([json.loads(k)[0].split(",") for k in _m if json.loads(k)[0].count(",") == 39], key=lambda x: x[0])
_orden = []
for c in _l:
    for t in c:
        if t not in _orden: _orden.append(t)
def obtener_sp500(): return list(SP)
# el orden original se reconstruye por los trozos de 40 de cada módulo
tro = [c for c in _l]
ini = next(c for c in tro if c[0] == "MMM") if any(c[0] == "MMM" for c in tro) else tro[0]
usados = [ini]; resto = [c for c in tro if not set(c) & set(ini)]
vist = []
for c in resto:
    if c not in vist: vist.append(c)
usados += vist
SP = [t for c in usados for t in c]
SP = list(dict.fromkeys(SP))
esc.obtener_sp500 = obtener_sp500
