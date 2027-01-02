#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
radar.py — Qué mirar esta semana: empresas y materias primas a las que les ha pasado algo poco normal.
======================================================================================================
No dice qué comprar: nada de lo probado en este laboratorio sabe eso. Dice dónde merece la pena
pararse a mirar. Recorre el S&P 500, las mineras de mineras_universo.txt y ocho materias primas, y
elige como mucho cinco. Si nada destaca, no hay lista ni mensaje.

CRITERIO, fijado antes de ver a quién elegía. Cada motivo suma puntos y hacen falta tres (dos en las
materias primas, que son pocas y cada una cuenta más):
  - Su mayor subida o caída semanal en al menos un año ....... 2 puntos (3 si es la mayor en tres años).
    En las empresas, además, de un 10% o más y diez puntos distinta de la bolsa (o del oro en las
    mineras: se compara con GDX). En las materias primas basta con que sea la mayor en seis meses.
  - Precio más alto o más bajo en dos años, sin haberlo estado en los seis meses anteriores ... 1 punto.
  - Cierra al otro lado de un nivel donde se había girado dos o más veces .................... 1 punto.
  - Se negocia el doble de lo habitual ....................................................... 1 punto.

Todo lo elegido se apunta en radar_log.csv con su precio, para poder decir más adelante si mirar
aquí sirvió de algo.

    python radar.py              ensayo: calcula e imprime
    python radar.py --guardar    escribe radar.json y graficos_semana.json (la web) y radar_log.csv
    python radar.py --enviar     además, lo manda al canal
"""
from __future__ import annotations
import argparse
import datetime as dt
import html
import json
import os

import numpy as np
import pandas as pd

import avisos
import figuras
from avisos import num

SEMANA, ANO = 5, 250
MAX_EMPRESAS, MAX_MATERIAS, MAX_SECTOR = 4, 2, 2
# Las materias primas se miden con el fondo que invierte en cada una. El futuro continuo de Yahoo (GC=F, NG=F…)
# salta al cambiar de contrato: en diciembre de 2026 el gas «caía» un 24% en una semana sin que nadie lo perdiera.
MATERIAS = {"GLD": "Oro", "SLV": "Plata", "PPLT": "Platino", "PALL": "Paladio", "CPER": "Cobre", "USO": "Petróleo",
            "UNG": "Gas natural", "URA": "Mineras de uranio"}
GASTAN = {"USO", "UNG"}        # pierden valor solos al renovar futuros: «el precio más bajo en años» no significa nada
MINERAS = {"NEM": "Newmont", "B": "Barrick", "AEM": "Agnico Eagle", "WPM": "Wheaton Precious Metals", "FNV": "Franco-Nevada",
           "RGLD": "Royal Gold", "KGC": "Kinross Gold", "GFI": "Gold Fields", "AU": "AngloGold Ashanti", "HMY": "Harmony Gold",
           "PAAS": "Pan American Silver", "AG": "First Majestic Silver", "HL": "Hecla Mining", "CDE": "Coeur Mining",
           "BTG": "B2Gold", "EGO": "Eldorado Gold", "IAG": "IAMGOLD", "EQX": "Equinox Gold", "SSRM": "SSR Mining",
           "OR": "OR Royalties", "DRD": "DRDGOLD"}
SECTOR = {"Information Technology": "tecnología", "Health Care": "sanidad", "Financials": "finanzas", "Industrials": "industria",
          "Consumer Discretionary": "consumo", "Consumer Staples": "consumo básico", "Communication Services": "comunicaciones",
          "Energy": "energía", "Utilities": "eléctricas y servicios", "Real Estate": "inmobiliario", "Materials": "materiales"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
LOG = "radar_log.csv"
CAB = ["fecha", "ticker", "nombre", "direccion", "precio", "referencia", "precio_referencia", "puntos", "motivos", "registrado"]


def _mes(d):
    return f"{MESES[d.month - 1]} de {d.year}"


# ------------------------------------------------------------- motivos ----
def motivos(df, ref=None, materia=False, precio=True):
    """Examina la última semana de `df` (OHLCV). Devuelve None o {puntos, dir, r, rr, frases, claves}."""
    c = df["Close"].values.astype(float)
    n = len(c)
    if n < ANO + 30:
        return None
    r5 = np.full(n, np.nan)
    r5[SEMANA:] = c[SEMANA:] / c[:-SEMANA] - 1
    r, s = float(r5[-1]), 1 if r5[-1] > 0 else -1
    rr = float(ref.reindex(df.index).ffill().pct_change(SEMANA).iloc[-1]) if ref is not None else 0.0
    exceso = r - rr
    puntos, frases, claves = 0, [], []
    # 1) tamaño: ¿cuándo fue la última semana igual de grande, sin contar esta?
    antes = np.flatnonzero(r5[:-SEMANA] * s >= abs(r))
    sesiones = n - 1 - antes[-1] if len(antes) else n
    grande = sesiones >= (ANO // 2 if materia else ANO) and (materia or (abs(r) >= 0.10 and exceso * s >= 0.10))
    que = "subida" if s > 0 else "caída"
    if grande:
        puntos += 3 if sesiones >= 3 * ANO else 2
        claves.append("semana")
        frases.append(f"su mayor {que} semanal " + (
            f"desde {_mes(df.index[antes[-1]])}" if len(antes) else f"en al menos {max(1, round((df.index[-1] - df.index[0]).days / 365))} años"))
    # 2) precio extremo en dos años, tras seis meses sin estarlo
    if precio and n > 2 * ANO:
        ext = lambda k: (c[k] * s >= (c[max(0, k - 2 * ANO):k] * s).max())
        if ext(n - 1) and not any(ext(k) for k in range(n - 1 - SEMANA - ANO // 2, n - 1 - SEMANA)):
            mas = np.flatnonzero(c[:-1] * s >= c[-1] * s)
            puntos += 1
            claves.append("precio")
            frases.append(f"el precio más {'alto' if s > 0 else 'bajo'} " + (f"desde {_mes(df.index[mas[-1]])}" if len(mas) else f"en al menos {round((df.index[-1] - df.index[0]).days / 365)} años"))
    # 3) cruza un nivel donde se había girado
    h, l = df["High"].values[-2 * ANO:], df["Low"].values[-2 * ANO:]
    k = len(h)
    rotos = [f for f in figuras._rupturas(h, l, c[-2 * ANO:]) if f["j"] >= k - SEMANA and f["tipo"] in ("ruptura_resistencia", "ruptura_soporte") and f["dir"] == s]
    if rotos:
        f = max(rotos, key=lambda f: len(f["toques"]))
        desde = df.index[-k:][f["toques"][0][0]]
        puntos += 1
        claves.append("nivel")
        frases.append(f"{'supera' if s > 0 else 'pierde'} los {num(f['y'], 2 if f['y'] < 100 else 0, False)} $, donde se había dado la vuelta "
                      f"{'dos' if len(f['toques']) == 2 else 'tres' if len(f['toques']) == 3 else len(f['toques'])} veces desde {_mes(desde)}")
    # 4) volumen
    v = df["Volume"].values.astype(float)
    hab = np.median(v[-SEMANA - 60:-SEMANA])
    veces = v[-SEMANA:].mean() / hab if hab > 0 else 0
    if veces >= 2 and not materia:
        puntos += 1
        claves.append("volumen")
        frases.append(f"se negocia {round(veces)} veces lo habitual" if veces >= 2.5 else "se negocia el doble de lo habitual")
    return {"puntos": puntos, "dir": s, "r": r, "rr": rr, "frases": frases, "claves": claves, "grande": grande}


def elegir(cand):
    """De los candidatos con puntos suficientes, los más llamativos, sin llenar la lista con un solo sector."""
    orden = lambda x: (-x["puntos"], -abs(x["r"] - x["rr"]))
    emp, mat, sect = [], [], {}
    for x in sorted((x for x in cand if x["clase"] != "materia" and x["puntos"] >= 3), key=orden):
        if len(emp) < MAX_EMPRESAS and sect.get(x["sector"], 0) < MAX_SECTOR:
            emp.append(x)
            sect[x["sector"]] = sect.get(x["sector"], 0) + 1
    mat = sorted((x for x in cand if x["clase"] == "materia" and x["puntos"] >= 2), key=orden)[:MAX_MATERIAS]
    return mat + emp


# ---------------------------------------------------------------- texto ----
def _pct(x):
    return f"{num(abs(x) * 100, 0, False)}%"


def _frase(x):
    """Dos o tres frases en castellano corriente."""
    verbo = "Sube" if x["dir"] > 0 else "Cae"
    if x["clase"] == "materia":
        uno = f"{verbo} un {_pct(x['r'])} en la semana (fondo {x['ticker']})."
    else:
        quien = "el conjunto de las mineras" if x["clase"] == "minera" else "la bolsa"
        rr = x["rr"]
        uno = f"{verbo} un {_pct(x['r'])} en la semana" + (
            f", con {quien} casi plana." if abs(rr) < 0.005 and quien == "la bolsa" else f", con {quien} casi plano." if abs(rr) < 0.005 else
            f"; {quien}, un {_pct(rr)}." if rr * x["r"] > 0 else f", mientras {quien} {'sube' if rr > 0 else 'cae'} un {_pct(rr)}.")
    por = dict(zip(x["claves"], x["frases"]))
    resto = []
    if "semana" in por:
        resto.append("Es " + por["semana"])
    if "precio" in por:
        resto.append(("y está en " if resto else "Está en ") + por["precio"])
    dos = " ".join(resto) + "." if resto else ""
    tres = " ".join(por[k][0].upper() + por[k][1:] + "." for k in ("nivel", "volumen") if k in por)
    aviso = "Una caída así de golpe puede ser una escisión o un reparto especial: compruébalo antes." if x["clase"] != "materia" and x["r"] < -0.45 else ""
    return " ".join(t for t in (uno, dos, tres, aviso) if t)


def noticias(x):
    return f"https://finance.yahoo.com/quote/{x['ticker']}/news/"


def _semana(a, b):
    return f"Del {a.day} al {b.day} de {MESES[b.month - 1]}" if a.month == b.month else f"Del {a.day} de {MESES[a.month - 1]} al {b.day} de {MESES[b.month - 1]}"


def mensaje(doc):
    a, b = (dt.date.fromisoformat(doc[k]) for k in ("desde", "hasta"))
    partes = ["<b>Qué mirar esta semana</b>\n" + _semana(a, b)]
    for x in doc["items"]:
        quien = f"<b>{html.escape(x['nombre'])}</b>" + ("" if x["clase"] == "materia" else f" ({x['ticker']}, {x['sector']})")
        partes.append(f"{quien}\n{html.escape(x['frase'])}\n<a href=\"{avisos.WEB}/resumen.html#{x['ticker']}\">Gráfico</a>  <a href=\"{noticias(x)}\">Noticias</a>")
    partes.append("Casi siempre hay una noticia detrás: búscala antes que nada. Esto dice dónde mirar, no qué comprar.")
    return "\n\n".join(partes)


# ---------------------------------------------------------------- datos ----
def universo():
    """[(ticker, nombre, sector, clase)]"""
    import escaner
    out = [(t, n, "materia prima", "materia") for t, n in MATERIAS.items()]
    with open("mineras_universo.txt", encoding="utf-8") as fh:
        mineras = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    out += [(t, MINERAS.get(t, t), "minera", "minera") for t in mineras]
    vistos = {t for t, *_ in out}
    return out + [(t, escaner.corto(n), SECTOR.get(s, "bolsa"), "empresa") for t, n, s in escaner.tabla_sp500() if t not in vistos]


def calcular(hoy=None):
    import data
    uni = universo()
    desde = ((hoy or dt.date.today()) - dt.timedelta(days=int(5.2 * 365))).isoformat()
    datos = data.descargar_ohlcv([u[0] for u in uni] + ["SPY", "GDX"], desde)
    spy, gdx = datos.pop("SPY", None), datos.pop("GDX", None)
    if spy is None or gdx is None or len(datos) < 0.8 * len(uni):
        raise SystemExit(f"Yahoo solo ha servido {len(datos)} de {len(uni)} valores: no se publica a medias.")
    sesion = spy.index[-1]
    cand, nombres = [], set()
    for t, nombre, sector, clase in uni:
        d = datos.get(t)
        if d is None or nombre in nombres or (sesion - d.index[-1]).days > 3:
            continue
        m = motivos(d, {"minera": gdx, "empresa": spy}.get(clase, spy)["Close"] if clase != "materia" else None, clase == "materia", t not in GASTAN)
        if not m or m["puntos"] < 2:
            continue
        nombres.add(nombre)
        cand.append({"ticker": t, "nombre": nombre, "sector": sector, "clase": clase, "precio": float(d["Close"].iloc[-1]), **m})
    items = elegir(cand)
    for x in items:
        d = datos[x["ticker"]].tail(ANO)
        x["frase"] = _frase(x)
        x["noticias"] = noticias(x)
        x["fechas"] = [f.strftime("%Y-%m-%d") for f in d.index]
        x["cierres"] = [round(float(v), 3) for v in d["Close"]]
        g = velas(datos[x["ticker"]].tail(2 * ANO))
        x["niveles"] = [{"nombre": v["nombre"], "nivel": v["nivel"], "toques": v["toques"]} for v in g["vigentes"]]
        for k in ("r", "rr", "precio"):
            x[k] = round(x[k], 4)
        del x["frases"]
    doc = {"generado": avisos.ahora(), "desde": spy.index[-SEMANA].strftime("%Y-%m-%d"), "hasta": sesion.strftime("%Y-%m-%d"),
           "examinados": len(datos), "items": items}
    return doc, datos, spy, gdx, uni


def velas(d):
    return figuras._exportar_ticker(*(d[k].values for k in ("Open", "High", "Low", "Close")), fechas=[f.strftime("%Y-%m-%d") for f in d.index])


def para_el_visor(uni, datos, items):
    """Un año de velas con sus niveles de lo que más se mira: materias primas, mineras, los elegidos de la semana y
    los treinta valores del S&P 500 con más dinero negociado. Las fechas comunes van una sola vez."""
    dinero = {t: float((datos[t]["Close"] * datos[t]["Volume"]).tail(60).median()) for t, _n, _s, c in uni if c == "empresa" and t in datos}
    grandes = set(sorted(dinero, key=dinero.get, reverse=True)[:30]) | {x["ticker"] for x in items}
    grupo = {"materia": "Materias primas", "minera": "Mineras de oro y plata", "empresa": "Empresas"}
    out = {t: {"nombre": n, "grupo": grupo[c], **velas(datos[t].tail(2 * ANO))} for t, n, _s, c in uni if t in datos and (c != "empresa" or t in grandes)}
    comunes = max((tuple(v["fechas"]) for v in out.values()), key=[tuple(v["fechas"]) for v in out.values()].count)
    for v in out.values():
        if tuple(v["fechas"]) == comunes:
            del v["fechas"]
    return {"fechas": comunes, "valores": out}


def seguimiento(datos, spy, gdx, sesiones=21):
    """Qué fue de lo elegido otras semanas: variación a un mes frente a su referencia."""
    out = []
    for r in avisos.leer(LOG):
        d = datos.get(r["ticker"])
        if d is None:
            continue
        ref = gdx if r["referencia"] == "GDX" else spy
        c = d["Close"][d.index >= pd.Timestamp(r["fecha"])]
        if len(c) < 2:
            continue
        fin = c.index[min(sesiones, len(c) - 1)]
        a = float(c[fin] / c.iloc[0] - 1)
        b = float(ref["Close"].asof(fin) / ref["Close"].asof(c.index[0]) - 1)
        out.append({"fecha": r["fecha"], "ticker": r["ticker"], "nombre": r["nombre"], "dir": int(r["direccion"]), "r": round(a, 4), "rr": round(b, 4),
                    "completo": len(c) > sesiones})
    return out[::-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guardar", action="store_true")
    ap.add_argument("--enviar", action="store_true")
    args = ap.parse_args()
    avisos.REAL = args.guardar or args.enviar
    enviado = ""
    if os.path.exists("radar.json"):
        with open("radar.json", encoding="utf-8") as fh:
            enviado = json.load(fh).get("enviado", "")
    doc, datos, spy, gdx, uni = calcular()
    print(f"Semana hasta {doc['hasta']}: {doc['examinados']} valores examinados, {len(doc['items'])} elegidos")
    for x in doc["items"]:
        print(f"  {x['ticker']:6s} {x['puntos']} puntos  {'+'.join(x['claves'])}")
    ya = {(r["fecha"], r["ticker"]) for r in avisos.leer(LOG)}
    avisos.anexar(LOG, CAB, [[doc["hasta"], x["ticker"], x["nombre"], x["dir"], x["precio"], "GDX" if x["clase"] == "minera" else "SPY",
                              round(float((gdx if x["clase"] == "minera" else spy)["Close"].iloc[-1]), 4), x["puntos"], "+".join(x["claves"]), avisos.ahora()]
                             for x in doc["items"] if (doc["hasta"], x["ticker"]) not in ya])
    doc["anteriores"] = [r for r in seguimiento(datos, spy, gdx) if r["fecha"] < doc["hasta"]][:40]
    if doc["items"] and enviado != doc["hasta"]:
        if args.enviar or not avisos.REAL:
            avisos.publicar(mensaje(doc), html=True)
            enviado = doc["hasta"]
    elif not doc["items"]:
        print("Nada que merezca un aviso.")
    doc["enviado"] = enviado
    if avisos.REAL:
        for ruta, que in (("radar.json", doc), ("graficos_semana.json", para_el_visor(uni, datos, doc["items"]))):
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump(que, fh, ensure_ascii=False, separators=(",", ":"), default=float)


if __name__ == "__main__":
    main()
