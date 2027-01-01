"""
momentum_tsm.py — Momentum de serie temporal (H4), estudiado como PROTECCIÓN.
=============================================================================
Dentro del activo cuando cierra el mes por encima de su media de N meses; en
efectivo remunerado cuando no. La hipótesis nunca prometió ganar más: promete
CAER MENOS. Por eso la prueba que decide es la de caída máxima.

  1. ¿Aguanta con distintas medias (6, 8, 10 y 12 meses)? Si solo funciona con una,
     es ajuste de parámetro.
  2. ¿Aguanta en varios activos (S&P 500, oro, plata, cobre)?
  3. ¿Aguanta en las dos mitades de la historia?

Son 4 activos × 4 medias con tres pruebas cada una (rentabilidad, Sharpe y caída),
todas bajo el mismo FDR. Hasta enero de 2027 este módulo contaba en cuántas
combinaciones «mejoraba» la estrategia, sin ninguna prueba estadística: las 16 usan
los mismos cuatro activos y se parecen tanto entre sí que contarlas no demuestra nada.
NO es asesoramiento financiero.
"""
from __future__ import annotations
import pandas as pd

import data
import estadistica as es

MEDIAS = [6, 8, 10, 12]
COSTE = 0.05          # % por cambio de posición
ANOS = 20             # como los demás lotes: con 15 años quedaba fuera 2008, la caída que importa
ACTIVOS = [("sp500_dividendos", "S&P 500", "#6ec08a"), ("oro", "Oro", "#e8b23a"),
           ("plata", "Plata", "#c0c5cc"), ("cobre", "Cobre", "#d08a5a")]


def _cargar(sintetico):
    if sintetico:
        syn = data.cargar_sinteticos()
        return [(c, c.capitalize(), "#6ec08a", syn[c]) for c in syn.columns]
    out = []
    for clave, nombre, color in ACTIVOS:
        try:
            s = data.cargar_panel([clave], ANOS)[clave]
        except Exception:
            continue
        if len(s) > 1500:
            out.append((clave, nombre, color, s))
    return out


def evaluar_tsm(sintetico=False):
    bloques, mitades = [], []
    for _clave, nombre, color, px in _cargar(sintetico):
        men = es.mensual(px)
        ret = men.pct_change()
        rf, _ = es.rf_mensual(ret.index, sintetico)
        for v in MEDIAS:
            x = (men - men.rolling(v).mean()).shift(1)      # decisión con el cierre anterior
            s = es.senal(x > 0, x)
            est = es.conmutar(s, ret, rf, COSTE)
            b = es.comparar(f"{nombre} · media de {v} meses", "", color, est, ret,
                            f"{nombre.lower() if nombre != 'S&P 500' else nombre}, comprar y mantener", rf)
            if not b:
                continue
            b["fuera_pct"] = round(float((s.dropna() == 0).mean() * 100))
            bloques.append(b)
            if v == 10:
                d = pd.DataFrame({"e": est, "b": ret, "rf": rf}).dropna()
                for etq, sub in (("1ª mitad", d.iloc[:len(d) // 2]), ("2ª mitad", d.iloc[len(d) // 2:])):
                    me, mb = es.metricas(sub["e"], sub["rf"]), es.metricas(sub["b"], sub["rf"])
                    if me and mb:
                        mitades.append(
                            f"<tr><td>{nombre}</td><td>{etq} ({sub.index[0]:%Y}-{sub.index[-1]:%Y})</td>"
                            f"<td class='{'pos' if me['sharpe'] > mb['sharpe'] else 'neg'}'>{me['sharpe']}</td>"
                            f"<td class='est-obs'>{mb['sharpe']}</td>"
                            f"<td class='{'pos' if me['dd'] > mb['dd'] else 'neg'}'>{me['dd']}%</td>"
                            f"<td class='est-obs'>{mb['dd']}%</td></tr>")
    if not bloques:
        return None
    n, favor, contra = es.cerrar_lote(bloques)
    menos = sum(b["comp"]["ddd"] > 0 for b in bloques)
    firmes = sum(b["comp"]["ddd_fdr"] and b["comp"]["ddd"] > 0 for b in bloques)
    fuera = sorted(b["fuera_pct"] for b in bloques)
    return {
        "id": "momentum_tsm",
        "etiqueta": "Momentum de serie temporal (protección)",
        "tipo": f"{len(bloques)} combinaciones de activo y media · FDR conjunto · neto de costes",
        "modelo": "tsm",
        "figuras_panel": True,
        "intro": ("Estar dentro del activo solo cuando cierra el mes por encima de su media, y en efectivo "
                  "remunerado el resto del tiempo. No promete ganar más, promete caer menos. "
                  f"La caída máxima observada baja en <b>{menos} de {len(bloques)}</b> combinaciones; "
                  f"esa mejora supera la prueba estadística en <b>{firmes}</b>. Las caídas grandes son "
                  "tan pocas (dos o tres en toda la muestra) que demostrar protección exige mucha más "
                  "historia de la que hay."),
        "figuras": bloques,
        "n_celdas": n,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": es.texto_fdr(n, favor, contra),
        "nota": (es.NOTA_METRICAS + "Las 16 combinaciones comparten activos y se parecen mucho entre sí: no "
                 f"son 16 confirmaciones independientes. Meses fuera del mercado: entre el {fuera[0]}% y el "
                 f"{fuera[-1]}%. Coste de {COSTE}% por cambio de posición. El S&P 500 incluye dividendos."
                 + (("<br><br><b>¿Aguanta en las dos mitades de la historia?</b> (media de 10 meses)"
                     "<div class='ops-scroll'><table class='ops'><thead><tr><th>Activo</th><th>Periodo</th>"
                     "<th>Sharpe</th><th>Sharpe rival</th><th>Caída máx.</th><th>Caída rival</th></tr></thead>"
                     f"<tbody>{''.join(mitades)}</tbody></table></div>") if mitades else "")
                 + "No es recomendación de inversión."),
    }
