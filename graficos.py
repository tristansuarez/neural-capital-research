"""
graficos.py — Las velas y figuras que dibuja el visor de la web, en los cuatro plazos.
======================================================================================
Escribe graficos/diario.json, semanal.json, mensual.json e intradia.json. Entran las materias primas, las
mineras, los sesenta valores con los que el laboratorio mide las figuras, los treinta del S&P 500 con más
dinero negociado y los de la lista semanal. Las figuras son las de figuras.py: lo que se ve es lo que se mide.

    python graficos.py
"""
from __future__ import annotations
import datetime as dt
import json
import os

import data
import escaner
import figuras
import radar

CARPETA = "graficos"
PLAZOS = ("diario", "semanal", "mensual", "intradia")
GRUPO = {"materia": "Materias primas", "empresa": "Empresas", "minera": "Mineras de oro y plata"}


def lista():
    """[(ticker, nombre, grupo)]"""
    uni = {t: (n, c) for t, n, _s, c in radar.universo()}
    extra = []
    try:
        with open("radar.json", encoding="utf-8") as fh:
            r = json.load(fh)
        extra = r.get("grandes", []) + [x["ticker"] for x in r["items"]]
    except (OSError, ValueError, KeyError):
        pass
    quiero = set(escaner.obtener_sp500()[:60]) | set(extra)
    return [(t, n, GRUPO[c]) for t, (n, c) in uni.items() if c != "empresa" or t in quiero]


def un_plazo(valores, datos, plazo):
    """{fechas, valores}: las fechas comunes van una sola vez, y solo las lleva aparte quien tiene otras."""
    out = {}
    for t, n, g in valores:
        d = datos.get(t)
        if d is None or not len(d):
            continue
        if plazo in ("semanal", "mensual"):
            d = data.agrupa(d, {"semanal": "S", "mensual": "M"}[plazo])
        elif plazo == "diario":
            d = d.tail(2 * 250)
        if len(d) < 12:
            continue
        out[t] = {"nombre": n, "grupo": g, **figuras.para_dibujar(d, plazo)}
    fechas = [tuple(v["fechas"]) for v in out.values()]
    comunes = max(set(fechas), key=fechas.count) if fechas else ()
    for v in out.values():
        if tuple(v["fechas"]) == comunes:
            del v["fechas"]
    return {"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "fechas": comunes, "valores": out}


def main():
    valores = lista()
    tk = [v[0] for v in valores]
    desde = (dt.date.today() - dt.timedelta(days=int(15.3 * 365.25))).isoformat()
    largas = data.descargar_ohlcv(tk, desde, cotizado=True)
    horas = data.descargar_ohlcv(tk, None, cotizado=True, period="6mo", interval="1h")
    os.makedirs(CARPETA, exist_ok=True)
    for plazo in PLAZOS:
        doc = un_plazo(valores, horas if plazo == "intradia" else largas, plazo)
        n = len(doc["valores"])
        if n < 0.8 * len(tk):                     # Yahoo a medias: vale más el dibujo de ayer completo
            print(f"{plazo}: solo {n} de {len(tk)} valores; se conserva el archivo anterior")
            continue
        with open(f"{CARPETA}/{plazo}.json", "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        print(f"{plazo}: {n} valores, {sum(len(v['figuras']) for v in doc['valores'].values())} figuras, {sum(len(v['vigentes']) for v in doc['valores'].values())} niveles vigentes")


if __name__ == "__main__":
    main()
