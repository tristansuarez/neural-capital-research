"""
koncorde_forward.py
===================
Convierte el forward-test del KONCORDE (su senales_log.csv en vivo) en un
experimento del laboratorio.

Por que forward-test y no backtest historico: backtestear el indicador sobre
los componentes ACTUALES del S&P 500 introduce sesgo de supervivencia. El
forward-test registra las senales en el momento, sin esa trampa.

Regla de cada operacion (operando el KONCORDE como dicta el indicador):
  compra a la apertura del dia siguiente a la senal de COMPRA y vende a la
  apertura siguiente a la senal de VENTA (el marron cruza su media a la baja),
  con 0,10% de comision ida y vuelta.

Como se mide: en TIEMPO DE CALENDARIO. Cada dia se reparte el dinero por igual
entre las posiciones abiertas y se compara con el S&P 500 en los mismos tramos.
Asi, treinta compras hechas el mismo dia son una sola apuesta diaria, no treinta
observaciones, y el bootstrap de bloque trabaja sobre dias.

RECUPERACION DE ENERO DE 2027. Entre el 29 de junio de 2026 y enero de 2027 un fallo
del flujo de publicacion impidio guardar senales_log.csv, y esta pagina mostraba cero
senales. Se ha reconstruido con los mensajes que el bot publico en el canal, que
llevan fecha y hora de Telegram (columna `origen`). No falta ni sobra ninguna.
"""

from __future__ import annotations
import csv
import os
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import estadistica as es

COSTE = 0.10         # % comision ida y vuelta
LOG_CSV = "senales_log.csv"
MIN_SESIONES = 60    # antes de esto no se calcula significacion
MAX_OPS_WEB = 80     # la tabla de la web; el registro completo esta en el CSV


def leer_senales(csv_path=LOG_CSV):
    """Señales de compra registradas, sin repetir (ticker, sesión)."""
    if not os.path.exists(csv_path):
        return []
    out, vistas = [], set()
    with open(csv_path, encoding="utf-8") as fh:
        for f in csv.DictReader(fh):
            clave = (f.get("ticker"), f.get("fecha"))
            if not all(clave) or clave in vistas:
                continue
            vistas.add(clave)
            try:
                precio = float(f.get("precio") or 0) or None
            except ValueError:
                precio = None
            out.append({"ticker": clave[0], "fecha": clave[1], "precio": precio, "origen": f.get("origen") or ""})
    return out


def primera_venta(k, desde_pos):
    """Posición de la primera vela posterior a `desde_pos` en que el marrón cruza su media a la baja."""
    m, med = k["marron"].values, k["media"].values
    for t in range(desde_pos + 1, len(k)):
        if np.isfinite([m[t], med[t], m[t - 1], med[t - 1]]).all() and m[t] < med[t] and m[t - 1] >= med[t - 1]:
            return t
    return None


def operar(senales, datos, indice):
    """Simula cada señal. Devuelve (operaciones, {día: [(retorno, retorno del índice), ...]})."""
    import escaner as esc
    kon, diario, ops = {}, {}, []
    io, ic = indice["Open"], indice["Close"]
    for s in senales:
        tk = s["ticker"]
        op = {**s, "estado": "sin precio", "salida": None, "fecha_salida": None, "retorno": None}
        ops.append(op)
        if tk not in datos:
            continue
        # cada señal se cierra con la misma fórmula que la abrió
        formula = esc.koncorde if s.get("origen") == esc.ORIGINAL else esc.koncorde_propio
        if (tk, formula) not in kon:
            d = datos[tk]
            kon[tk, formula] = formula(d[d.index.isin(indice.index)])
        k = kon[tk, formula]
        i = k.index.searchsorted(pd.Timestamp(s["fecha"]) + timedelta(days=1))
        if i >= len(k):
            op["estado"] = "compra a la próxima apertura"
            continue
        v = primera_venta(k, i)
        fin = v + 1 if v is not None and v + 1 < len(k) else None
        o, c, f = k["Open"].values, k["Close"].values, k.index
        ult = fin if fin is not None else len(k) - 1
        for t in range(i, ult + 1):
            if fin is not None and t == fin:
                r, b = o[t] / c[t - 1] - 1, io[f[t]] / ic[f[t - 1]] - 1
            elif t == i:
                r, b = c[t] / o[t] - 1, ic[f[t]] / io[f[t]] - 1
            else:
                r, b = c[t] / c[t - 1] - 1, ic[f[t]] / ic[f[t - 1]] - 1
            r -= (COSTE / 200.0) * ((t == i) + (fin is not None and t == fin))
            diario.setdefault(f[t], []).append((float(r), float(b)))
        pe, ps = float(o[i]), float(o[fin]) if fin is not None else float(c[-1])
        ret = (ps / pe - 1) * 100 - COSTE
        ref = (float(io[f[fin]]) if fin is not None else float(ic[f[-1]])) / float(io[f[i]]) * 100 - 100
        if v is not None:
            op.update({"fecha_venta": f[v].strftime("%Y-%m-%d"), "precio_venta": float(c[v])})
        op.update({"estado": "cerrada" if fin is not None else "abierta", "retorno": round(ret, 2),
                   "indice": round(ref, 2), "sesiones": int(ult - i)})
        if fin is not None:
            op.update({"salida": round(ps, 2), "fecha_salida": f[fin].strftime("%Y-%m-%d")})
    return ops, diario


def _sinteticas(seed=3):
    """Señales al azar sobre precios inventados, para probar el motor sin red."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=datetime.now(), periods=560)
    def serie():
        c = 100 * np.exp(np.cumsum(rng.normal(3e-4, 0.015, len(idx))))
        o = c * (1 + rng.normal(0, 0.004, len(idx)))
        return pd.DataFrame({"Open": o, "High": np.maximum(o, c) * 1.006, "Low": np.minimum(o, c) * 0.994,
                             "Close": c, "Volume": rng.integers(1e6, 9e6, len(idx)).astype(float)}, idx)
    datos = {f"SYN{i}": serie() for i in range(20)}
    sen = [{"ticker": f"SYN{rng.integers(0, 20)}", "fecha": idx[int(p)].strftime("%Y-%m-%d"), "precio": 100.0}
           for p in sorted(rng.integers(420, 555, 80))]
    return sen, datos, serie()


def _op_cols_koncorde():
    return [{"k": "fecha", "t": "Señal"}, {"k": "ticker", "t": "Valor"},
            {"k": "precio", "t": "Cierre señal"}, {"k": "estado", "t": "Estado"},
            {"k": "fecha_salida", "t": "Salida"},
            {"k": "retorno", "t": "Retorno", "sufijo": "%"},
            {"k": "indice", "t": "S&P 500", "sufijo": "%"}]


def operaciones_plata(csv_path="senal_plata_log.csv"):
    """Lee el log de la señal de plata (par oro-plata en vivo). Vacío si aún no ha disparado."""
    cols = [{"k": "fecha", "t": "Fecha"}, {"k": "z", "t": "z (σ)"},
            {"k": "accion_plata", "t": "Plata"}, {"k": "accion_oro", "t": "Oro"},
            {"k": "ratio_oro_plata", "t": "Ratio O/P"}]
    if not os.path.exists(csv_path):
        return [], cols
    ops = []
    with open(csv_path, encoding="utf-8") as fh:
        for f in csv.DictReader(fh):
            acc_p = (f.get("accion_plata") or "").upper()
            acc_o = "VENDER" if "COMPRAR" in acc_p else ("COMPRAR" if "VENDER" in acc_p else "—")
            ops.append({"fecha": f.get("fecha"), "z": f.get("z"),
                        "accion_plata": acc_p or "—", "accion_oro": acc_o,
                        "ratio_oro_plata": f.get("ratio_oro_plata")})
    ops.sort(key=lambda o: o.get("fecha") or "", reverse=True)
    return ops, cols


def evaluar_koncorde(csv_path=LOG_CSV, sintetico=False):
    base = {
        "id": "koncorde", "etiqueta": "KONCORDE (S&P 500)",
        "tipo": "Análisis técnico · forward-test en vivo",
        "modelo": "koncorde_v3",
        "descripcion": ("Señal KONCORDE (Blai5, con el régimen de Fosback) medida en "
                        "vivo, sin sesgo de supervivencia."),
    }
    if sintetico:
        senales, datos, indice = _sinteticas()
    else:
        import data
        senales = leer_senales(csv_path)
        if not senales:
            return base | {"sin_datos": True, "sin_datos_txt": "Todavía no hay señales registradas."}
        # margen hacia atrás para "calentar" el indicador (ventanas de hasta 90 sesiones)
        desde = (datetime.strptime(min(s["fecha"] for s in senales), "%Y-%m-%d") - timedelta(days=420)).strftime("%Y-%m-%d")
        datos = data.descargar_ohlcv([s["ticker"] for s in senales] + ["SPY"], desde)
        indice = datos.pop("SPY", None)
        if indice is None:
            return base | {"sin_datos": True, "sin_datos_txt": "Yahoo no ha servido el índice en esta ejecución."}
    ops, diario = operar(senales, datos, indice)
    import escaner as esc
    nuevas = [s for s in senales if s.get("origen") == esc.ORIGINAL]
    viejas = [s for s in senales if s.get("origen") != esc.ORIGINAL]
    formula = ""
    if viejas and not sintetico:
        # se mide la fórmula original cuando tenga muestra; hasta entonces, la variante que se registró en 2026
        op_n, di_n = operar(nuevas, datos, indice)
        if len(di_n) >= MIN_SESIONES:
            ops, diario = op_n, di_n
            formula = "Estas cifras son de la fórmula original de Blai5, registrada desde enero de 2027. "
        else:
            ops, diario = operar(viejas, datos, indice)
            formula = (f"<b>No es el KONCORDE original.</b> Hasta diciembre de 2026 se registró por error una variante con otros "
                       f"pesos y medias. Desde enero de 2027 se registra la fórmula de Blai5 ({len(nuevas)} señales hasta hoy), que se "
                       f"publicará aquí cuando cumpla {MIN_SESIONES} sesiones. ")
    ops.sort(key=lambda o: o["fecha"], reverse=True)
    estados = {e: [o for o in ops if o["estado"] == e] for e in {o["estado"] for o in ops}}
    cerradas, abiertas = estados.get("cerrada", []), estados.get("abierta", [])
    sin_precio = sorted({o["ticker"] for o in estados.get("sin precio", [])})
    comun = {"operaciones": ops[:MAX_OPS_WEB], "op_cols": _op_cols_koncorde(),
             "operaciones_total": len(ops)}
    if len(diario) < 5:
        return base | comun | {"sin_datos": True,
                               "sin_datos_txt": f"{len(ops)} señales registradas; aún no hay sesiones que medir."}

    dias = sorted(diario)
    # media por día de las posiciones abiertas; un día sin posiciones no suma ni resta
    r = pd.Series([np.mean([x[0] for x in diario[d]]) for d in dias], dias)
    b = pd.Series([np.mean([x[1] for x in diario[d]]) for d in dias], dias)
    ce, cb = (1 + r).cumprod(), (1 + b).cumprod()
    sig = es.boot_media((r - b) * 100 * 21, bloque=10, minimo=MIN_SESIONES)
    dif = float(ce.iloc[-1] / cb.iloc[-1] - 1) * 100
    ganan = np.mean([o["retorno"] > o["indice"] for o in cerradas]) * 100 if cerradas else 0.0
    exc = [o["retorno"] - o["indice"] for o in cerradas]
    abierto = [len(diario[d]) for d in dias]

    def pct(x):
        return f"{x:+.2f}%"
    return base | comun | {
        "headline": {"valor": round(dif, 2), "sufijo": "%", "decimales": 2,
                     "etiqueta": "Cartera de señales frente al S&P 500, acumulado desde el inicio"},
        "significancia": ({"p_valor": sig["p"], "ic90": sig["ic"], "etiqueta": "ventaja media, en % al mes"} if sig else
                          {"p_valor": None, "ic90": None, "pendiente": True,
                           "etiqueta": f"{len(dias)} de las {MIN_SESIONES} sesiones mínimas para medir la significación"}),
        "cards": [
            {"k": "Señales registradas", "v": str(len(ops)), "tono": ""},
            {"k": "Operaciones cerradas", "v": str(len(cerradas)), "tono": ""},
            {"k": "Abiertas ahora", "v": str(len(abiertas)), "tono": ""},
            {"k": "Cerradas que baten al índice", "v": f"{ganan:.0f}%", "tono": ""},
            {"k": "Ventaja media por operación cerrada", "v": pct(float(np.mean(exc))) if exc else "—",
             "tono": ("pos" if np.mean(exc) >= 0 else "neg") if exc else ""},
            {"k": "Posiciones abiertas a la vez (media)", "v": f"{np.mean(abierto):.0f}", "tono": ""},
        ],
        "diagnostico": {},
        "curvas": [
            {"nombre": "Cartera KONCORDE", "color": "#5fb7c4", "datos": _puntos(ce)},
            {"nombre": "S&P 500 en los mismos tramos", "color": "#8b95a1", "datos": _puntos(cb)}],
        "curva_base": 1.0, "curva_unidad": "×",
        "curva_titulo": "Un dólar repartido entre las señales abiertas",
        "curva_sub": ("Cada día el dinero se reparte por igual entre todas las posiciones abiertas y se compara con "
                      "el S&P 500 en los mismos tramos, con dividendos."),
        "nota": (formula + "Compra a la apertura siguiente a la señal y venta a la apertura siguiente a que el marrón cruce su "
                 f"media a la baja; comisión de {COSTE:.2f}% por operación completa. <b>Recuperación de enero de 2027:</b> "
                 "un fallo de publicación impidió guardar el registro durante seis meses y esta página mostraba cero "
                 "señales; se ha reconstruido con los mensajes fechados del canal de Telegram. "
                 + (f"Sin precio en Yahoo: {', '.join(sin_precio[:12])}{' y otros' if len(sin_precio) > 12 else ''}. " if sin_precio else "")
                 + "No es recomendación de inversión."),
        "resumen_vivo": {"texto": f"{dif:+.2f}% frente al S&P 500 en {len(ops)} señales", "difs": {"koncorde": round(dif, 2)},
                         "sesiones": len(dias), "p": sig["p"] if sig else None, "operaciones": len(ops)},
    }


def _puntos(s):
    return [{"fecha": d.strftime("%Y-%m-%d"), "valor": round(float(v), 4)} for d, v in s.items()]
