"""
hipotesis2.py — Cuatro anomalías clásicas de acciones, probadas a la vez.
=========================================================================
Formuladas ANTES de mirar los datos, cada una con su razón económica:

  H4. MOMENTUM DE SERIE TEMPORAL (índice). Estar dentro del mercado cuando está
      sobre su media de 10 meses, fuera cuando está debajo. Razón: los inversores
      reaccionan tarde a los cambios de tendencia. Su promesa NO es más retorno,
      sino MENOS caída máxima.

  H5. BAJA VOLATILIDAD. Las acciones menos volátiles rinden más ajustado a riesgo.
      Razón: quien no puede apalancarse sobrepaga por las volátiles buscando
      retorno, abaratando las tranquilas.

  H6. REVERSIÓN MENSUAL CROSS-SECTIONAL. Comprar los peores del mes pasado y
      vender los mejores. Razón: presión de liquidez a fin de mes que se revierte.

  H7. TAMAÑO (proxy por volatilidad estructural). Los valores más pequeños rinden
      más. Razón: prima de riesgo y menor cobertura de analistas.

  H8. INCLUSIÓN EN EL ÍNDICE. No evaluada: exige fechas de alta que no tenemos.

CORRECCIONES DE ENERO DE 2027 (las hipótesis no cambian, la medición sí):
  - H4 promediaba PRECIOS: cada valor que empezaba a cotizar a mitad de muestra metía
    un salto ficticio en el índice. Ahora promedia retornos diarios, y el coste se
    cobra al cambiar de posición, no cada mes que se está dentro.
  - H5 escalaba el quintil tranquilo con la volatilidad de TODA la muestra (futuro
    incluido) y apalancarse salía gratis. Ahora la escala usa los 36 meses anteriores
    y la deuda paga el tipo corto + 50 pb.
  - El coste de H5-H7 depende de cuántos valores rotan de verdad cada mes.

NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

ANOS = 20
N_TICKERS = 100
COSTE = 0.05          # % por cada 100% de cartera comprado o vendido
SPREAD_FIN = 0.005    # apalancarse cuesta el tipo corto + 50 pb


def _panel(sintetico=False, n_tickers=N_TICKERS):
    if sintetico:
        rng = np.random.default_rng(31)
        n, k = 3000, 40
        idx = pd.bdate_range("2014-01-01", periods=n)
        r = rng.normal(0.0003, 0.014, (n, k))
        return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx,
                            columns=[f"SYN{i}" for i in range(k)])
    import datetime as dt
    import yfinance as yf
    import escaner_senales_telegram as esc
    inicio = (dt.date.today() - dt.timedelta(days=int(ANOS * 365.25))).isoformat()
    tickers = esc.obtener_sp500()[:n_tickers]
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
                if len(s) > 1200:
                    cierres[tk] = s
            except Exception:
                continue
    if len(cierres) < 20:
        return None
    return pd.DataFrame(cierres).ffill()


def indice_equiponderado(px):
    """Índice a partir de la media de RETORNOS: que un valor empiece a cotizar no lo mueve."""
    return (1.0 + px.pct_change().mean(axis=1).fillna(0.0)).cumprod()


def _quintiles(ret, clave):
    """Retorno mensual del quintil bajo y del alto de `clave` (conocida el mes anterior), ya
    neto de lo que cuesta rotar los valores que entran y salen."""
    filas, antes = {}, {"bajo": set(), "alto": set()}
    for i in range(1, len(ret)):
        v, r = clave.iloc[i - 1], ret.iloc[i]
        m = v.notna() & r.notna()
        if m.sum() < 20:
            continue
        lo, hi = v[m].quantile([0.2, 0.8])
        fila = {}
        for nombre, cond in (("bajo", v <= lo), ("alto", v >= hi)):
            dentro = set(v.index[m & cond])
            nuevos = len(dentro - antes[nombre]) / max(1, len(dentro))
            fila[nombre] = r[list(dentro)].mean() - 2 * nuevos * COSTE / 100.0
            antes[nombre] = dentro
        filas[ret.index[i]] = fila
    return pd.DataFrame.from_dict(filas, orient="index")


def _lote(px, sintetico):
    men = es.mensual(px)
    ret = men.pct_change()
    rf, _ = es.rf_mensual(ret.index, sintetico)
    r1 = px.pct_change()
    vol1 = r1.rolling(252).std().resample("ME").last().reindex(ret.index)
    vol3 = r1.rolling(756).std().resample("ME").last().reindex(ret.index)
    bloques = []

    ind = es.mensual(indice_equiponderado(px))
    rind = ind.pct_change()
    x = (ind - ind.rolling(10).mean()).shift(1)
    bloques.append(es.comparar(
        "H4 · Momentum del índice (media de 10 meses)",
        "Estar dentro cuando el índice está sobre su media de 10 meses y en efectivo remunerado cuando "
        "no. Su promesa no es más retorno sino <b>menos caída</b>: la prueba que le toca es la de caída máxima.",
        "#6ec08a", es.conmutar(es.senal(x > 0, x), rind, rf, COSTE), rind,
        "el mismo índice, comprar y mantener", rf))

    q = _quintiles(ret, vol1)
    esc = (q["alto"].rolling(36).std() / q["bajo"].rolling(36).std()).shift(1).clip(1.0, 3.0)
    f = rf.reindex(q.index)
    bloques.append(es.comparar(
        "H5 · Baja volatilidad (a igual riesgo)",
        "Quien no puede apalancarse sobrepaga por las acciones volátiles, abaratando las tranquilas. La "
        "anomalía se define a IGUAL RIESGO: el quintil tranquilo se apalanca, pagando por ello, hasta la "
        "volatilidad que el agitado tuvo en los 36 meses anteriores "
        f"(escala media {esc.mean():.2f}×).",
        "#5fb7c4", esc * q["bajo"] - (esc - 1.0) * (f + SPREAD_FIN / 12.0), q["alto"],
        "el quintil más volátil", rf))

    q = _quintiles(ret, ret)
    bloques.append(es.comparar(
        "H6 · Reversión mensual (peores − mejores)",
        "Presión de liquidez a fin de mes que se revierte: los más castigados rebotarían frente a los más "
        "subidos. Es relativa, no absoluta como H2.",
        "#d2566a", q["bajo"], q["alto"], "el quintil que más subió el mes anterior", rf))

    q = _quintiles(ret, vol3)
    bloques.append(es.comparar(
        "H7 · Tamaño (proxy por volatilidad estructural)",
        "Los valores más pequeños rendirían más por prima de riesgo y menor cobertura. AVISO: dentro del "
        "S&P 500 todas las empresas son grandes y no disponemos de capitalización histórica; el proxy es "
        "pobre, es casi H5 dada la vuelta, y el sesgo de supervivencia lo infla más que a ninguna otra.",
        "#b48ad6", q["alto"], q["bajo"], "el quintil menos volátil a 3 años", rf))
    for b in bloques[1:]:
        if b:
            b["alerta"] = "supervivencia"
    return [b for b in bloques if b]


def backtest_hipotesis2(sintetico=False):
    px = _panel(sintetico)
    if px is None or px.shape[1] < 20:
        return None
    bloques = _lote(px, sintetico)
    if not bloques:
        return None
    n, favor, contra = es.cerrar_lote(bloques)
    return {
        "id": "hipotesis_nuevas",
        "etiqueta": "Hipótesis nuevas (momentum, baja vol, reversión, tamaño)",
        "tipo": f"{len(bloques)} hipótesis con fundamento · {px.shape[1]} valores · FDR conjunto · neto de costes",
        "modelo": "hipotesis2",
        "figuras_panel": True,
        "intro": ("Cuatro anomalías con razón económica previa, formuladas antes de mirar los datos, con "
                  "rebalanceo mensual y costes." + es.detalle(bloques)),
        "figuras": bloques,
        "n_celdas": n,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": es.texto_fdr(n, favor, contra),
        "nota": (es.NOTA_METRICAS + "<b>Sesgo de supervivencia:</b> el universo son los miembros ACTUALES del "
                 "S&P 500. Las empresas volátiles o castigadas que quebraron no están, y eso mejora "
                 "artificialmente a los quintiles «alto» de H5 y H7 y «bajo» de H6. Umbrales fijados de "
                 f"antemano (quintiles, media de 10 meses); coste de {COSTE}% por cada 100% de cartera "
                 "rotado. H8 (inclusión en el índice) no se evalúa: exige la fecha de entrada de cada "
                 "valor en el índice, que no está en los precios. No es recomendación de inversión."),
    }
