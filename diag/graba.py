"""Ejecuta run_lab.py grabando cada respuesta de Yahoo, para poder repetir el laboratorio sin red."""
import datetime as dt, hashlib, json, os, pickle, sys
import yfinance as yf
DIR = "grabacion"; os.makedirs(DIR, exist_ok=True)
_orig = yf.download

def clave(tickers, kw):
    t = tickers if isinstance(tickers, str) else ",".join(tickers)
    dias = None
    if kw.get("start"):
        dias = (dt.date.today() - dt.date.fromisoformat(str(kw["start"])[:10])).days if str(kw["start"]) > "1975" else "max"
    return json.dumps([t, kw.get("interval", "1d"), kw.get("period"), dias, bool(kw.get("auto_adjust", True)), kw.get("group_by")])

def download(tickers, *a, **kw):
    r = _orig(tickers, *a, **kw)
    k = clave(tickers, kw)
    pickle.dump((k, r), open(os.path.join(DIR, hashlib.md5(k.encode()).hexdigest() + ".pkl"), "wb"), protocol=4)
    return r
yf.download = download
sys.argv = ["run_lab.py"]
import runpy
runpy.run_path("run_lab.py", run_name="__main__")
