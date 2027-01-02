"""
implied_vol.py — GARCH vs volatilidad IMPLÍCITA del mercado (VIX / GVZ).
=======================================================================
¿Tu GARCH bate al MERCADO, no solo al modelo ingenuo? El mercado ya pone precio a
la volatilidad futura vía la implícita (VIX para el S&P 500, GVZ para el oro).
Aquí comparamos, fuera de muestra:
  - implícita : lo que el mercado espera (VIX/GVZ, % anualizado)
  - GARCH     : lo que tu modelo prevé de volatilidad realizada
  - realizada : la volatilidad que de verdad ocurre después

Regla: si la implícita está muy por encima de tu previsión, la vol está "cara"
(sesgo a VENDER vol); si está por debajo, "barata" (sesgo a COMPRAR vol). El P&L a
vencimiento de una posición de vol ≈ (implícita − realizada), así que se mide sin
tocar opciones.

La pregunta honesta NO es si "vender vol siempre" gana (suele ganar: es la prima de
riesgo de varianza), sino si condicionar por el GARCH MEJORA sobre venderla siempre
a ciegas. Eso sería batir al mercado. Todo en papel. NO es asesoramiento financiero.

CORRECCIÓN DE ENERO DE 2027: la previsión se quedaba congelada hasta 63 sesiones entre un
reajuste y el siguiente, y era a 1 día mientras que la implícita y la realizada son a 21.
Ahora la varianza se actualiza cada sesión y se prevé la media de los 21 días siguientes.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import data
import estadistica as es

ANNUAL = float(np.sqrt(252))
TRAIN = 504
REFIT = 63
BLOQUE = 63     # las ventanas de 21 días se solapan: el bloque ha de ser bastante mayor
H = 21   # horizonte de comparación (~1 mes, el plazo típico de la implícita)

CONFIGS = [
    {"id": "vol_implicita_sp500", "nombre": "S&P 500", "indice": "^VIX",
     "activo": "sp500", "color": "#5fb7c4"},
    {"id": "vol_implicita_oro", "nombre": "oro", "indice": "^GVZ",
     "activo": "oro", "color": "#e8b23a"},
]


def _cargar_indice(ticker):
    """Índice de volatilidad implícita (nivel = % anualizado)."""
    try:
        import yfinance as yf
        df = yf.download(ticker, period="max", auto_adjust=False, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        s = pd.to_numeric(df["Close"], errors="coerce").dropna()
        s.index = pd.to_datetime(s.index)
        return s if len(s) > 300 else None
    except Exception:
        return None


def _garch_forecast(ret_pct, train=TRAIN, refit=REFIT, h=H):
    """Walk-forward GARCH(1,1)-t: volatilidad anualizada (%) media de las h sesiones SIGUIENTES,
    con lo sabido al cierre de cada sesión. Los parámetros se reajustan cada `refit` sesiones; la
    varianza se actualiza en todas."""
    from arch import arch_model
    vals = ret_pct.values
    n = len(vals)
    fc = np.full(n, np.nan)
    par = None
    for t in range(train, n):
        if par is None or (t - train) % refit == 0:
            try:
                res = arch_model(vals[:t], mean="Constant", vol="Garch", p=1, q=1,
                                 dist="t", rescale=False).fit(disp="off", show_warning=False)
                q = res.params
                par = (float(q["mu"]), float(q["omega"]), float(q["alpha[1]"]), float(q["beta[1]"]))
                s2 = float(res.conditional_volatility[-1] ** 2)      # varianza de la sesión t-1
                s2 = par[1] + par[2] * (vals[t - 1] - par[0]) ** 2 + par[3] * s2
            except Exception:
                if par is None:
                    continue
        mu, om, al, be = par
        s2 = om + al * (vals[t] - mu) ** 2 + be * s2                # varianza de la sesión t+1
        ab = al + be
        if 0 < ab < 1:
            lr = om / (1.0 - ab)
            media = lr + (s2 - lr) * (1.0 - ab ** h) / (1.0 - ab) / h
        else:
            media = s2
        fc[t] = np.sqrt(max(media, 1e-9)) * ANNUAL
    return pd.Series(fc, index=ret_pct.index)


def alarma(prev, salto=1.6, dias=15, ventana=756):
    """Cuándo la previsión a un mes salta de verdad: está entre el 10% más alto de los últimos tres
    años y es al menos 1,6 veces la mínima de las 15 sesiones anteriores. Se da por terminada al
    volver a la mediana. Reproducida día a día entre 2015 y 2026 da 2,5 avisos al año en el S&P 500,
    contando saltos y finales, y uno cada cuatro años en el oro. De aquí salen los avisos de novedades.py."""
    f = prev.dropna()
    if len(f) < 300:
        return None
    alto = f.rolling(ventana, min_periods=252).quantile(0.90)
    habitual = f.rolling(ventana, min_periods=252).median()
    minimo = f.rolling(dias + 1, min_periods=1).min()
    saltos = f.index[(f >= alto) & (f >= salto * minimo)]
    # el PRIMER día del episodio: el último salto que llega tras haber estado en calma
    inicio, dentro = None, False
    for d in f.index[f.index.isin(saltos) | (f <= habitual).values]:
        if f[d] <= habitual[d]:
            dentro = False
        elif not dentro:
            inicio, dentro = d, True
    return {"fecha": f.index[-1].strftime("%Y-%m-%d"), "valor": round(float(f.iloc[-1]), 1),
            "habitual": round(float(habitual.iloc[-1]), 1),
            "salto": inicio.strftime("%Y-%m-%d") if inicio is not None else None,
            "antes": round(float(minimo[inicio]), 1) if inicio is not None else None}


def evaluar_vol_implicita(cfg, sintetico=False):
    activo = cfg["activo"]
    if sintetico:
        precio = data.cargar_sinteticos()["oro"]
        ret_tmp = (np.log(precio / precio.shift(1)).dropna()) * 100.0
        rv = ret_tmp.rolling(21).std() * ANNUAL
        rng = np.random.default_rng(3)
        implied = (rv.shift(-5).ffill().bfill() + 3.0
                   + rng.normal(0, 2.0, len(rv)))       # implícita ≈ realizada + prima + ruido
        implied = pd.Series(np.clip(implied.values, 5, 80), index=ret_tmp.index)
    else:
        precio = data.cargar_panel([activo])[activo]
        implied = _cargar_indice(cfg["indice"])
        if implied is None:
            return None

    ret = (np.log(precio / precio.shift(1)).dropna()) * 100.0
    prev = _garch_forecast(ret)
    impl = implied.reindex(ret.index).ffill()

    r = ret.values
    n = len(ret)
    realizada = np.full(n, np.nan)
    for t in range(n - H):
        realizada[t] = np.std(r[t + 1:t + 1 + H], ddof=1) * ANNUAL
    realizada = pd.Series(realizada, index=ret.index)

    df = pd.DataFrame({"impl": impl, "prev": prev, "real": realizada}).dropna()
    if len(df) < 250:
        return None

    vender_siempre = (df["impl"] - df["real"]).values          # cosecha la prima (VRP)
    caro = (df["impl"] > df["prev"]).values                     # señal del GARCH
    estrategia = np.where(caro, 1.0, -1.0) * vender_siempre     # vende si caro, compra si barato
    mejora = estrategia - vender_siempre                        # ¿aporta el GARCH?

    r_vs, r_es, r_mj = (es.boot_media(x, bloque=BLOQUE) for x in (vender_siempre, estrategia, mejora))
    m_vs, m_es, m_mj, ic_mj, p_mj = r_vs["m"], r_es["m"], r_mj["m"], r_mj["ic"], r_mj["p"]
    barato = float(np.mean(~caro) * 100)
    corr = float(np.corrcoef(df["impl"], df["prev"])[0, 1])
    prima = float(np.mean(df["impl"] - df["real"]))

    fechas = [d.strftime("%Y-%m-%d") for d in df.index]
    # una operación cada 21 sesiones: sumar las diarias contaba cada mes 21 veces
    ix = np.arange(0, len(fechas), H)
    acum_es, acum_vs = np.cumsum(estrategia[ix]), np.cumsum(vender_siempre[ix])
    curva = [{"fecha": fechas[i], "valor": round(float(v), 1)} for i, v in zip(ix, acum_es)]
    curva2 = [{"fecha": fechas[i], "valor": round(float(v), 1)} for i, v in zip(ix, acum_vs)]

    return {
        "id": cfg["id"],
        "etiqueta": f"Volatilidad implícita · {cfg['nombre']}",
        "tipo": f"GARCH vs implícita ({cfg['indice']}) · forward-test en papel · sin opciones",
        "modelo": "vol_implicita",
        "nombre_prueba": f"Decidir con el GARCH si vender o comprar volatilidad ({cfg['nombre']})",
        "curva_nombre": "Según el GARCH",
        "color": cfg["color"],
        "headline": {"valor": round(m_mj, 2),
                     "etiqueta": "Mejora del GARCH sobre «vender vol siempre»",
                     "sufijo": " pts", "decimales": 2},
        "significancia": {"p_valor": p_mj, "ic90": ic_mj,
                          "etiqueta": "mejora sobre vender siempre (pts de vol)"},
        "cards": [
            {"k": "Prima de riesgo (implícita − realizada)", "v": f"{prima:+.2f} pts", "tono": ""},
            {"k": "Vender vol siempre (media/op.)", "v": f"{m_vs:+.2f} pts", "tono": ""},
            {"k": "Estrategia GARCH (media/op.)", "v": f"{m_es:+.2f} pts", "tono": ""},
            {"k": "Días en que el GARCH la ve barata", "v": f"{barato:.0f}%", "tono": ""},
            {"k": "Correlación implícita-GARCH", "v": f"{corr:.2f}", "tono": ""},
            {"k": "Días evaluados", "v": str(len(df)), "tono": ""},
        ],
        "diagnostico": {},
        "alarma": alarma(prev),
        "curva": curva,
        "curva2": {"nombre": "Vender vol siempre (prima)", "datos": curva2},
        "curva_color": cfg["color"],
        "curva_unidad": " pts",
        "curva_base": 0.0,
        "curva_titulo": f"P&L acumulado en papel: GARCH vs vender vol siempre ({cfg['nombre']})",
        "curva_sub": ("La línea de color condiciona por el GARCH (vende vol cuando la implícita está "
                      "cara frente a la previsión, compra cuando está barata). La gris vende vol "
                      "siempre (cosecha la prima). Si la de color no supera a la gris, el GARCH no "
                      "añade nada a lo que el mercado ya sabía. Una operación cada 21 sesiones, sin "
                      "costes. En papel; no es recomendación."),
        "nota": ("Vender volatilidad gana casi siempre y pierde muchísimo de golpe: la media positiva de la "
                 "prima es lo que se cobra por asumir ese riesgo, no dinero gratis. Medido en puntos de "
                 "volatilidad; el resultado real de una posición con opciones sería distinto."),
    }


def evaluar_todas(sintetico=False):
    out = []
    for cfg in CONFIGS:
        try:
            r = evaluar_vol_implicita(cfg, sintetico=sintetico)
            if r:
                out.append(r)
        except Exception:
            pass
    return out
