#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_ventas.py — Avisos de SALIDA del KONCORDE
===============================================
Para cada compra registrada en senales_log.csv busca la primera sesión posterior en que
el «marrón» cruza su media a la baja: es la señal de venta, simétrica a la de compra. La
apunta en ventas_log.csv y avisa al canal de las que se han producido en la ÚLTIMA sesión.

Se revisa toda la historia desde la compra, no solo el último día: antes, si una ejecución
fallaba o llegaba tarde, esa posición no se cerraba nunca.

Uso:  python senal_ventas.py            (ensayo: imprime)
      python senal_ventas.py --telegram (publica)
NO es asesoramiento financiero.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timedelta

import avisos
import koncorde_forward as kf

SELLS = "ventas_log.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true", help="publicar el aviso en el canal")
    args = ap.parse_args()
    avisos.REAL = args.telegram

    vendidas = {(r["ticker"], r["fecha_compra"]) for r in avisos.leer(SELLS)}
    abiertas = [s for s in kf.leer_senales() if (s["ticker"], s["fecha"]) not in vendidas]
    print(f"Posiciones abiertas a revisar: {len(abiertas)}")
    if not abiertas:
        return
    import data
    desde = (datetime.strptime(min(s["fecha"] for s in abiertas), "%Y-%m-%d") - timedelta(days=420)).strftime("%Y-%m-%d")
    datos = data.descargar_ohlcv([s["ticker"] for s in abiertas] + ["SPY"], desde)
    indice = datos.pop("SPY", None)
    if indice is None:
        raise SystemExit("Sin datos del índice: no se revisan las salidas.")
    ops, _ = kf.operar(abiertas, datos, indice)
    cerradas = [o for o in ops if o.get("fecha_venta")]
    avisos.anexar(SELLS, ["ticker", "fecha_compra", "fecha_venta", "precio_venta", "registrado"],
                  [[o["ticker"], o["fecha"], o["fecha_venta"], f"{o['precio_venta']:.4f}", avisos.ahora()] for o in cerradas])
    sesion = indice.index[-1].strftime("%Y-%m-%d")
    hoy = sorted((o for o in cerradas if o["fecha_venta"] == sesion), key=lambda o: -o["retorno"])
    print(f"Salidas registradas: {len(cerradas)} · de la última sesión ({sesion}): {len(hoy)}")
    if not hoy:
        return
    lineas = [f"🔻 SALIDAS KONCORDE · sesión del {avisos.fecha_es(sesion)}",
              "El indicador ha girado a la baja en estas posiciones del registro. Entre paréntesis, el S&P 500 "
              "en el mismo periodo.", ""]
    lineas += [f"{'🟢' if o['retorno'] > o['indice'] else '🔴'} {o['ticker']} · {avisos.num(o['precio_venta'], 2, False)} $ · "
               f"{avisos.num(o['retorno'])}% desde la compra del {avisos.fecha_es(o['fecha'])[:5]} ({avisos.num(o['indice'])}%)"
               for o in hoy]
    lineas += ["", "🟢 mejor que el índice · 🔴 peor que el índice"]
    avisos.publicar("\n".join(lineas), args.telegram)


if __name__ == "__main__":
    main()
