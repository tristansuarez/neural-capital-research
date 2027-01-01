"""
estadistica.py — La estadística del laboratorio, en UN solo sitio y con pruebas.
================================================================================
Hasta enero de 2027 cada módulo llevaba su propia copia del bootstrap. Ocho de esas
copias remuestreaban meses sueltos aunque la metodología publicada decía «bootstrap
de bloque», y los estudios de eventos trataban como independientes observaciones que
ocurrían los mismos días. Aquí se corrige una vez para todos:

  boot_media     bootstrap de bloque circular de la media (series temporales).
  boot_grupos    bootstrap por grupos de fecha (estudios de eventos): la unidad que
                 se remuestrea es el periodo, no el evento. 80 acciones cayendo el
                 mismo mes son UNA observación del mercado, no ochenta.
  rotacion       prueba de rotación para estudios de eventos en varios valores: desplaza
                 TODAS las señales a la vez por el calendario y mira si en su sitio real
                 rinden más que en cualquier otro. Conserva qué valores señalan el mismo
                 día y el solapamiento de ventanas, que es lo que engañaba al método
                 anterior (22 % de falsos positivos donde prometía un 10 %).
  boot_dsharpe   bootstrap de bloque de la diferencia de Sharpe entre dos series.
  boot_dcaida    ídem con la caída máxima, en bloques de un año.
  boot_mejora    bootstrap de bloque de la mejora relativa del error de una previsión.
  bh             Benjamini-Hochberg (FDR).
  metricas       CAGR, caída máxima y Sharpe SOBRE EL TIPO SIN RIESGO.
  mensual        cierres mensuales sin el mes en curso.
  rf_mensual     T-bill a 13 semanas, conocido al empezar cada mes.

Los p-valores son de dos colas y nunca valen 0: con B remuestreos lo más que se puede
afirmar es p <= 2/(B+1).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

B = 4000              # remuestreos
MIN_GRUPOS = 12       # por debajo de esto no hay muestra independiente que medir
RF_RESPALDO = 0.03    # anual, solo si no se puede descargar ^IRX (se declara)


# ------------------------------------------------------------- p-valores ----
def p_dos_colas(ms):
    ms = np.asarray(ms, float)
    n = len(ms)
    cola = min(int(np.sum(ms <= 0)), int(np.sum(ms >= 0)))
    return float(min(1.0, 2.0 * (cola + 1) / (n + 1)))


def bh(pvals, q=0.10):
    """Benjamini-Hochberg: máscara de las pruebas que sobreviven al FDR q."""
    p = np.asarray(pvals, float)
    m = len(p)
    if m == 0:
        return np.array([], bool)
    orden = np.argsort(p)
    k = np.where(p[orden] <= q * np.arange(1, m + 1) / m)[0]
    mask = np.zeros(m, bool)
    if len(k):
        mask[orden[:k.max() + 1]] = True
    return mask


# ------------------------------------------------------------- bootstrap ----
def _indices_bloque(n, bloque, b, rng):
    """Matriz (b, n) de índices del bootstrap de bloque circular."""
    nb = int(np.ceil(n / bloque))
    ini = rng.integers(0, n, size=(b, nb))
    return ((ini[:, :, None] + np.arange(bloque)[None, None, :]) % n).reshape(b, -1)[:, :n]


def bloque_por_defecto(n):
    """Regla n^(1/3): 6 meses para 20 años de datos mensuales."""
    return max(1, int(round(n ** (1.0 / 3.0))))


def _resumen(ms, m, n, dec):
    lo, hi = np.percentile(ms, [5, 95])
    return {"n": int(n), "m": round(float(m), dec),
            "ic": [round(float(lo), dec), round(float(hi), dec)], "p": round(p_dos_colas(ms), 4)}


def boot_media(x, bloque=None, b=B, semilla=7, minimo=24, dec=3):
    """Media de una serie temporal con IC90 y p (dos colas) por bootstrap de bloque."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < minimo:
        return None
    bloque = bloque or bloque_por_defecto(n)
    rng = np.random.default_rng(semilla)
    ms = np.empty(b)
    for i in range(0, b, 500):                       # por tandas: acota la memoria
        k = min(500, b - i)
        ms[i:i + k] = x[_indices_bloque(n, bloque, k, rng)].mean(axis=1)
    return _resumen(ms, x.mean(), n, dec)


def boot_grupos(x, grupo, b=B, semilla=7, min_grupos=MIN_GRUPOS, dec=2):
    """Media de eventos remuestreando GRUPOS (periodos), no eventos.

    Con pocos grupos el bootstrap se queda corto de dispersión; se corrige con el
    factor G/(G-1). Con menos de `min_grupos` no se afirma nada: p = 1."""
    x = np.asarray(x, float)
    grupo = np.asarray(grupo)
    ok = np.isfinite(x)
    x, grupo = x[ok], grupo[ok]
    if len(x) == 0:
        return None
    _, inv = np.unique(grupo, return_inverse=True)
    g = int(inv.max()) + 1
    suma = np.bincount(inv, weights=x, minlength=g)
    cta = np.bincount(inv, minlength=g).astype(float)
    m = float(x.mean())
    if g < min_grupos:
        return {"n": int(len(x)), "g": g, "m": round(m, dec), "ic": [None, None], "p": 1.0,
                "evaluable": False}
    rng = np.random.default_rng(semilla)
    idx = rng.integers(0, g, size=(b, g))
    ms = suma[idx].sum(axis=1) / cta[idx].sum(axis=1)
    ms = m + (ms - m) * np.sqrt(g / (g - 1.0))
    r = _resumen(ms, m, len(x), dec)
    r.update({"g": g, "evaluable": True})
    return r


def rotacion(ev, fut, dec=2, min_eventos=30, min_ventanas=12, solape=1):
    """Prueba de rotación. `ev` (T x K): +1/-1 donde hay señal, 0 donde no. `fut` (T x K):
    retorno futuro (ya en exceso sobre la tasa base) que se cobraría entrando en cada vela,
    NaN si no existe. Estadístico: media de ev*fut. Su distribución nula son las T rotaciones
    circulares del calendario, aplicadas a la vez a todos los valores.

    `solape`: velas que dura la ventana; con menos de `min_ventanas` ventanas completas en la
    historia no hay muestra independiente y se declara no evaluable (p = 1)."""
    ev, fut = np.asarray(ev, float), np.asarray(fut, float)
    if ev.ndim == 1:
        ev, fut = ev[:, None], fut[:, None]
    hay = np.isfinite(fut)
    T = len(ev)
    n = int(np.sum((ev != 0) & hay))
    if n < min_eventos:
        return None
    f0 = np.where(hay, fut, 0.0)
    obs = float(np.sum(ev * f0) / n)
    if T / max(1, solape) < min_ventanas:
        return {"n": n, "m": round(obs, dec), "ic": [None, None], "p": 1.0, "evaluable": False}
    # correlación cruzada circular por FFT: todas las rotaciones de golpe
    F = np.fft.rfft
    num = np.fft.irfft(np.sum(np.conj(F(ev, axis=0)) * F(f0, axis=0), axis=1), T)
    den = np.fft.irfft(np.sum(np.conj(F(np.abs(ev), axis=0)) * F(hay.astype(float), axis=0), axis=1), T)
    lejos = np.minimum(np.arange(T), T - np.arange(T)) >= max(1, solape)
    nula = (num / np.maximum(den, 1e-9))[lejos & (den > 0.5 * n)]
    if len(nula) < 50:
        return {"n": n, "m": round(obs, dec), "ic": [None, None], "p": 1.0, "evaluable": False}
    d = nula - nula.mean()
    cola = min(int(np.sum(nula >= obs)), int(np.sum(nula <= obs)))
    lo, hi = np.percentile(d, [5, 95])
    return {"n": n, "m": round(obs, dec), "ic": [round(obs - float(hi), dec), round(obs - float(lo), dec)],
            "p": round(min(1.0, 2.0 * (cola + 1) / (len(nula) + 1)), 4), "evaluable": True}


class EstudioEventos:
    """Estudio de eventos sobre varios valores con un calendario común.

    añade(valor, fechas, cierres, {tipo: [(i, direccion), ...]}) y después mide(): una ficha por
    (tipo, horizonte) con el exceso medio sobre la tasa base del propio valor, orientado a la
    dirección de la señal, y su prueba de rotación."""

    def __init__(self, horizontes, min_eventos=40):
        self.hz, self.minimo, self.datos = list(horizontes), min_eventos, {}

    def añade(self, valor, fechas, cierres, eventos):
        self.datos[valor] = (np.asarray(fechas), np.asarray(cierres, float), eventos)

    def n_eventos(self, tipo):
        return sum(len(e.get(tipo, ())) for _f, _c, e in self.datos.values())

    def mide(self):
        if not self.datos:
            return {}
        cal = np.unique(np.concatenate([f for f, _c, _e in self.datos.values()]))
        T, K = len(cal), len(self.datos)
        fut = {h: np.full((T, K), np.nan) for h in self.hz}
        ev = {}
        for k, (f, c, eventos) in enumerate(self.datos.values()):
            pos = np.searchsorted(cal, f)
            for h in self.hz:
                if len(c) > h:
                    r = c[h:] / c[:-h] - 1.0
                    fut[h][pos[:-h], k] = (r - np.nanmean(r)) * 100.0
            for tipo, lista in eventos.items():
                m = ev.setdefault(tipo, np.zeros((T, K)))
                for i, d in lista:
                    m[pos[i], k] += d
        return {(tipo, h): rotacion(m, fut[h], solape=h, min_eventos=self.minimo)
                for tipo, m in ev.items() for h in self.hz}


def punto(etiqueta, r, **extra):
    """Ficha de un resultado para la web."""
    return {"etiqueta": etiqueta, "valor": r["m"], "ic_lo": r["ic"][0], "ic_hi": r["ic"][1],
            "n": r["n"], "p": r["p"], **extra}


def _sharpe_filas(M, ann):
    sd = M.std(axis=1, ddof=1)
    return np.where(sd > 0, M.mean(axis=1) / np.where(sd > 0, sd, 1.0) * np.sqrt(ann), 0.0)


def boot_dsharpe(e, r, rf=0.0, bloque=None, b=B, semilla=11, ann=12, minimo=24):
    """Diferencia de Sharpe (estrategia - rival) con remuestreo conjunto por bloques."""
    e, r = np.asarray(e, float), np.asarray(r, float)
    rf = np.broadcast_to(np.asarray(rf, float), e.shape)
    ok = np.isfinite(e) & np.isfinite(r) & np.isfinite(rf)
    e, r = (e - rf)[ok], (r - rf)[ok]
    n = len(e)
    if n < minimo:
        return None
    bloque = bloque or bloque_por_defecto(n)
    rng = np.random.default_rng(semilla)
    ds = np.empty(b)
    for i in range(0, b, 500):
        k = min(500, b - i)
        ix = _indices_bloque(n, bloque, k, rng)
        ds[i:i + k] = _sharpe_filas(e[ix], ann) - _sharpe_filas(r[ix], ann)
    obs = float(_sharpe_filas(e[None, :], ann)[0] - _sharpe_filas(r[None, :], ann)[0])
    return _resumen(ds, obs, n, 2) | {"p": round(p_dos_colas(ds), 4)}


def boot_mejora(perd_ref, perd_mod, bloque, b=2000, semilla=11):
    """Mejora relativa (%) del error de un modelo frente al de referencia, por bloques."""
    a, m = np.asarray(perd_ref, float), np.asarray(perd_mod, float)
    ok = np.isfinite(a) & np.isfinite(m)
    a, m = a[ok], m[ok]
    n = len(a)
    if n < 5 * bloque or a.mean() == 0:
        return None
    rng = np.random.default_rng(semilla)
    ms = np.empty(b)
    for i in range(0, b, 250):
        k = min(250, b - i)
        ix = _indices_bloque(n, bloque, k, rng)
        ms[i:i + k] = (1.0 - m[ix].mean(axis=1) / a[ix].mean(axis=1)) * 100.0
    return _resumen(ms, (1.0 - m.mean() / a.mean()) * 100.0, n, 2)


def _caida_filas(M):
    eq = np.cumprod(1.0 + np.concatenate([np.zeros((len(M), 1)), M], axis=1), axis=1)
    return (eq / np.maximum.accumulate(eq, axis=1) - 1.0).min(axis=1) * 100.0


def boot_dcaida(e, r, bloque=12, b=B, semilla=13, minimo=60):
    """Diferencia de caída máxima (puntos; positivo = la estrategia cae MENOS), con bloques de un
    año: las caídas son rachas y hay que remuestrearlas enteras."""
    e, r = np.asarray(e, float), np.asarray(r, float)
    ok = np.isfinite(e) & np.isfinite(r)
    e, r = e[ok], r[ok]
    n = len(e)
    if n < minimo:
        return None
    rng = np.random.default_rng(semilla)
    ds = np.empty(b)
    for i in range(0, b, 500):
        k = min(500, b - i)
        ix = _indices_bloque(n, bloque, k, rng)
        ds[i:i + k] = _caida_filas(e[ix]) - _caida_filas(r[ix])
    obs = float(_caida_filas(e[None, :])[0] - _caida_filas(r[None, :])[0])
    return _resumen(ds, obs, n, 1) | {"p": round(p_dos_colas(ds), 4)}


# -------------------------------------------------------------- métricas ----
def metricas(r, rf=0.0, ann=12, minimo=24):
    """CAGR, caída máxima (contando el capital inicial) y Sharpe sobre el tipo sin riesgo."""
    r = np.asarray(r, float)
    rf = np.broadcast_to(np.asarray(rf, float), r.shape)
    ok = np.isfinite(r) & np.isfinite(rf)
    r, rf = r[ok], rf[ok]
    if len(r) < minimo:
        return None
    eq = np.concatenate([[1.0], np.cumprod(1 + r)])
    ex = r - rf
    sd = ex.std(ddof=1)
    return {"cagr": round(float((eq[-1] ** (ann / len(r)) - 1) * 100), 1),
            "dd": round(float((eq / np.maximum.accumulate(eq) - 1).min() * 100), 1),
            "sharpe": round(float(ex.mean() / sd * np.sqrt(ann)), 2) if sd > 0 else 0.0}


# ----------------------------------------------------------------- datos ----
def mensual(px):
    """Cierres de mes. El mes en curso se descarta: no ha terminado y contarlo como un
    mes entero hacía bailar los resultados de un día para otro."""
    men = px.resample("ME").last()
    if len(men) and px.index[-1].to_period("M") >= pd.Timestamp.today().to_period("M"):
        men = men.iloc[:-1]
    return men


_RF = {}


def rf_mensual(indice, sintetico=False):
    """Tipo sin riesgo MENSUAL (fracción) para cada fin de mes de `indice`: el T-bill a
    13 semanas que se conocía al cierre del mes anterior. Devuelve (serie, es_respaldo)."""
    if sintetico:
        return pd.Series(RF_RESPALDO / 12.0, index=indice), True
    if "irx" not in _RF:
        _RF["irx"] = None
        try:
            import yfinance as yf
            s = yf.download("^IRX", period="max", auto_adjust=True, progress=False)["Close"]
            s = s.squeeze().dropna()
            if len(s) > 500:
                _RF["irx"] = (s / 100.0).resample("ME").last()
        except Exception:
            pass
    s = _RF["irx"]
    if s is None:
        return pd.Series(RF_RESPALDO / 12.0, index=indice), True
    full = s.reindex(s.index.union(indice)).ffill().shift(1)
    return (full.reindex(indice).bfill() / 12.0).clip(lower=0.0), False


def rf_diario(indice, sintetico=False):
    """Tipo sin riesgo por SESIÓN (fracción), con el T-bill conocido al cierre del mes anterior."""
    meses = pd.DatetimeIndex(indice).tz_localize(None).to_period("M").to_timestamp("M").normalize()
    unicos = pd.DatetimeIndex(sorted(set(meses)))
    rf, _ = rf_mensual(unicos, sintetico)
    return pd.Series(rf.reindex(meses).values * 12.0 / 252.0, index=indice)


# ------------------------------------------- comparación de estrategias ----
def senal(cond, *bases):
    """Condición -> 1/0, con NaN donde alguna de sus series base todavía no existe. Así los
    meses sin señal posible quedan FUERA de la muestra en vez de contarse como «no»."""
    s = cond.astype(float)
    for b in bases:
        s = s.where(b.notna())
    return s


def conmutar(s, dentro, fuera, coste_pct=0.05):
    """Retorno mensual de estar en `dentro` cuando la señal vale 1 y en `fuera` cuando vale 0,
    con coste por cada cambio. `fuera` suele ser el tipo sin riesgo: el efectivo cobra interés."""
    return s * dentro + (1.0 - s) * fuera - s.diff().abs().fillna(0) * (coste_pct / 100.0)


def comparar(nombre, razon, color, est, rival, rival_txt, rf, extra="", minimo=60):
    """Ficha de una estrategia mensual contra su rival y sus TRES pruebas: exceso de
    rentabilidad, diferencia de Sharpe y diferencia de caída máxima."""
    df = pd.DataFrame({"e": est, "b": rival, "rf": rf}).dropna()
    if len(df) < minimo:
        return None
    e, b, f = df["e"].values, df["b"].values, df["rf"].values
    ex, ds, dd = boot_media((e - b) * 100), boot_dsharpe(e, b, f), boot_dcaida(e, b)
    me, mb = metricas(e, f), metricas(b, f)
    if not (ex and ds and dd and me and mb):
        return None
    return {
        "tipo": nombre, "nombre": nombre, "razon": razon, "color": color, "n_eventos": len(df),
        "puntos": [{"etiqueta": "exceso mensual", "valor": ex["m"], "ic_lo": ex["ic"][0],
                    "ic_hi": ex["ic"][1], "n": ex["n"], "p": ex["p"]}],
        "comp": {"rival": rival_txt, "meses": len(df), "desde": df.index[0].strftime("%Y-%m"),
                 "cagr": me["cagr"], "cagr_r": mb["cagr"], "dd": me["dd"], "dd_r": mb["dd"],
                 "sh": me["sharpe"], "sh_r": mb["sharpe"],
                 "dsh": ds["m"], "dsh_lo": ds["ic"][0], "dsh_hi": ds["ic"][1], "dsh_p": ds["p"],
                 "ddd": dd["m"], "ddd_lo": dd["ic"][0], "ddd_hi": dd["ic"][1], "ddd_p": dd["p"]},
        "extra": (f"CAGR {me['cagr']}% vs {mb['cagr']}% · caída máx. {me['dd']}% vs {mb['dd']}% · "
                  f"<b>Sharpe {me['sharpe']} vs {mb['sharpe']}</b> (rival: {rival_txt}). {extra}").strip(),
    }


def cerrar_lote(bloques, q=0.10):
    """FDR conjunto sobre TODAS las pruebas del lote: rentabilidad, Sharpe y caída.
    Devuelve (nº de pruebas, sobreviven a favor, sobreviven en contra)."""
    refs, ps = [], []
    for b in bloques:
        for p in b["puntos"]:
            refs.append((p, "sig_fdr", p["valor"]))
            ps.append(p["p"])
            p["sig_cruda"] = bool(p["ic_lo"] is not None and (p["ic_lo"] > 0 or p["ic_hi"] < 0))
        c = b.get("comp")
        for k in ("dsh", "ddd") if c else ():
            refs.append((c, k + "_fdr", c[k]))
            ps.append(c[k + "_p"])
    favor = contra = 0
    for (d, k, v), ok in zip(refs, bh(ps, q)):
        d[k] = bool(ok)
        favor += int(ok and v > 0)
        contra += int(ok and v < 0)
    return len(ps), favor, contra


def detalle(bloques):
    """Razón económica de cada estrategia. Las cifras van en la tabla, no repetidas aquí."""
    return "".join(
        f"<div class='vf-row'><span class='dot' style='background:{b['color']}'></span>"
        f"<b>{b['nombre']}</b></div><div class='ch-sub' style='margin:4px 0 12px 18px'>"
        f"{b['razon']}</div>" for b in bloques)


NOTA_METRICAS = ("El Sharpe descuenta el tipo sin riesgo (T-bill a 13 semanas) y el dinero que una "
                 "estrategia deja fuera del mercado cobra ese mismo tipo. Los meses en los que la señal "
                 "aún no existía no cuentan. ")


def texto_fdr(n, favor, contra, que="pruebas"):
    return (f"Corrección conjunta de Benjamini-Hochberg (FDR 10%) sobre las {n} {que} del lote, "
            f"rentabilidad, Sharpe y caída máxima incluidos: <b>{favor}</b> sobreviven a favor de la hipótesis y "
            f"<b>{contra}</b> en contra.")


def dias_ordinales(fechas):
    """Fechas -> días desde 1970 (para formar los grupos de boot_grupos)."""
    return (pd.DatetimeIndex(fechas).tz_localize(None).normalize().values
            .astype("datetime64[D]").astype(int))


def grupo_temporal(dias, horizonte_sesiones, minimo_dias=28):
    """Grupo de cada evento: periodos naturales al menos tan largos como el horizonte, para
    que dos eventos de grupos distintos apenas compartan ventana de medición."""
    largo = max(minimo_dias, int(np.ceil(horizonte_sesiones * 7.0 / 5.0)))
    return np.asarray(dias) // largo
