"""
forward_carteras.py — Forward-test EN VIVO de las tres carteras candidatas.
===========================================================================
Ninguna bate al mercado en rentabilidad; prometen casi lo mismo con menos riesgo:

  V1  Volatilidad objetivo (12% anual). Escala la exposición al S&P según la
      volatilidad realizada: menos cuando hay tormenta, más cuando hay calma.
  B3  Bolsa; defensivos + oro cuando se rompe la tendencia.
  C4  Bolsa 60 / bonos 40, la cartera clásica.

Este módulo NO es el backtest: es el REGISTRO EN VIVO. Cada mes calcula la posición
con los datos del cierre del mes anterior y la guarda en forward_carteras.csv ANTES
de conocer el resultado. Ese archivo no se retoca nunca.

CORRECCIONES DE ENERO DE 2027 (en la valoración, no en lo registrado):
  - La 60/40 se valoraba como si fuera 100% bolsa: el código multiplicaba el S&P por
    una «exposición» de 1,0 y los bonos no aparecían. B3 habría tenido el mismo error
    el primer mes defensivo. Ahora cada cartera se valora con sus activos de verdad.
  - El efectivo de V1 cobra el tipo corto y lo apalancado lo paga, con recargo.
  - La fila de julio de 2026 se escribió el 4 de agosto, con el mes ya terminado (Yahoo
    sirvió datos atrasados). No cuenta: un registro posterior al hecho no es un registro.

Operaciones FICTICIAS. NO es asesoramiento financiero.
"""
from __future__ import annotations
import csv
import datetime as dt
import os

import numpy as np
import pandas as pd

import estadistica as es
import registro as rg

LOG = "forward_carteras.csv"
VOL_OBJETIVO = 0.12
ACTIVOS = ["SPY", "GLD", "TLT", "XLU", "XLP"]
NOMBRES = {"V1": "Volatilidad objetivo (12%)", "B3": "Defensivos + oro al romperse la tendencia",
           "C4": "Bolsa 60 / bonos 40"}
COLORES = {"V1": "#5fb7c4", "B3": "#6ec08a", "C4": "#e8b23a"}
DEFENSIVA = {"XLU": 0.25, "XLP": 0.25, "GLD": 0.50}


def _cargar(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(111)
        idx = pd.bdate_range(end=dt.date.today(), periods=800)
        return pd.DataFrame({tk: 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.011, len(idx))))
                             for tk in ACTIVOS}, index=idx)
    import yfinance as yf
    try:
        df = yf.download(ACTIVOS, period="3y", auto_adjust=True, progress=False,
                         group_by="ticker", threads=True)
    except Exception:
        return None
    out = {}
    for tk in ACTIVOS:
        try:
            s = df[tk]["Close"].dropna()
            if len(s) > 300:
                out[tk] = s
        except Exception:
            continue
    return pd.DataFrame(out).ffill() if len(out) == len(ACTIVOS) else None


def pesos(estrategia, fila):
    """Cartera real que corresponde a una fila del registro."""
    if estrategia == "V1":
        return {"SPY": float(fila["exposicion"])}
    if estrategia == "C4":
        return {"SPY": 0.60, "TLT": 0.40}
    return {"SPY": 1.0} if fila["posicion"].startswith("SPY") else dict(DEFENSIVA)


def _posiciones(px, hoy):
    """Posición del mes de `hoy`, solo con cierres hasta el final del mes anterior: así no depende
    de qué día del mes se ejecute, y es la misma regla que mide el backtest."""
    previo = px[px.index < pd.Timestamp(hoy).replace(day=1)]
    vol = float(previo["SPY"].pct_change().tail(21).std() * np.sqrt(252))
    expo = float(np.clip(VOL_OBJETIVO / vol, 0.3, 2.0)) if vol > 0 else 1.0
    resto = (f"{(1 - expo) * 100:.0f}% en letras a corto" if expo < 0.995 else
             f"{(expo - 1) * 100:.0f}% financiado al tipo corto + 0,5%" if expo > 1.005 else "sin deuda")
    men = previo["SPY"].resample("ME").last()
    alcista = float(men.iloc[-1]) > float(men.tail(10).mean())
    return {
        "V1": {"detalle": f"SPY al {expo * 100:.0f}% · {resto}", "expo": round(expo, 2),
               "contexto": f"volatilidad del S&P al cierre del mes: {vol * 100:.1f}% anual"},
        "B3": {"detalle": "SPY al 100%" if alcista else "50% defensivos (XLU/XLP) + 50% oro (GLD)", "expo": 1.0,
               "contexto": f"SPY {'por encima' if alcista else 'por debajo'} de su media de 10 meses"},
        "C4": {"detalle": "60% SPY + 40% TLT, rebalanceo mensual", "expo": 1.0,
               "contexto": "posición fija, sin señales"}}


def leer():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _registrar(hoy, pos, px):
    """Guarda la posición del mes natural en curso si aún no está. Con datos atrasados, no escribe."""
    if (pd.Timestamp(hoy) - px.index[-1]).days > 6:
        return 0
    mes = hoy.strftime("%Y-%m")
    ya = {(r["mes"], r["estrategia"]) for r in leer()}
    nuevo, filas = not os.path.exists(LOG), 0
    with open(LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(["mes", "fecha", "estrategia", "posicion", "exposicion", "precio_spy", "registrado"])
        for k, v in pos.items():
            if (mes, k) not in ya:
                w.writerow([mes, hoy.strftime("%Y-%m-%d"), k, v["detalle"], v["expo"],
                            round(float(px["SPY"].iloc[-1]), 2), dt.datetime.now(dt.timezone.utc).isoformat()])
                filas += 1
    return filas


def resultado(px, sintetico=False):
    """{estrategia: (curva, tramos)} más el rival, con las filas registradas DENTRO de su mes."""
    validas = [r for r in leer() if r["registrado"][:7] == r["mes"]]
    out, rf = {}, es.rf_diario(px.index, sintetico)
    for k in NOMBRES:
        rs = sorted((r for r in validas if r["estrategia"] == k), key=lambda r: r["mes"])
        tr = [(rg.sesion_entrada(r["registrado"], px.index), pesos(k, r)) for r in rs]
        tr = [(d, w) for d, w in tr if d is not None]
        if tr and tr[0][0] < px.index[-1]:
            out[k] = (rg.valorar(tr, px, rf)[0], [d for d, _ in tr])
    if out:
        ini = min(t[0] for _c, t in out.values())
        out["SPY"] = (rg.valorar([(ini, {"SPY": 1.0})], px, rf)[0], [ini])
    return out


def evaluar_forward(sintetico=False):
    px = _cargar(sintetico)
    if px is None:
        return None
    hoy = dt.date.today()
    pos = _posiciones(px, hoy)
    if not sintetico:
        _registrar(hoy, pos, px)
    res = resultado(px, sintetico)
    mes = hoy.strftime("%Y-%m")
    regis = {r["estrategia"]: r for r in leer() if r["mes"] == mes}

    filas_pos = "".join(
        f"<tr><td><b>{NOMBRES[k]}</b></td><td>{regis.get(k, {}).get('posicion', v['detalle'])}</td>"
        f"<td class='est-obs'>{v['contexto']}</td></tr>" for k, v in pos.items())
    exp = {
        "id": "forward_carteras",
        "etiqueta": "Forward-test de carteras (en vivo)",
        "modelo": "forward",
        "intro": (f"<b>Posición registrada para {mes}.</b> Se escribe a primeros de mes, antes de conocer el "
                  "resultado, y se compara con comprar y mantener el S&P 500."
                  "<div class='ops-scroll' style='margin-top:12px'><table class='ops'><thead><tr>"
                  f"<th>Cartera</th><th>Posición</th><th>Por qué</th></tr></thead><tbody>{filas_pos}</tbody></table></div>"),
        "nota": ("Cada posición se compra al cierre de la primera sesión posterior al registro, con dividendos, "
                 "coste de 0,05% por cada 100% de cartera rotado, efectivo al tipo corto y deuda al tipo corto + 0,5%. "
                 "<b>Corrección de enero de 2027:</b> hasta entonces la 60/40 se valoraba por error como si "
                 "fuera 100% bolsa. La fila de julio de 2026 se escribió cuando el mes ya había terminado y "
                 "no cuenta. El registro completo está en <code>forward_carteras.csv</code>. Operaciones "
                 "ficticias. No es recomendación de inversión."),
    }
    if not res:
        return exp | {"tipo": "3 carteras · registro mensual · operaciones ficticias", "sin_datos": True,
                      "sin_datos_txt": "El registro acaba de empezar."}
    spy = res["SPY"][0]
    filas, curvas = [], [{"nombre": "S&P 500 (comprar y mantener)", "color": "#8b95a1", "datos": rg.puntos_curva(spy)}]
    def caida(s):
        return float((s / s.cummax() - 1).min() * 100)
    difs = {}
    for k in NOMBRES:
        if k not in res:
            continue
        c, ent = res[k]
        base = spy.reindex(c.index)
        a, b = (c.iloc[-1] - 1) * 100, (base.iloc[-1] / base.iloc[0] - 1) * 100
        difs[k] = a - b
        filas.append(f"<tr><td>{NOMBRES[k]}</td><td class='{'pos' if a >= 0 else 'neg'}'>{a:+.2f}%</td>"
                     f"<td class='est-obs'>{b:+.2f}%</td><td class='{'pos' if a > b else 'neg'}'>{a - b:+.2f}</td>"
                     f"<td>{caida(c):.1f}%</td><td class='est-obs'>{caida(base):.1f}%</td></tr>")
        curvas.append({"nombre": NOMBRES[k], "color": COLORES[k], "datos": rg.puntos_curva(c)})
    c, ent = res["V1"]
    tv, tb = rg.por_tramos(c, ent), rg.por_tramos(spy.reindex(c.index), ent)
    mejor = max(difs, key=difs.get)
    return exp | {
        "tipo": f"3 carteras · {len(ent)} meses registrados desde {c.index[0]:%d/%m/%Y} · operaciones ficticias",
        "headline": {"valor": round(difs["V1"], 2), "sufijo": " pts", "decimales": 2,
                     "etiqueta": "Volatilidad objetivo frente a comprar y mantener, desde el inicio"},
        "significancia": rg.significancia([x[2] - y[2] for x, y in zip(tv, tb)], "comprar y mantener"),
        "cards": [],
        "curvas": curvas,
        "curva_base": 1.0,
        "curva_unidad": "×",
        "curva_titulo": "Un euro en cada cartera desde el primer registro",
        "curva_sub": "Datos diarios con dividendos. Unos meses no demuestran nada: la espera es parte del método.",
        "tabla": ("<div class='ops-scroll'><table class='ops'><thead><tr><th>Cartera</th><th>Acumulado</th>"
                  "<th>S&P 500</th><th>Diferencia (pts)</th><th>Caída máx.</th><th>Caída del S&P</th></tr></thead>"
                  f"<tbody>{''.join(filas)}</tbody></table></div>"),
        "resumen_vivo": {"texto": f"{NOMBRES[mejor]} es la que mejor va: {difs[mejor]:+.2f} pts frente al S&P 500",
                         "difs": {k: round(v, 2) for k, v in difs.items()}, "meses": len(ent), "mes": mes,
                         "posiciones": {k: {"posicion": regis.get(k, {}).get("posicion", v["detalle"]),
                                            "contexto": v["contexto"]} for k, v in pos.items()}},
    }
