#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
koncorde_ventas.py — Registro de SALIDAS del KONCORDE.
======================================================
Para cada compra de senales_log.csv busca la primera sesión posterior en que el «marrón»
cruza su media a la baja, que es la venta, y la apunta en ventas_log.csv. Revisa toda la
historia desde la compra: si una ejecución falla o llega tarde, la salida se recupera.

    python koncorde_ventas.py              ensayo: calcula e imprime
    python koncorde_ventas.py --guardar    apunta las salidas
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
    ap.add_argument("--guardar", action="store_true", help="apuntar las salidas")
    args = ap.parse_args()
    avisos.REAL = args.guardar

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
    print(f"Salidas nuevas: {len(cerradas)}")


if __name__ == "__main__":
    main()
