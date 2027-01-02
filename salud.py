"""
salud.py — ¿Está todo donde debe? Pone la ejecución en rojo (y GitHub manda un correo) si no.
============================================================================================
Nació de un fallo real: durante seis meses el registro de KONCORDE no se guardó y todas las
ejecuciones salían en verde.

    python salud.py            comprueba resultados.json y los registros en vivo
"""
from __future__ import annotations
import csv
import datetime as dt
import json
import os
import sys

LOGS = {                     # registro -> columnas mínimas
    "senales_log.csv": {"ticker", "fecha", "precio", "registrado"},
    "forward_carteras.csv": {"mes", "estrategia", "posicion", "exposicion", "registrado"},
    "forward_mineras.csv": {"mes", "ticker", "precio", "registrado"},
}


def revisar(hoy=None):
    hoy = hoy or dt.datetime.now(dt.timezone.utc).date()
    fallos = []
    try:
        with open("resultados.json", encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception as e:
        return [f"resultados.json no se puede leer: {e}"]
    s = doc.get("salud", {})
    fallos += [f"falta el experimento {i}" for i in s.get("faltan", [])]
    fallos += [f"error en {e}" for e in s.get("errores", [])]
    gen = dt.datetime.strptime(doc["generado"][:10], "%Y-%m-%d").date()
    if (hoy - gen).days > 5:
        fallos.append(f"los resultados son del {gen}: el laboratorio lleva días sin publicar")
    try:
        with open("radar.json", encoding="utf-8") as fh:
            radar = dt.date.fromisoformat(json.load(fh)["hasta"])
        if (hoy - radar).days > 12:
            fallos.append(f"la lista de la semana es del {radar}: el flujo «Movimientos de la semana» no está publicando")
    except Exception as e:
        fallos.append(f"radar.json no se puede leer: {e}")
    for plazo in ("diario", "semanal", "mensual", "intradia"):
        try:
            with open(f"graficos/{plazo}.json", encoding="utf-8") as fh:
                g = json.load(fh)
            dia = dt.datetime.strptime(g["generado"][:10], "%Y-%m-%d").date()
            if (hoy - dia).days > 5 or len(g["valores"]) < 50:
                fallos.append(f"los gráficos ({plazo}) son del {dia} y traen {len(g['valores'])} valores")
        except Exception as e:
            fallos.append(f"graficos/{plazo}.json no se puede leer: {e}")
    for ruta, cols in LOGS.items():
        if not os.path.exists(ruta):
            fallos.append(f"no existe {ruta}")
            continue
        with open(ruta, encoding="utf-8") as fh:
            filas = list(csv.DictReader(fh))
        if not filas or not cols <= set(filas[0]):
            fallos.append(f"{ruta} está vacío o le faltan columnas")
        elif ruta.startswith("forward_") and hoy.day > 6 and max(r["mes"] for r in filas) < hoy.strftime("%Y-%m"):
            fallos.append(f"{ruta} no tiene el registro de {hoy:%Y-%m}")
    return fallos


if __name__ == "__main__":
    f = revisar()
    print("\n".join("✗ " + x for x in f) if f else "Todo en orden.")
    sys.exit(1 if f else 0)
