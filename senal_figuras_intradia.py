#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_figuras_intradia.py — Resumen diario de figuras en velas de 1 hora (INFORMATIVO).
======================================================================================
Una vez por sesión, ya cerrado el mercado, resume las rupturas decisivas que hubo en velas
de 1 hora.

Antes intentaba avisar en directo cada 30 minutos, pero GitHub Actions retrasa esas
ejecuciones varias horas: la mayoría caía fuera de sesión y no decía nada, y cuando
coincidía miraba la vela en curso, que aún podía deshacerse. Un resumen de velas cerradas
es lo que esta infraestructura puede cumplir.
"""
from __future__ import annotations
import argparse

import numpy as np
import pandas as pd
import yfinance as yf

import avisos
import escaner_senales_telegram as esc
import figuras

UNIVERSO = 120       # nº de valores escaneados (acotado para no saturar Yahoo)
UMBRAL_FUERZA = 35   # solo rupturas decisivas
MAXIMO = 20          # las más fuertes; el resto se cuenta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--tickers", nargs="*")
    args = ap.parse_args()
    avisos.REAL = args.telegram

    tickers = args.tickers or esc.obtener_sp500()[:UNIVERSO]
    series = {}
    for j in range(0, len(tickers), 40):
        trozo = tickers[j:j + 40]
        try:
            df = yf.download(trozo, period="60d", interval="1h", group_by="ticker",
                             auto_adjust=True, progress=False, threads=True)
        except Exception:
            continue
        for tk in trozo:
            try:
                sub = df[tk].dropna()
            except Exception:
                continue
            if len(sub) >= 120:
                idx = sub.index.tz_localize("UTC") if sub.index.tz is None else sub.index
                series[tk] = sub.set_axis(idx.tz_convert("America/New_York"))
    if not series:
        raise SystemExit("Yahoo no ha servido velas de 1 hora.")
    ahora = pd.Timestamp.now(tz="America/New_York")
    ultima = max(s.index[-1] for s in series.values())
    if ultima.date() == ahora.date() and ahora.hour < 16:
        print("La sesión sigue abierta: el resumen se hace al cierre.")
        return
    dia = ultima.date()
    clave = f"intradia:{dia}"
    if avisos.ya_dicho(clave):
        print(f"La sesión del {dia} ya está resumida.")
        return

    hall = []
    for tk, s in series.items():
        H, L, C = (np.asarray(s[k].values, float) for k in ("High", "Low", "Close"))
        for i, tipo in {(i, t) for i, t, _d in figuras.detectar(H, L, C) if s.index[i].date() == dia}:
            fz = figuras.fuerza_figura(H, L, C, i)
            if fz >= UMBRAL_FUERZA:
                hall.append({"ticker": tk, "figura": tipo, "precio": float(C[i]), "fuerza": int(fz),
                             "hora": s.index[i].tz_convert("Europe/Madrid").strftime("%H:%M")})
    print(f"Sesión {dia}: {len(hall)} rupturas decisivas en velas de 1 hora")
    if hall:
        vd = avisos.veredictos("figuras_intradia")
        hall.sort(key=lambda h: -h["fuerza"])
        lineas = [f"⏱️ FIGURAS INTRADÍA (velas de 1 h) · sesión del {dia:%d/%m/%Y}",
                  "Resumen tras el cierre. Informativo, no señal. " + avisos.leyenda("figuras_intradia", vd), ""]
        lineas += [f"{avisos.EMOJI[vd.get(h['figura'], 'nada')]} {h['hora']} · {figuras.FIGURAS[h['figura']][0]} · "
                   f"{h['ticker']} · {avisos.num(h['precio'], 2, False)} $ · fuerza {h['fuerza']}" for h in hall[:MAXIMO]]
        if len(hall) > MAXIMO:
            lineas.append(f"… y {len(hall) - MAXIMO} más, menos decisivas.")
        lineas += ["", "Horas peninsulares, de inicio de la vela."]
        avisos.publicar("\n".join(lineas), args.telegram)
    avisos.apunta(clave)


if __name__ == "__main__":
    main()
