#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_figuras.py — Avisos de figuras técnicas en velas diarias (INFORMATIVO, no señal).
=======================================================================================
Escanea el S&P 500, detecta las figuras que se completan en la ÚLTIMA sesión (reglas fijas
de figuras.py) y los valores muy comprimidos, y los publica con el veredicto histórico que
en ese momento tenga el laboratorio. Cada hallazgo se apunta y se avisa una sola vez.
"""
from __future__ import annotations
import argparse
import datetime as dt

import numpy as np

import avisos
import escaner_senales_telegram as esc
import figuras

LOG = "figuras_log.csv"
LOG_COMP = "compresion_log.csv"
UMBRAL_FUERZA = 35   # solo avisa de rupturas decisivas (movimiento ≥ ~1·ATR)
TOP_COMP = 10        # nº máximo de compresiones avisadas por corrida
DIAS_DEDUP_COMP = 14  # no repetir una compresión avisada hace menos de N días


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--tickers", nargs="*")
    args = ap.parse_args()
    avisos.REAL = args.telegram
    import data

    inicio = (dt.date.today() - dt.timedelta(days=420)).isoformat()
    datos = data.descargar_ohlcv((args.tickers or esc.obtener_sp500()) + ["SPY"], inicio)
    if "SPY" not in datos:
        raise SystemExit("Sin datos del índice: no se puede saber cuál es la última sesión.")
    sesion = datos.pop("SPY").index[-1]
    fecha = sesion.strftime("%Y-%m-%d")
    vistas = {(r["ticker"], r["fecha"], r["figura"]) for r in avisos.leer(LOG)}
    limite = (sesion - dt.timedelta(days=DIAS_DEDUP_COMP)).strftime("%Y-%m-%d")
    recientes = {r["ticker"] for r in avisos.leer(LOG_COMP) if r["fecha"] >= limite}

    hallazgos, compresiones = [], []
    for tk, df in datos.items():
        if len(df) < 120 or df.index[-1] != sesion:
            continue
        H, L, C = (np.asarray(df[k].values, float) for k in ("High", "Low", "Close"))
        n = len(C)
        fz = figuras.fuerza_figura(H, L, C, n - 1)
        if fz >= UMBRAL_FUERZA:
            for tipo in {t for i, t, _d in figuras.detectar(H, L, C) if i == n - 1}:
                if (tk, fecha, tipo) not in vistas:
                    hallazgos.append({"ticker": tk, "figura": tipo, "precio": float(C[-1]), "fuerza": int(fz)})
        rc = figuras.radar_compresion(H, L, C)
        if rc and tk not in recientes:
            compresiones.append({"ticker": tk, "precio": float(C[-1]), **rc})

    vd = avisos.veredictos("figuras_tecnicas")
    print(f"Sesión {fecha}: {len(hallazgos)} figuras y {len(compresiones)} compresiones nuevas")
    avisos.anexar(LOG, ["ticker", "fecha", "figura", "precio", "registrado"],
                  [[h["ticker"], fecha, h["figura"], f"{h['precio']:.2f}", avisos.ahora()] for h in hallazgos])
    nuevas = sorted(compresiones, key=lambda c: -c["fuerza"])[:TOP_COMP]
    avisos.anexar(LOG_COMP, ["ticker", "fecha", "precio", "fuerza", "box_lo", "box_hi", "registrado"],
                  [[c["ticker"], fecha, f"{c['precio']:.2f}", int(c["fuerza"]), c["box_lo"], c["box_hi"], avisos.ahora()]
                   for c in nuevas])

    if hallazgos:
        orden = {"favor": 0, "contra": 1}
        hallazgos.sort(key=lambda h: (orden.get(vd.get(h["figura"]), 2), -h["fuerza"]))
        lineas = [f"📐 FIGURAS TÉCNICAS · sesión del {avisos.fecha_es(fecha)}",
                  "Rupturas decisivas del día. Informativo, no señal. " + avisos.leyenda("figuras_tecnicas", vd), ""]
        lineas += [f"{avisos.EMOJI[vd.get(h['figura'], 'nada')]} {figuras.FIGURAS[h['figura']][0]} · {h['ticker']} · "
                   f"{avisos.num(h['precio'], 2, False)} $ · fuerza {h['fuerza']}" for h in hallazgos]
        avisos.publicar("\n".join(lineas), args.telegram)
    if nuevas:
        v = vd.get("compresion", "nada")
        lineas = [f"🎯 RADAR DE COMPRESIÓN · sesión del {avisos.fecha_es(fecha)}",
                  "Valores muy contraídos: lo normal es que pronto se muevan más, sin que se sepa hacia dónde. "
                  + {"nada": "Seguir la ruptura no ha dado ventaja en nuestro histórico.",
                     "favor": "Seguir la ruptura ha dado cierta ventaja en nuestro histórico.",
                     "contra": "Seguir la ruptura ha perdido dinero en nuestro histórico."}[v], ""]
        lineas += [f"• {c['ticker']} · {avisos.num(c['precio'], 2, False)} $ · rango "
                   f"{avisos.num(c['box_lo'], 2, False)}–{avisos.num(c['box_hi'], 2, False)} · compresión {int(c['fuerza'])}/100"
                   for c in nuevas]
        avisos.publicar("\n".join(lineas), args.telegram)


if __name__ == "__main__":
    main()
