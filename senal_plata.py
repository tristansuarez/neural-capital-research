#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_plata.py
==============
Aviso experimental del par oro-plata: cuándo el ratio se ha alejado mucho de su media.

La hipótesis (que vuelve) NO se ha cumplido en nuestros datos: tras las divergencias el
par siguió alejándose más veces de las que volvió. El aviso se mantiene porque es un
registro en vivo, y cada mensaje lleva el resultado histórico del día.

Idea: si el ratio oro/plata se aleja mucho de su media (la plata se pone barata
o cara respecto al oro), apostamos a que vuelve. Solo dispara cuando la
desviación es grande (|z| >= entrada). Cada señal se registra en
senal_plata_log.csv para poder medirla a futuro sin sesgo, igual que el KONCORDE.

  z alto  -> plata barata vs oro -> COMPRAR plata
  z bajo  -> plata cara  vs oro  -> VENDER plata

NO es recomendación de inversión. Es una desviación estadística, no una
predicción del precio.
"""

import argparse
from datetime import date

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


def _medido():
    pts = (avisos.experimento("par_oro_plata").get("horizonte") or {}).get("puntos", [])
    if not pts:
        return "Veredicto histórico no disponible hoy."
    return ("Apostar a que vuelve ha rendido de media, en nuestro histórico: "
            + " · ".join(f"{p['etiqueta']} {avisos.num(p['valor'])}%" for p in pts) + ".")


def mensaje(s):
    if s["accion"] == "SIN SEÑAL":
        det = s["motivo"] or (f"z = {avisos.num(s['z'], 2)}σ" if s["z"] is not None else "")
        return f"🥇🥈 PAR ORO-PLATA · {avisos.fecha_es(s['fecha'])}\nSin divergencia destacable ({det})."
    barata = s["accion"] == "COMPRAR"
    return (f"🥇🥈 DIVERGENCIA ORO-PLATA · {avisos.fecha_es(s['fecha'])}\n"
            f"La plata está {'barata' if barata else 'cara'} frente al oro: ratio {avisos.num(s['ratio'], 1, False)}, "
            f"a {avisos.num(s['z'], 2)}σ de su media.\n"
            f"La hipótesis de reversión pediría {'comprar plata y vender oro' if barata else 'vender plata y comprar oro'}.\n"
            + _medido())


def _episodio_abierto(s, dias=14):
    """¿Ya se avisó de esta misma divergencia hace menos de dos semanas?"""
    return any(r["accion_plata"] == s["accion"] and r["fecha"] != s["fecha"]
               and (date.fromisoformat(s["fecha"]) - date.fromisoformat(r["fecha"])).days <= dias
               for r in avisos.leer(LOG))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true", help="Publicar en el canal.")
    ap.add_argument("--siempre", action="store_true",
                    help="Publicar también los días sin señal (por defecto se calla).")
    args = ap.parse_args()
    avisos.REAL = args.telegram

    s = calcular_senal()
    print(f"Plata: {s['accion']}  z={s['z']}  ratio={s['ratio']}")
    if s["accion"] == "SIN SEÑAL":
        if args.siempre:
            avisos.publicar(mensaje(s), args.telegram)
        return
    sigue = _episodio_abierto(s)
    if registrar(s) and not sigue:
        avisos.publicar(mensaje(s), args.telegram)


if __name__ == "__main__":
    main()
