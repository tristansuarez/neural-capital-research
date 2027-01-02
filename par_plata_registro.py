#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
par_plata_registro.py — Registro de las divergencias del par oro-plata.
=======================================================================
Si el ratio oro/plata se aleja mucho de su media (|z| >= 2), la hipótesis dice que vuelve.
En nuestro histórico NO se ha cumplido; el registro sigue para medirlo también en vivo.

  z alto -> plata barata frente al oro -> COMPRAR plata
  z bajo -> plata cara frente al oro   -> VENDER plata

    python par_plata_registro.py              ensayo: calcula e imprime
    python par_plata_registro.py --guardar    apunta la divergencia, si la hay
NO es recomendación de inversión.
"""

import argparse

import numpy as np

import avisos
import data
from models import GoldSilverPairs

LOG = "senal_plata_log.csv"
Z_ENTRY = 2.0


def calcular_senal(panel=None):
    if panel is None:
        panel = data.cargar_panel(["oro", "plata"])
    m = GoldSilverPairs(z_entry=Z_ENTRY)
    m.fit(panel)

    oro = float(panel["oro"].iloc[-1])
    plata = float(panel["plata"].iloc[-1])
    ratio = oro / plata
    fecha = panel.index[-1].strftime("%Y-%m-%d")

    if not m.cointegrated:
        return {"fecha": fecha, "plata": round(plata, 2), "oro": round(oro, 2),
                "ratio": round(ratio, 1), "z": None, "accion": "SIN SEÑAL",
                "motivo": "el par no está cointegrado ahora"}

    z = (np.log(oro) - m.beta * np.log(plata) - m.alpha - m.spread_mean) / m.spread_std
    z = float(z)
    if z >= Z_ENTRY:
        accion = "COMPRAR"
    elif z <= -Z_ENTRY:
        accion = "VENDER"
    else:
        accion = "SIN SEÑAL"
    return {"fecha": fecha, "plata": round(plata, 2), "oro": round(oro, 2),
            "ratio": round(ratio, 1), "z": round(z, 2), "accion": accion, "motivo": ""}


def registrar(s):
    """Guarda la divergencia en el CSV (una por sesión). Devuelve True si era nueva."""
    if any(r["fecha"] == s["fecha"] for r in avisos.leer(LOG)):
        return False
    avisos.anexar(LOG, ["fecha", "precio_plata", "precio_oro", "ratio_oro_plata", "z", "accion_plata", "registrado"],
                  [[s["fecha"], s["plata"], s["oro"], s["ratio"], "" if s["z"] is None else s["z"], s["accion"], avisos.ahora()]])
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guardar", action="store_true", help="Apuntar la divergencia.")
    avisos.REAL = ap.parse_args().guardar
    s = calcular_senal()
    print(f"Plata: {s['accion']}  z={s['z']}  ratio={s['ratio']}  {s['motivo']}")
    if s["accion"] != "SIN SEÑAL":
        print("Apuntada" if registrar(s) else "Ya estaba apuntada")


if __name__ == "__main__":
    main()
