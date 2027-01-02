"""
hipotesis.py — Anomalías clásicas con fundamento económico, testeadas en serio.
==============================================================================
Cada hipótesis se formula ANTES de mirar los datos, con su razón económica:

  H1. DERIVA TRAS SORPRESA (post-earnings drift). Tras un salto de precio muy
      grande en un día (proxy de sorpresa informativa), el precio sigue derivando
      en esa dirección durante semanas, porque el mercado incorpora la información
      despacio (analistas que revisan tarde, atención limitada).

  H2. REVERSIÓN A CORTO PLAZO. Tras una caída fuerte en pocos días, hay rebote,
      porque las ventas forzadas (liquidez, margin calls) empujan el precio por
      debajo de su valor y luego se corrige.

  H3. ESTACIONALIDAD. Ciertos meses rinden distinto de forma sistemática (efecto
      enero por ventas fiscales de diciembre; «sell in May» por flujos estivales).

Todas se miden como EXCESO sobre la tasa base del propio valor, fuera de muestra,
y se corrigen CONJUNTAMENTE por pruebas múltiples (Benjamini-Hochberg): probar
varias hipótesis sube el listón de todas. El veredicto se acepta tal cual.
NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

HZ = [5, 10, 21, 63]
LAB = {5: "1 sem", 10: "2 sem", 21: "1 mes", 63: "3 meses"}
N_TICKERS = 80
ANOS = 15


def _panel(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(9)
        n, k = 2200, 30
        idx = pd.bdate_range("2015-01-01", periods=n)
        r = rng.normal(0.0003, 0.016, (n, k))
        return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx,
                            columns=[f"SYN{i}" for i in range(k)])
    import datetime as dt
    import yfinance as yf
    import escaner as esc
    inicio = (dt.date.today() - dt.timedelta(days=int(ANOS * 365.25))).isoformat()
    tickers = esc.obtener_sp500()[:N_TICKERS]
    cierres = {}
    for j in range(0, len(tickers), 40):
        chunk = tickers[j:j + 40]
        try:
            df = yf.download(chunk, start=inicio, auto_adjust=True, progress=False,
                             group_by="ticker", threads=True)
        except Exception:
            continue
        for tk in chunk:
            try:
                s = df[tk]["Close"].dropna()
                if len(s) > 500:
                    cierres[tk] = s
            except Exception:
                continue
    if len(cierres) < 15:
        return None
    return pd.DataFrame(cierres).ffill()


def _eventos_deriva(c, gap=0.05, lb=20):
    """H1: salto diario >= gap (en valor absoluto), proxy de sorpresa informativa.
    Dirección = signo del salto (la deriva debería continuar)."""
    r = c[1:] / c[:-1] - 1.0
    out = []
    last = -10 ** 9
    for i in range(lb, len(r)):
        if abs(r[i]) >= gap and (i - last) >= lb:
            out.append((i + 1, int(np.sign(r[i])))); last = i
    return out


def _eventos_reversion(c, umbral=-0.10, w=5, lb=15):
    """H2: caída acumulada de >= |umbral| en w días. Dirección = +1 (rebote)."""
    out = []
    last = -10 ** 9
    for i in range(w + lb, len(c)):
        if (c[i] / c[i - w] - 1.0) <= umbral and (i - last) >= lb:
            out.append((i, +1)); last = i
    return out


def _medir(px, eventos_fn, nombre, color, razon):
    est = es.EstudioEventos(HZ)
    for tk in px.columns:
        serie = px[tk].dropna()
        if len(serie) < 300:
            continue
        est.añade(tk, es.dias_ordinales(serie.index), serie.values, {"ev": eventos_fn(serie.values)})
    res = est.mide()
    pts = [es.punto(LAB[h], res[("ev", h)]) for h in HZ if res.get(("ev", h))]
    if not pts:
        return None
    return {"tipo": nombre, "nombre": nombre, "color": color, "n_eventos": est.n_eventos("ev"),
            "razon": razon, "puntos": pts}


def _medir_estacional(px):
    """H3: exceso del retorno de cada mes frente a la media de todos. La unidad es el AÑO: los
    80 valores de un mismo septiembre comparten mercado y cuentan como una observación."""
    men = es.mensual(px)
    ret = (men / men.shift(1) - 1.0).dropna(how="all")
    if len(ret) < 60:
        return None
    base = float(np.nanmean(ret.values))
    pts, n_ev = [], 0
    for mes, etq in [(1, "enero"), (5, "mayo"), (9, "septiembre"), (12, "diciembre")]:
        sub = ret[ret.index.month == mes]
        x = sub.values.flatten()
        anio = np.repeat(sub.index.year.values, sub.shape[1])
        r = es.boot_grupos((x - base) * 100.0, anio)
        if r:
            n_ev += r["n"]
            pts.append(es.punto(f"{etq} ({r['g']} años)", r))
    if not pts:
        return None
    return {"tipo": "estacionalidad", "nombre": "H3 · Estacionalidad (mes del año)",
            "color": "#88c0d0", "n_eventos": n_ev,
            "razon": ("Efecto enero (ventas fiscales de diciembre que se revierten) y «sell in May» "
                      "(flujos estivales). Exceso del mes frente a la media de todos los meses, con el año "
                      "como unidad independiente."),
            "puntos": pts}


def reversion_por_meses(px, h=63, umbral=-0.10, w=5, lb=15, coste_pct=1.0):
    """H2 a 3 meses contando cada mes UNA vez, porque las caídas fuertes llegan juntas en los pánicos.
    Devuelve filas (descripción, resultado de boot_media) o None."""
    por_mes = {}
    for tk in px.columns:
        s = px[tk].dropna()
        c = s.values
        if len(c) < 300:
            continue
        base, last = float(np.nanmean(c[h:] / c[:-h] - 1.0)), -10 ** 9
        for i in range(w + lb, len(c) - h):
            if c[i] / c[i - w] - 1.0 <= umbral and i - last >= lb:
                last = i
                por_mes.setdefault(s.index[i].strftime("%Y-%m"), []).append((c[i + h] / c[i] - 1.0 - base) * 100.0)
    x = np.array([np.mean(por_mes[m]) for m in sorted(por_mes)])
    if len(x) < 60:
        return None
    med = len(x) // 2
    filas = [("Un dato por mes", x), (f"Un dato por mes, menos un {coste_pct:.0f}% de costes", x - coste_pct),
             ("Primera mitad de la historia", x[:med]), ("Segunda mitad", x[med:])]
    return [(t, es.boot_media(y, bloque=4, minimo=24, dec=2)) for t, y in filas]


def backtest_hipotesis(sintetico=False):
    px = _panel(sintetico)
    if px is None or px.shape[1] < 10:
        return None

    bloques = []
    b1 = _medir(px, _eventos_deriva, "H1 · Deriva tras sorpresa (gap ≥5%)", "#6ec08a",
                ("Tras un salto muy grande en un día (proxy de sorpresa informativa), el precio "
                 "debería seguir derivando en esa dirección: el mercado incorpora la información "
                 "despacio. Es el post-earnings drift, de las anomalías mejor documentadas."))
    if b1:
        bloques.append(b1)
    b2 = _medir(px, _eventos_reversion, "H2 · Reversión tras caída fuerte (−10% en 5d)", "#d2566a",
                ("Tras una caída fuerte y rápida, debería haber rebote: las ventas forzadas "
                 "(liquidez, margin calls) empujan el precio por debajo de su valor."))
    if b2:
        b2["alerta"] = "supervivencia"
        bloques.append(b2)
    b3 = _medir_estacional(px)
    if b3:
        bloques.append(b3)
    if not bloques:
        return None

    # Corrección CONJUNTA por pruebas múltiples sobre TODAS las celdas probadas
    n_celdas, favor, contra = es.cerrar_lote(bloques)

    for b in bloques:
        b["nombre"] = f"{b['nombre']} · {b['n_eventos']} eventos"

    meses = reversion_por_meses(px)
    rob_txt = ""
    if meses:
        filas = "".join(f"<tr><td>{t} ({r['n']} meses)</td><td>{r['m']:+.2f}%</td><td class='est-obs'>[{r['ic'][0]}; "
                        f"{r['ic'][1]}]</td><td>{r['p']}</td></tr>" for t, r in meses if r)
        firme = meses[0][1] and meses[0][1]["p"] <= 0.10
        rob_txt = ("<br><br><b>¿Aguanta el rebote tras las caídas si cada mes cuenta una sola vez?</b> Las caídas fuertes llegan juntas en los "
                   "pánicos, así que muchas de ellas son el mismo suceso repetido. A 3 meses: "
                   "<div class='ops-scroll' style='margin:8px 0'><table class='ops'><thead><tr><th>Cómo se cuenta</th>"
                   f"<th>Ventaja</th><th>IC 90%</th><th>p</th></tr></thead><tbody>{filas}</tbody></table></div>"
                   + ("Sí, aunque sigue pesando el sesgo de supervivencia." if firme else
                      "No: así contada, la reversión cabe en el azar."))

    return {
        "id": "hipotesis_clasicas",
        "etiqueta": "Hipótesis clásicas (anomalías documentadas)",
        "tipo": f"Tres hipótesis con fundamento · {px.shape[1]} valores · FDR conjunto",
        "modelo": "hipotesis",
        "figuras_panel": True,
        "intro": ("Tres anomalías clásicas con razón económica previa, formuladas antes de mirar los "
                  "datos y medidas como exceso sobre la tasa base. «Ventaja» positiva = la hipótesis "
                  "se cumple. Cada bloque incluye su razón teórica."),
        "figuras": bloques,
        "n_celdas": n_celdas,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": (f"Se prueban {n_celdas} combinaciones hipótesis×horizonte A LA VEZ. La corrección "
                     f"de Benjamini-Hochberg (FDR 10%) se aplica al CONJUNTO, porque probar varias "
                     f"hipótesis sube el listón de todas: <b>{favor}</b> sobreviven a favor y "
                     f"<b>{contra}</b> en contra. Cada prueba cuenta periodos, no acciones."),
        "nota": ("Anomalías documentadas en la literatura, testeadas aquí con datos propios y sin "
                 "búsqueda de parámetros: umbrales fijados de antemano (gap 5%, caída 10% en 5 días). "
                 "<b>Sesgo de supervivencia:</b> el universo son empresas que HOY siguen en el S&P 500; "
                 "las que cayeron un 10% y nunca se recuperaron no están, y eso infla sobre todo el rebote tras las caídas. "
                 "El veredicto se acepta tal cual. No es recomendación de inversión." + rob_txt),
    }
