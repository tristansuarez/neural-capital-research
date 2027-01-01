"""
forward_mineras.py — Forward-test EN VIVO de la selección de mineras.
=====================================================================
La parte del método que NO se puede backtestear (selección por salud financiera
con fundamentales actuales) se juzga aquí de la única forma limpia posible:
hacia adelante. Cada mes, el filtro se aplica con los datos de HOY, las
elegidas se escriben en forward_mineras.csv ANTES de conocer el resultado, y el
benchmark es el sector (GDX), no el efectivo: si la selección no bate al ETF que
no selecciona nada, el mérito era del oro.

FILTRO DE SANIDAD, PRE-REGISTRADO (no se retoca según lo que salga):
  - SENIOR (EBITDA > 0): deuda neta / EBITDA < 2  Y  flujo de caja libre > 0.
  - JUNIOR (EBITDA <= 0 o ausente): caja neta positiva (más caja que deuda) —
    quien quema caja sin colchón acaba diluyendo al accionista.
  - Baratura SOLO entre las aprobadas: seniors por EV/EBITDA ascendente,
    juniors por precio/valor contable ascendente.
  - Un dato ausente se etiqueta "sin dato", nunca como un hecho negativo. Un
    EV/EBITDA < 0,5 se considera dato roto y va al final de la cola.
  - Cartera ficticia del mes: hasta 5 seniors + hasta 3 juniors, equiponderadas.

CORRECCIONES DE ENERO DE 2027
  Datos (afectan a la selección desde febrero de 2027; el filtro es el mismo):
  - HMY y DRD publican sus cuentas en RANDS y Yahoo las mezcla con una
    capitalización en dólares. Su EV/EBITDA salía 0,2-0,5 cuando es de 3 a 5. En
    agosto lo atribuimos a su caja neta, que era falso, y la regla del dato roto dejó
    fuera a HMY desde septiembre, cuando por sus cuentas habría seguido dentro. Ahora
    todo se convierte a dólares.
  - Si el EV de Yahoo se aparta más de un 35% de capitalización + deuda - caja (le pasa
    a GFI), se usa este último.
  - Sin datos de al menos el 70% del universo no se registra el mes: se reintenta en la
    siguiente ejecución. Un mes elegido entre cuatro mineras no mediría el método.
  Valoración (registro.py): antes solo contaban las elegidas que repetían al mes siguiente.
  Lo ya registrado NO se retoca.

Operaciones ficticias. NO es asesoramiento.
"""
from __future__ import annotations
import csv
import datetime as dt
import os

import numpy as np
import pandas as pd

import estadistica as es
import registro as rg

LOG = "forward_mineras.csv"
UNIVERSO_TXT = "mineras_universo.txt"
MAX_SENIOR, MAX_JUNIOR = 5, 3
BENCH = ["GDX", "GDXJ"]
COBERTURA_MINIMA = 0.70
COSTE = 0.10              # % por cada 100% de cartera rotado: son valores menos líquidos que un ETF


def _universo():
    if not os.path.exists(UNIVERSO_TXT):
        return []
    with open(UNIVERSO_TXT, encoding="utf-8") as fh:
        return [ln.strip().upper() for ln in fh
                if ln.strip() and not ln.strip().startswith("#")]


_FX: dict[str, float | None] = {"USD": 1.0}


def _cambio(divisa):
    """Dólares por unidad de `divisa`, o None si no se puede saber."""
    if divisa not in _FX:
        import yfinance as yf
        _FX[divisa] = None
        try:
            s = yf.download(f"{divisa}USD=X", period="5d", auto_adjust=True, progress=False)["Close"]
            s = s.squeeze(axis=1).dropna() if isinstance(s, pd.DataFrame) else s.dropna()
            v = float(s.iloc[-1])
            _FX[divisa] = v if np.isfinite(v) and v > 0 else None
        except Exception:
            pass
    return _FX[divisa]


def normaliza(info, cambio=_cambio):
    """Cuentas de Yahoo llevadas a dólares. None si falta el precio o el tipo de cambio."""
    precio = info.get("regularMarketPrice") or info.get("currentPrice")
    fx = cambio(info.get("financialCurrency") or "USD")
    if not precio or not fx:
        return None

    def usd(k):
        return float(info[k]) * fx if info.get(k) is not None else None
    deuda, caja = usd("totalDebt") or 0.0, usd("totalCash") or 0.0
    acciones = info.get("sharesOutstanding")
    cap = info.get("marketCap") or (float(precio) * acciones if acciones else None)
    propio = float(cap) + deuda - caja if cap else None
    ev = float(info["enterpriseValue"]) if info.get("enterpriseValue") else None
    calculado = fx != 1.0 or ev is None or (propio and abs(ev / propio - 1.0) > 0.35)
    if calculado and propio is not None:
        ev = propio
    return {"precio": round(float(precio), 2), "deuda": deuda, "caja": caja,
            "ebitda": usd("ebitda"), "fcf": usd("freeCashflow"), "ev": ev,
            "pb": round(float(info["priceToBook"]) / fx, 2) if info.get("priceToBook") else None,
            "acciones": int(acciones) if acciones else None}


def _fundamentales(sintetico=False):
    """{ticker: métricas en dólares}, precios de los ETF y tickers sin datos."""
    if sintetico:
        rng = np.random.default_rng(29)
        out = {}
        for i, tk in enumerate(["SEN1", "SEN2", "SEN3", "JUN1", "JUN2", "MAL1"]):
            out[tk] = {"precio": round(float(rng.uniform(5, 60)), 2),
                       "deuda": float(rng.uniform(0, 1e9)), "caja": float(rng.uniform(0, 1.5e9)),
                       "ebitda": float(rng.uniform(2e8, 2e9)) if i < 3 else float(rng.uniform(-5e7, 0)),
                       "fcf": float(rng.uniform(-1e8, 5e8)), "ev": float(rng.uniform(1e9, 2e10)),
                       "pb": round(float(rng.uniform(0.5, 6.0)), 2), "acciones": int(rng.uniform(1e8, 1e9))}
        return out, {b: 50.0 for b in BENCH}, []
    import yfinance as yf
    out, errores = {}, []
    for tk in _universo():
        try:
            d = normaliza(yf.Ticker(tk).info)
        except Exception:
            d = None
        if d:
            out[tk] = d
        else:
            errores.append(tk)
    bench = {}
    for b in BENCH:
        try:
            s = yf.download(b, period="5d", auto_adjust=True, progress=False)["Close"].dropna()
            bench[b] = round(float(s.iloc[-1].squeeze()), 2)
        except Exception:
            continue
    return out, bench, errores


def _filtrar(datos):
    """Aplica el filtro pre-registrado. Devuelve (seniors, juniors, rechazadas), ordenadas."""
    seniors, juniors, rech = [], [], []
    for tk, d in datos.items():
        neta = d["deuda"] - d["caja"]
        if d["ebitda"] is not None and d["ebitda"] > 0:
            apal = neta / d["ebitda"]
            if apal < 2.0 and d["fcf"] is not None and d["fcf"] > 0:
                ev_eb = (d["ev"] / d["ebitda"]) if d["ev"] else None
                valido = ev_eb is not None and np.isfinite(ev_eb) and ev_eb >= 0.5
                met = f"EV/EBITDA {ev_eb:.1f}" if ev_eb is not None and np.isfinite(ev_eb) else "EV/EBITDA n/d"
                if not valido:
                    met += " · dato dudoso (EV improbable): relegada al final de la cola"
                seniors.append((ev_eb if valido else np.inf, tk, d, met))
            else:
                partes = []
                if apal >= 2.0:
                    partes.append(f"deuda neta/EBITDA {apal:.1f} ≥ 2")
                if d["fcf"] is None:
                    partes.append("FCF sin dato: no verificable")
                elif d["fcf"] <= 0:
                    partes.append("FCF negativo")
                rech.append((tk, "senior", " · ".join(partes)))
        elif neta < 0:
            juniors.append((d["pb"] if d["pb"] is not None else np.inf, tk, d,
                            f"caja neta {abs(neta) / 1e6:.0f} M$" + (f" · P/B {d['pb']}" if d["pb"] else "")))
        else:
            rech.append((tk, "junior", f"deuda neta {neta / 1e6:.0f} M$ (quema sin colchón)"))
    seniors.sort(key=lambda x: x[0])
    juniors.sort(key=lambda x: x[0])
    for x in seniors[MAX_SENIOR:]:
        rech.append((x[1], "senior", f"aprobada, pero hay cinco más baratas ({x[3]})"))
    for x in juniors[MAX_JUNIOR:]:
        rech.append((x[1], "junior", f"aprobada, pero hay tres más baratas ({x[3]})"))
    return seniors[:MAX_SENIOR], juniors[:MAX_JUNIOR], rech


def leer():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _registrar(hoy, seniors, juniors, bench):
    mes = hoy.strftime("%Y-%m")
    if mes in {r["mes"] for r in leer()}:
        return 0
    nuevo = not os.path.exists(LOG)
    ts = dt.datetime.now(dt.timezone.utc).isoformat()
    with open(LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(["mes", "fecha", "ticker", "tipo", "precio", "acciones",
                        "metrica_orden", "precio_gdx", "precio_gdxj", "notas", "registrado"])
        for _o, tk, d, met in seniors + juniors:
            w.writerow([mes, hoy.strftime("%Y-%m-%d"), tk, "senior" if (d["ebitda"] or 0) > 0 else "junior",
                        d["precio"], d["acciones"] or "", met, bench.get("GDX", ""),
                        bench.get("GDXJ", ""), "", ts])
    return len(seniors) + len(juniors)


def resultado(filas, sintetico=False):
    """Curvas diarias de la selección y de los ETF, entradas de cada mes y huecos."""
    por_mes = {}
    for r in filas:
        por_mes.setdefault(r["mes"], []).append(r)
    if not por_mes:
        return None
    primera = min(r["registrado"] for r in filas)
    px = rg.precios([r["ticker"] for r in filas] + BENCH, primera[:10], sintetico)
    if "GDX" not in px:
        return None
    px = px[px["GDX"].notna()]                    # calendario de la bolsa, no el de otros mercados
    tramos = []
    for m in sorted(por_mes):
        rs = por_mes[m]
        d = rg.sesion_entrada(rs[0]["registrado"], px.index)
        if d is not None and not (tramos and d <= tramos[-1][0]):
            tramos.append((d, {r["ticker"]: 1.0 / len(rs) for r in rs}))
    if not tramos or tramos[0][0] >= px.index[-1]:
        return None
    rf = es.rf_diario(px.index, sintetico)
    sel, huecos = rg.valorar(tramos, px, rf, COSTE)
    etf = {b: rg.valorar([(tramos[0][0], {b: 1.0})], px, rf, 0.0)[0] for b in BENCH if b in px}
    return {"sel": sel, "etf": etf, "entradas": [d for d, _ in tramos], "huecos": huecos,
            "px": px, "tramos": tramos,
            "entra": {m: rg.sesion_entrada(por_mes[m][0]["registrado"], px.index) for m in por_mes}}


def evaluar_forward(sintetico=False):
    datos, bench, errores = _fundamentales(sintetico)
    total = 6 if sintetico else len(_universo())
    hoy = dt.date.today()
    mes = hoy.strftime("%Y-%m")
    cobertura = len(datos) / max(1, total)
    completo = cobertura >= COBERTURA_MINIMA and "GDX" in bench
    seniors, juniors, rech = _filtrar(datos)
    if completo and not sintetico:
        _registrar(hoy, seniors, juniors, bench)
    filas = leer()
    if not filas:
        return None
    res = resultado(filas, sintetico)
    ultimo = max(r["mes"] for r in filas)
    actuales = [r for r in filas if r["mes"] == ultimo]
    primeras = {}
    for r in filas:
        if r["acciones"]:
            primeras.setdefault(r["ticker"], (float(r["acciones"]), r["mes"]))

    def dilucion(r):
        a0, m0 = primeras.get(r["ticker"], (None, None))
        if not r["acciones"] or m0 == r["mes"]:
            return "—"
        return f"{(float(r['acciones']) / a0 - 1) * 100:+.1f}% desde {m0}"

    def desde_entrada(tk):
        if not res or tk not in res["px"]:
            return "—"
        d, s = res["entra"][ultimo], res["px"][tk].ffill()
        if d is None or d >= s.index[-1]:
            return "entra al próximo cierre"
        v = (s.iloc[-1] / s[d] - 1) * 100
        return f"<span class='{'pos' if v >= 0 else 'neg'}'>{v:+.1f}%</span>"

    filas_sel = "".join(
        f"<tr><td><b>{r['ticker']}</b></td><td>{r['tipo']}</td><td class='mono'>{r['precio']} $</td>"
        f"<td class='est-obs'>{r['metrica_orden']}</td><td>{desde_entrada(r['ticker'])}</td>"
        f"<td class='est-obs'>{dilucion(r)}</td></tr>" for r in actuales)
    filas_rech = "".join(f"<tr><td>{tk}</td><td>{tipo}</td><td class='est-obs'>{motivo}</td></tr>"
                         for tk, tipo, motivo in sorted(rech))
    avisos = ""
    if errores:
        avisos += ("<br><b>Sin datos en esta ejecución:</b> " + ", ".join(errores) + ".")
    if not completo:
        avisos += (f"<br><b>Cobertura insuficiente</b> ({cobertura * 100:.0f}% del universo): no se registra "
                   "nada nuevo hasta que Yahoo responda bien.")

    exp = {
        "id": "forward_mineras",
        "etiqueta": "Forward-test de selección de mineras (en vivo)",
        "modelo": "forward",
        "intro": (f"<b>Selección registrada para {ultimo}.</b> Filtro fijado de antemano: las grandes, con deuda "
                  "neta inferior a dos veces el EBITDA y flujo de caja libre positivo; las pequeñas, con más caja "
                  "que deuda. Entre las que aprueban, las más baratas. El rival es GDX, el ETF que compra todo el "
                  "sector sin elegir."
                  "<div class='ops-scroll' style='margin-top:12px'><table class='ops'><thead><tr>"
                  "<th>Elegida</th><th>Tipo</th><th>Precio al registrar</th><th>Orden</th><th>Desde la entrada</th>"
                  f"<th>Acciones emitidas</th></tr></thead><tbody>{filas_sel}</tbody></table></div>"),
        "nota": (avisos
                 + "<br><b>Cómo se valora.</b> Cada selección se compra al cierre de la primera sesión posterior al "
                 "registro y se mantiene hasta la siguiente, con dividendos y un coste de 0,10% por cada 100% "
                 "rotado. <b>Corrección de enero de 2027:</b> antes solo contaban las mineras que repetían dos "
                 "meses seguidos, así que HMY, EQX y B desaparecían de la cuenta el mes de su salida. Además, HMY y DRD "
                 "publican en rands y Yahoo lo mezclaba con dólares: HMY (y seguramente DRD) quedó fuera desde "
                 "septiembre por un dato mal leído. Lo registrado no se retoca; la lectura correcta se aplica desde febrero de 2027. "
                 "El registro completo está en <code>forward_mineras.csv</code>. Operaciones ficticias. No es "
                 "recomendación de inversión."
                 + (("<br><br><b>Descartadas hoy y por qué</b><div class='ops-scroll'><table class='ops'><thead><tr>"
                     f"<th>Minera</th><th>Tipo</th><th>Motivo</th></tr></thead><tbody>{filas_rech}</tbody></table></div>")
                    if filas_rech else "")),
    }
    if not res:
        return exp | {"tipo": "registro mensual · operaciones ficticias", "sin_datos": True,
                      "sin_datos_txt": "Todavía no hay precios posteriores al primer registro."}

    sel, gdx, ent = res["sel"], res["etf"]["GDX"], res["entradas"]
    a, b = (sel.iloc[-1] - 1) * 100, (gdx.iloc[-1] - 1) * 100
    ts, tb = rg.por_tramos(sel, ent), rg.por_tramos(gdx, ent)
    filas_mes = "".join(
        f"<tr><td>{x[0]:%d/%m/%y} a {x[1]:%d/%m/%y}</td>"
        f"<td class='est-obs'>{', '.join(t[1])}</td><td class='{'pos' if x[2] >= 0 else 'neg'}'>{x[2]:+.1f}%</td>"
        f"<td class='est-obs'>{y[2]:+.1f}%</td><td class='{'pos' if x[2] > y[2] else 'neg'}'>{x[2] - y[2]:+.1f}</td></tr>"
        for x, y, t in zip(ts, tb, res["tramos"]))
    if res["huecos"]:
        exp["nota"] = ("<br><b>Huecos:</b> " + ", ".join(f"{t} ({d:%d/%m/%Y})" for d, t in res["huecos"])
                       + " no tenía precio al entrar; su peso se repartió entre las demás." + exp["nota"])
    return exp | {
        "tipo": (f"{len(actuales)} elegidas de {len(datos)} analizadas · {len(ent)} meses desde "
                 f"{sel.index[0]:%d/%m/%Y} · operaciones ficticias"),
        "headline": {"valor": round(float(a - b), 2), "sufijo": " pts", "decimales": 2,
                     "etiqueta": "Selección frente a GDX, acumulado desde el inicio"},
        "significancia": rg.significancia([x[2] - y[2] for x, y in zip(ts, tb)], "GDX"),
        "cards": [
            {"k": "Selección, acumulado", "v": f"{a:+.1f}%", "tono": "pos" if a >= 0 else "neg"},
            {"k": "GDX, acumulado", "v": f"{b:+.1f}%", "tono": "pos" if b >= 0 else "neg"},
            {"k": "Meses en que gana a GDX", "v": f"{sum(x[2] > y[2] for x, y in zip(ts, tb))} de {len(ts)}", "tono": ""},
        ],
        "curvas": [{"nombre": "Selección", "color": "#e8b23a", "datos": rg.puntos_curva(sel)}]
        + [{"nombre": k, "color": c, "datos": rg.puntos_curva(res["etf"][k])}
           for k, c in (("GDX", "#8b95a1"), ("GDXJ", "#5b6b7a")) if k in res["etf"]],
        "curva_base": 1.0,
        "curva_unidad": "×",
        "curva_titulo": "Un dólar en la selección y en los ETF del sector",
        "curva_sub": "Datos diarios con dividendos desde la primera entrada. Con pocos meses, la diferencia es anécdota.",
        "tabla": ("<div class='ops-scroll'><table class='ops'><thead><tr><th>Periodo</th><th>Elegidas</th>"
                  "<th>Selección</th><th>GDX</th><th>Diferencia (pts)</th></tr></thead>"
                  f"<tbody>{filas_mes}</tbody></table></div>"),
        "descartadas": {tk: motivo for tk, _t, motivo in rech},
        "resumen_vivo": {"texto": f"{a - b:+.2f} pts frente a GDX", "difs": {"mineras": round(float(a - b), 2)},
                         "meses": len(ent)},
    }
