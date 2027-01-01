#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_figuras_mensual.py — Figuras en velas MENSUALES (INFORMATIVO).
===================================================================
Se ejecuta con el bot diario, pero solo habla una vez al mes: la primera vez que la vela
del mes anterior está cerrada. Son figuras escasas, lentísimas y a toro pasado: contexto
de fondo, NO una señal.
"""
from __future__ import annotations
import argparse
import datetime as dt

import numpy as np
import yfinance as yf

import avisos
import escaner_senales_telegram as esc
import figuras

UNIVERSO = 200        # se escanea una vez al mes; podemos abarcar más valores
UMBRAL_FUERZA = 30    # umbral algo más bajo: en mensual todo es de mayor tamaño


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--tickers", nargs="*")
    args = ap.parse_args()
    avisos.REAL = args.telegram

    mes = (dt.date.today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    clave = f"mensual:{mes}"
    if avisos.ya_dicho(clave):
        print(f"Las figuras de {mes} ya se publicaron.")
        return
    tickers = args.tickers or esc.obtener_sp500()[:UNIVERSO]
    hall, vistos = [], 0
    for j in range(0, len(tickers), 40):
        trozo = tickers[j:j + 40]
        try:
            df = yf.download(trozo, period="15y", interval="1mo", group_by="ticker",
                             auto_adjust=True, progress=False, threads=True)
        except Exception:
            continue
        for tk in trozo:
            try:
                sub = df[tk].dropna()
                sub = sub[sub.index.strftime("%Y-%m") <= mes]        # fuera el mes en curso
            except Exception:
                continue
            if len(sub) < 40 or sub.index[-1].strftime("%Y-%m") != mes:
                continue
            vistos += 1
            H, L, C = (np.asarray(sub[k].values, float) for k in ("High", "Low", "Close"))
            fz = figuras.fuerza_figura(H, L, C, len(C) - 1)
            if fz >= UMBRAL_FUERZA:
                for tipo in {t for i, t, _d in figuras.detectar(H, L, C) if i == len(C) - 1}:
                    hall.append({"ticker": tk, "figura": tipo, "precio": float(C[-1]), "fuerza": int(fz)})
    print(f"{mes}: {vistos} valores con la vela cerrada, {len(hall)} figuras")
    if vistos < 0.5 * len(tickers):
        print("Todavía falta la vela de muchos valores: se reintentará mañana.")
        return
    if hall:
        vd = avisos.veredictos("figuras_mensual")
        hall.sort(key=lambda h: -h["fuerza"])
        lineas = [f"📅 FIGURAS MENSUALES · {mes[5:]}/{mes[:4]}",
                  "Figuras completadas al cierre del mes. Informativo, no señal. "
                  + avisos.leyenda("figuras_mensual", vd), ""]
        lineas += [f"{avisos.EMOJI[vd.get(h['figura'], 'nada')]} {figuras.FIGURAS[h['figura']][0]} · {h['ticker']} · "
                   f"{avisos.num(h['precio'], 2, False)} $ · fuerza {h['fuerza']}" for h in hall]
        avisos.publicar("\n".join(lineas), args.telegram)
    avisos.apunta(clave)


if __name__ == "__main__":
    main()
