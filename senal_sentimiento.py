#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
senal_sentimiento.py — Aviso de sentimiento extremo del mercado (VIX contrario).
================================================================================
Comprueba si el VIX cerró la última sesión en un extremo (decil alto = miedo, decil bajo =
euforia) respecto a sus últimos ~2 años. Apunta todas las sesiones extremas, pero avisa
solo al EMPEZAR un episodio: repetir el mismo estado cada día no es información nueva.
Informativo, NO señal.
"""
from __future__ import annotations
import argparse
import datetime as dt

import avisos
import sentimiento

LOG = "sentimiento_log.csv"
DIAS_EPISODIO = 14      # ~10 sesiones, la misma separación entre eventos que usa el estudio


def _medido(senal):
    f = next((f for f in avisos.experimento("sentimiento_vix").get("figuras", []) if f["tipo"] == senal), None)
    p = next((p for p in (f or {}).get("puntos", []) if p["etiqueta"] == "1 mes"), None)
    if not p:
        return "Veredicto histórico no disponible hoy."
    que = "el rebote esperado" if senal == "miedo" else "la corrección esperada"
    if p.get("sig_fdr"):
        return f"En nuestro histórico, {que} a un mes {'se cumplió' if p['valor'] > 0 else 'NO se cumplió: pasó lo contrario'}."
    return f"En nuestro histórico, {que} a un mes no se distingue del azar ({avisos.num(p['valor'])}% sobre la media)."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--telegram", action="store_true")
    args = ap.parse_args()
    avisos.REAL = args.telegram

    est = sentimiento.estado_actual()
    if est is None:
        raise SystemExit("Sin datos de VIX.")
    print("Estado:", est)
    log = avisos.leer(LOG)
    if est["senal"] is None or any(r["fecha"] == est["fecha"] for r in log):
        return
    desde = (dt.date.fromisoformat(est["fecha"]) - dt.timedelta(days=DIAS_EPISODIO)).isoformat()
    sigue = any(r["senal"] == est["senal"] and r["fecha"] >= desde for r in log)
    avisos.anexar(LOG, ["fecha", "senal", "vix", "percentil", "registrado"],
                  [[est["fecha"], est["senal"], est["vix"], est["percentil"], avisos.ahora()]])
    if sigue:
        print("El episodio ya estaba avisado.")
        return
    avisos.publicar("\n".join([
        f"{'😱 MIEDO' if est['senal'] == 'miedo' else '🤑 EUFORIA'} EN EL MERCADO · sesión del {avisos.fecha_es(est['fecha'])}",
        f"El VIX cerró en {avisos.num(est['vix'], 1, False)}, más {'alto' if est['senal'] == 'miedo' else 'bajo'} que "
        f"el {est['percentil'] if est['senal'] == 'miedo' else 100 - est['percentil']}% de los últimos dos años.",
        "La opinión contraria esperaría " + ("un rebote." if est["senal"] == "miedo" else "una corrección."),
        _medido(est["senal"])]), args.telegram)


if __name__ == "__main__":
    main()
