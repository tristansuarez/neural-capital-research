"""
figuras.py — Detección de figuras técnicas + backtest honesto (event study).
============================================================================
Recorre una muestra del S&P 500 (velas diarias), detecta figuras de chartismo con
REGLAS FIJAS (pivotes, pendientes, tolerancias) y, para cada tipo, mide fuera de
muestra el retorno tras la ruptura frente a la tasa base del propio valor, a varios
horizontes. Igual que el event-study de KONCORDE, pero con figuras de gráfico.

Honestidad por delante:
  - Reglas geométricas fijas y reproducibles, no "ojo" subjetivo. No coincidirán
    exactamente con lo que dibujaría una persona, pero son objetivas y sin sesgo.
  - Cada figura se mide como EXCESO sobre la tasa base del valor, y orientada a su
    dirección: una figura alcista "funciona" si el precio sube; una bajista, si baja.
  - Se corrige por MULTIPLE-TESTING (Benjamini-Hochberg, FDR): se prueban muchas
    figuras x horizontes a la vez, así que algo "sale significativo" solo por azar.
    Sin esa corrección, el resultado engaña.
  - La literatura y nuestro propio KONCORDE anticipan que casi ninguna figura tendrá
    edge fiable. Esto lo MIDE, no lo promete.

NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

HZ_FIG = [5, 10, 21, 42, 63]
LAB_FIG = {5: "1 sem", 10: "2 sem", 21: "1 mes", 42: "2 meses", 63: "3 meses"}

# Horizontes intradía (en velas de 1 hora; ~6,5 velas por sesión)
HZ_FIG_INTRA = [3, 7, 14, 35, 70]
LAB_FIG_INTRA = {3: "½ día", 7: "1 día", 14: "2 días", 35: "1 sem", 70: "2 sem"}

# Horizontes semanales (en velas de 1 semana)
HZ_FIG_SEMANAL = [2, 4, 13, 26, 52]
LAB_FIG_SEMANAL = {2: "2 sem", 4: "1 mes", 13: "3 meses", 26: "6 meses", 52: "1 año"}

# Horizontes mensuales (en velas de 1 mes)
HZ_FIG_MENSUAL = [1, 2, 3, 6, 12]
LAB_FIG_MENSUAL = {1: "1 mes", 2: "2 meses", 3: "3 meses", 6: "6 meses", 12: "1 año"}

# Las mismas reglas en cada plazo, con el tiempo y la tolerancia a su medida: entre los dos techos, un mes en diario,
# dos en semanal y cuatro en mensual; una línea caduca al año, a los tres años y a los cinco sin que nadie la toque.
REGLAS = {
    "diario":   {},
    "intradia": {"margen": 0.004},
    "semanal":  {"separa": 8, "memoria": 156, "pct": 0.04, "pct_doble": 0.05, "margen": 0.02},
    "mensual":  {"separa": 4, "memoria": 60, "pct": 0.06, "pct_doble": 0.07, "giro": 2.0, "margen": 0.03},
}
VENTANA = {"diario": {"n_velas": 250}, "intradia": {"n_velas": 250}, "semanal": {"n_velas": 260, "lejos": 0.25}, "mensual": {"n_velas": 180, "lejos": 0.40}}

# tipo -> (nombre legible, dirección por defecto, color). Un color por familia y ninguno verde ni rojo, que son los de las velas.
FIGURAS = {
    "ruptura_resistencia":       ("Ruptura de resistencia", +1, "#5fb7c4"),
    "ruptura_soporte":           ("Ruptura de soporte",     -1, "#5fb7c4"),
    "ruptura_tendencia_bajista": ("Ruptura de línea bajista", +1, "#e8b23a"),
    "ruptura_tendencia_alcista": ("Ruptura de línea alcista", -1, "#e8b23a"),
    "doble_suelo":               ("Doble suelo", +1, "#b48ad6"),
    "doble_techo":               ("Doble techo", -1, "#b48ad6"),
    "compresion":                ("Compresión", 0, "#8a97a6"),
}


# --------------------------- detección ---------------------------
# Reglas tomadas de los manuales ANTES de medir nada (Murphy, caps. 4 y 5; Villahermosa, «Líneas»):
#   - Solo cuentan los giros con entidad: el precio debe retroceder 2,5 ATR (2 en mensual) para confirmar un techo o un
#     suelo. La fecha en que se confirma es la que se usa, nunca la del giro: no se mira al futuro.
#   - Soporte y resistencia son ZONAS horizontales con al menos dos giros a la misma altura, separados
#     dos semanas o más.
#   - Una línea de tendencia se traza con dos puntos, pero solo vale desde el TERCER toque. Los toques se
#     reparten por la línea (ningún tramo por debajo de un quinto del total) y ningún cierre la atraviesa.
#   - Un doble techo viene de una subida que arranca por debajo de su línea de cuello, separa los dos
#     techos al menos un mes, tiene el valle hacia el centro y solo existe cuando el precio cierra por
#     debajo de ese valle. El doble suelo, al revés.
#   - Rompe un CIERRE al otro lado con margen: un 1% en diario, un 2% en semanal, un 3% en mensual y un 0,4% en
#     velas de una hora.
#   - Todo se mide en escala logarítmica: un 10% ocupa lo mismo a 20 $ que a 200 $. En un año apenas cambia
#     nada; en quince, es lo que manda Murphy, y el visor dibuja con esa misma escala.
#   - Se buscan en el precio cotizado, que es el que se ve en pantalla, sin descontar dividendos. La
#     rentabilidad posterior sí los cuenta.
# Historia: hasta enero de 2027 bastaban dos picos seguidos cualesquiera. El 2 de enero de 2027 se revisaron
# a la vista de los dibujos, sin mirar rentabilidades: valle pegado a un techo, toques fuera de su línea y
# rectas que cortaban velas.
ATR_GIRO = 2.5        # retroceso que confirma un giro, en ATR
ATR_ZONA = 0.75       # lo que puede desviarse un giro del centro de su zona, en ATR
PCT_ZONA = 0.025      # y como mucho, en proporción del precio
PCT_DOBLE = 0.03      # diferencia máxima de altura entre los dos techos (Murphy, cap. 5), y nunca más de 1,5 ATR
ATR_LINEA = 0.5       # lo que puede desviarse un toque de su línea de tendencia
REPARTO = 0.2         # parte mínima de la línea (o del doble techo) que ocupa cada tramo
MARGEN = 0.01         # cierre al otro lado: un 1% en diario y un 3% en las de largo plazo (Murphy, cap. 4)
MEMORIA = 250         # velas que dura viva una línea sin volver a tocarla
SEPARA = 20           # velas mínimas entre los dos techos


def _atr(h, l, c, n=20):
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, prev) - np.minimum(l, prev)
    return pd.Series(tr).rolling(n, min_periods=5).mean().bfill().values


def giros(h, l, c, atr=None, mult=ATR_GIRO):
    """Techos y suelos con entidad: [(vela, precio, +1 techo / -1 suelo, vela en que se confirma)]."""
    atr = _atr(h, l, c) if atr is None else atr
    out, n = [], len(c)
    if n < 10:
        return out
    sube, ih, il = None, 0, 0
    for j in range(1, n):
        if sube is not False and h[j] >= h[ih]:
            ih = j
        if sube is not True and l[j] <= l[il]:
            il = j
        if sube is not False and j > ih and h[ih] - c[j] >= mult * atr[j]:
            out.append((ih, float(h[ih]), 1, j))
            sube, il = False, ih + 1 + int(np.argmin(l[ih + 1:j + 1]))
        elif sube is not True and j > il and c[j] - l[il] >= mult * atr[j]:
            out.append((il, float(l[il]), -1, j))
            sube, ih = True, il + 1 + int(np.argmax(h[il + 1:j + 1]))
    return out


def _precios(puntos):
    return [(x, float(np.exp(y))) for x, y in puntos]


def _linea(a, b, g, j, lado, h, l, c, atr, separa):
    """La recta por los giros a y b, si el giro g la confirma y el precio la respeta; si no, None."""
    (x0, y0), (x1, y1), (i, p) = a, b, g
    largo, m = i - x0, (y1 - y0) / (x1 - x0)
    if m * lado >= 0 or largo < 1.5 * separa or abs(m) * largo < ATR_GIRO * atr[i]:
        return None                             # mal inclinada, demasiado corta o casi horizontal
    if min(x1 - x0, i - x1) < REPARTO * largo or abs(y0 + m * largo - p) > ATR_LINEA * atr[i]:
        return None                             # toques amontonados, o el tercero no está en la línea
    t = np.arange(x0, j + 1)
    recta = y0 + m * (t - x0)
    extremo = h[t] if lado > 0 else l[t]
    if ((extremo - recta) * lado > ATR_ZONA * atr[t]).any() or ((c[t] - recta) * lado > ATR_LINEA / 2 * atr[t]).any():
        return None                             # atraviesa el precio
    return {"lado": lado, "x0": x0, "y0": y0, "m": m, "toques": [a, b, g]}


def _doble(previos, g, j, lado, h, l, atr, separa, pct):
    """Doble techo (o suelo) que acaba en el giro g, a falta de romper: con alguno de los giros anteriores."""
    i, p = g
    mas = (lambda x: x.max()) if lado > 0 else (lambda x: x.min())
    for x0, y0 in previos[::-1]:
        if i - x0 > 6.5 * separa or (y0 - p) * lado > pct:
            break                               # queda lejos, o hay un techo mayor por medio
        if i - x0 < separa or abs(p - y0) > min(pct, 1.5 * atr[i]):
            continue
        entre = slice(x0 + 1, i)
        v = x0 + 1 + int(np.argmin(l[entre]) if lado > 0 else np.argmax(h[entre]))
        cuello = float(l[v] if lado > 0 else h[v])
        if min(v - x0, i - v) < REPARTO * (i - x0) or min((y0 - cuello) * lado, (p - cuello) * lado) < ATR_GIRO * atr[i]:
            continue                            # valle pegado a un techo, o sin profundidad
        if (mas(h[entre] if lado > 0 else l[entre]) - (max(y0, p) if lado > 0 else min(y0, p))) * lado > 0:
            continue
        ini = max(0, x0 - 3 * separa)
        antes_h, antes_l = h[ini:x0 + 1], l[ini:x0 + 1]
        if lado > 0:
            previa, es_ext, bajo = y0 - antes_l.min(), y0 >= antes_h.max(), np.flatnonzero(antes_l <= cuello)
        else:
            previa, es_ext, bajo = antes_h.max() - y0, y0 <= antes_l.min(), np.flatnonzero(antes_h >= cuello)
        if not es_ext or previa < 5 * atr[x0] or not len(bajo):
            continue                            # sin tendencia previa que girar
        return {"lado": lado, "base": ini + int(bajo[-1]), "a": (x0, y0), "v": (v, cuello), "b": (i, p), "hasta": j + 3 * separa}
    return None


def _rupturas(h, l, c, separa=SEPARA, memoria=MEMORIA, pct=PCT_ZONA, pct_doble=PCT_DOBLE, giro=ATR_GIRO, margen=MARGEN, vivas=None):
    """Recorre las velas en orden y va soltando figuras completas: dicts con tipo, dir, vela de ruptura y
    geometría. Si se pasa la lista `vivas`, deja en ella los niveles y líneas aún sin romper."""
    h, l, c = (np.log(np.asarray(x, float)) for x in (h, l, c))
    atr, n = _atr(h, l, c), len(c)
    por_vela = {}
    for g in giros(h, l, c, atr, giro):
        por_vela.setdefault(g[3], []).append(g)
    hist = {1: [], -1: []}                    # giros confirmados de cada lado
    niveles, lineas, dobles = [], [], []
    firme = lambda v: len(v["toques"]) >= 2 and v["toques"][-1][0] - v["toques"][0][0] >= separa / 2
    for j in range(n):
        for (i, p, lado, _conf) in por_vela.get(j, []):
            # zonas horizontales: el giro se une a una viva a su altura, o abre otra
            tol = min(ATR_ZONA * atr[i], pct)
            mio = [v for v in niveles if v["lado"] == lado and abs(v["y"] - p) <= tol]
            if mio:
                v = min(mio, key=lambda v: abs(v["y"] - p))
                v["toques"].append((i, p))
                v["y"] = float(np.mean([y for _, y in v["toques"]]))
            else:
                niveles.append({"lado": lado, "y": p, "toques": [(i, p)]})
            # líneas de tendencia: suelos crecientes o techos decrecientes, con tercer toque
            for r in lineas:
                if r["lado"] == lado and abs(r["y0"] + r["m"] * (i - r["x0"]) - p) <= ATR_LINEA * atr[i]:
                    r["toques"].append((i, p))
            previos = [g for g in hist[lado] if i - g[0] <= memoria][-6:]
            nuevas = [r for a in range(len(previos)) for b in range(a + 1, len(previos))
                      if (r := _linea(previos[a], previos[b], (i, p), j, lado, h, l, c, atr, separa))]
            if nuevas:
                mejor = min(nuevas, key=lambda r: r["x0"])
                if not any(r["lado"] == lado and (i, p) in r["toques"] for r in lineas):     # si ya toca una, es la misma
                    lineas = [r for r in lineas if r["lado"] != lado or len(r["toques"]) > 3] + [mejor]
            d = _doble(hist[lado][-4:], (i, p), j, lado, h, l, atr, separa, pct_doble)
            if d:
                dobles.append(d)
            hist[lado].append((i, p))
        # ¿qué rompe esta vela?
        quedan = []
        for v in niveles:
            tope = (max if v["lado"] > 0 else min)(y for _, y in v["toques"])
            if (c[j] - tope) * v["lado"] > margen:
                if firme(v):
                    yield {"tipo": "ruptura_resistencia" if v["lado"] > 0 else "ruptura_soporte", "dir": v["lado"], "j": j,
                           "y": float(np.exp(v["y"])), "toques": _precios(v["toques"])}
            elif j - v["toques"][-1][0] <= memoria:
                quedan.append(v)
        niveles = quedan
        rotas = [r for r in lineas if (c[j] - r["y0"] - r["m"] * (j - r["x0"])) * r["lado"] > margen]
        if rotas:
            lineas = [r for r in lineas if r not in rotas]
            for lado in {r["lado"] for r in rotas}:
                r = max((r for r in rotas if r["lado"] == lado), key=lambda r: (len(r["toques"]), -r["x0"]))
                yield {"tipo": "ruptura_tendencia_bajista" if lado > 0 else "ruptura_tendencia_alcista", "dir": lado, "j": j,
                       "x0": r["x0"], "y0": float(np.exp(r["y0"])), "y1": float(np.exp(r["y0"] + r["m"] * (j - r["x0"]))), "toques": _precios(r["toques"])}
        lineas = [r for r in lineas if j - r["toques"][-1][0] <= memoria]
        sigue = []
        for d in dobles:
            s_, cuello = d["lado"], d["v"][1]
            if (cuello - c[j]) * s_ > margen:
                yield {"tipo": "doble_techo" if s_ > 0 else "doble_suelo", "dir": -s_, "j": j, "y": float(np.exp(cuello)),
                       "base": d["base"], "puntos": _precios([d["a"], d["v"], d["b"]])}
            elif j <= d["hasta"] and c[j] * s_ <= max(d["a"][1] * s_, d["b"][1] * s_) + margen:
                sigue.append(d)
        dobles = sigue
    if vivas is not None:
        vivas += [{**v, "y": float(np.exp(v["y"])), "toques": _precios(v["toques"])} for v in niveles if firme(v)]
        vivas += [{**r, "y0": float(np.exp(r["y0"])), "hoy": float(np.exp(r["y0"] + r["m"] * (n - 1 - r["x0"]))), "toques": _precios(r["toques"])} for r in lineas]


def detectar(h, l, c, **kw):
    """Lista de eventos (vela de ruptura, tipo, dirección)."""
    return [(f["j"], f["tipo"], f["dir"]) for f in _rupturas(h, l, c, **kw)]


def _zona(toques):
    ys = [y for _, y in toques]
    return float(min(ys)), float(max(ys))


def _trazos(f):
    """Geometría de una figura para dibujarla."""
    j = int(f["j"])
    toques = [{"k": "toque", "x": int(x), "y": float(y)} for x, y in f.get("toques", [])]
    if "puntos" in f:                         # la M (o la W) entera: desde el cuello y hasta volver a él
        pts = [(f["base"], f["y"]), *f["puntos"], (j, f["y"])]
        return [{"k": "poli", "p": [[int(x), float(y)] for x, y in pts]}]
    if "x0" in f:
        return [{"k": "linea", "x0": int(f["x0"]), "y0": float(f["y0"]), "x1": j, "y1": float(f["y1"])}, *toques]
    a, b = _zona(f["toques"])
    return [{"k": "zona", "x0": int(f["toques"][0][0]), "x1": j, "y0": a, "y1": b}, *toques]


def detectar_geom(h, l, c, **kw):
    """Como detectar(), con la geometría (en índices de vela) para dibujarla."""
    return [{"tipo": f["tipo"], "nombre": FIGURAS[f["tipo"]][0], "color": FIGURAS[f["tipo"]][2], "dir": f["dir"], "y": float(f.get("y1", f["y"] if "y" in f else 0)),
             "break": int(f["j"]), "toques": len(f.get("toques", [])), "trazos": _trazos(f)} for f in _rupturas(h, l, c, **kw)]


PRIORIDAD = {"doble_techo": 3, "doble_suelo": 3, "ruptura_tendencia_alcista": 2, "ruptura_tendencia_bajista": 2}


def _mueve(t, s):
    """Traslada un trazo `s` velas a la izquierda y redondea los precios."""
    t = dict(t)
    for k in ("x", "x0", "x1"):
        if k in t:
            t[k] = int(t[k]) - s
    for k in ("y", "y0", "y1"):
        if k in t:
            t[k] = round(float(t[k]), 2)
    if "p" in t:
        t["p"] = [[int(x) - s, round(float(y), 2)] for x, y in t["p"]]
    return t


def _inicio(f):
    return min(min((t[k] for k in ("x", "x0") if k in t), default=t["p"][0][0] if "p" in t else 0) for t in f["trazos"])


FAMILIA = {"doble_techo": "doble", "doble_suelo": "doble", "ruptura_tendencia_alcista": "linea", "ruptura_tendencia_bajista": "linea"}


def _sin_amontonar(figs, max_figs):
    """De las figuras ya completas, las que se pueden leer juntas: primero los dobles techos y suelos, luego
    las líneas y luego las zonas, de la más reciente a la más antigua. Dos de la misma clase no comparten
    más de un tercio de su tramo; dos de clase distinta pueden convivir si no ocupan casi el mismo."""
    elegidas = []
    for g in sorted(figs, key=lambda g: (-PRIORIDAD.get(g["tipo"], 1), -g["break"])):
        a, b, choca = _inicio(g), g["break"], False
        for q in elegidas:
            a2, b2 = _inicio(q), q["break"]
            comun, clase = min(b, b2) - max(a, a2), FAMILIA.get(g["tipo"]) == FAMILIA.get(q["tipo"])
            choca |= comun > (min(b - a, b2 - a2) * 0.34 if clase else max(b - a, b2 - a2) * 0.75) or (g["break"] == q["break"])
        if not choca:
            elegidas.append(g)
    return sorted(elegidas, key=lambda g: g["break"])[-max_figs:]


def _exportar_ticker(O, H, L, C, fechas=None, n_velas=250, max_figs=3, lejos=0.15, **kw):
    """Lo que se dibuja en el visor: las últimas velas, las figuras completas más recientes que caben
    enteras en la ventana y las zonas y líneas que siguen vivas cerca del precio."""
    O, H, L, C = (np.asarray(x, float) for x in (O, H, L, C))
    n = len(C)
    s, ult = max(0, n - n_velas), n - 1
    vivas, figs = [], []
    for f in _rupturas(H, L, C, vivas=vivas, **kw):
        g = {"tipo": f["tipo"], "nombre": FIGURAS[f["tipo"]][0], "color": FIGURAS[f["tipo"]][2], "dir": f["dir"],
             "break": int(f["j"]), "nivel": round(float(f["y1"] if "y1" in f else f["y"]), 2), "toques": len(f.get("toques", [])), "trazos": _trazos(f)}
        if _inicio(g) >= s:
            figs.append(g)
    out = [{**g, "break": g["break"] - s, "trazos": [_mueve(t, s) for t in g["trazos"]]} for g in _sin_amontonar(figs, max_figs)]
    # lo que sigue vivo cerca del precio (un 15% en diario, o 6 ATR si se mueve más, con un tope del 40%): la resistencia y el soporte más próximos y
    # la línea de tendencia con más toques de cada lado. Un nivel más lejano no dice nada hoy.
    vig, radio = [], min(max(lejos, 6 * float(_atr(H, L, C)[-1]) / C[-1]), 0.40)
    for lado, nombre in ((1, "Resistencia"), (-1, "Soporte")):
        cerca = [v for v in vivas if "m" not in v and v["lado"] == lado and v["toques"][0][0] >= s and abs(v["y"] / C[-1] - 1) <= radio]
        if cerca:
            v = min(cerca, key=lambda v: abs(v["y"] - C[-1]))
            a, b = _zona(v["toques"])
            vig.append({"nombre": nombre, "nivel": round(v["y"], 2), "zona": [round(a, 2), round(b, 2)], "toques": len(v["toques"]), "trazos": [_mueve(t, s) for t in (
                {"k": "zona", "x0": v["toques"][0][0], "x1": ult, "y0": a, "y1": b}, *({"k": "toque", "x": x, "y": y} for x, y in v["toques"]))]})
        lin = [v for v in vivas if "m" in v and v["lado"] == lado and v["x0"] >= s and abs(v["hoy"] / C[-1] - 1) <= radio]
        if lin:
            v = max(lin, key=lambda v: (len(v["toques"]), -v["x0"]))
            y1 = v["hoy"]
            vig.append({"nombre": "Línea bajista" if lado > 0 else "Línea alcista", "nivel": round(float(y1), 2), "toques": len(v["toques"]),
                        "trazos": [_mueve(t, s) for t in ({"k": "linea", "x0": v["x0"], "y0": v["y0"], "x1": ult, "y1": y1},
                                                          *({"k": "toque", "x": x, "y": y} for x, y in v["toques"]))]})
    return {"velas": [[round(float(x[i]), 2) for x in (O, H, L, C)] for i in range(s, n)],
            "fechas": list(fechas[s:n]) if fechas is not None else None, "figuras": out, "vigentes": vig}


def para_dibujar(d, plazo):
    """Velas, figuras y niveles de un DataFrame ya en su plazo, con las mismas reglas que el estudio."""
    o, h, l, c, fechas, *_ = velas_de(d, plazo)
    return _exportar_ticker(o, h, l, c, fechas, **VENTANA[plazo], **REGLAS[plazo])


# --------------------------- compresión (squeeze) ---------------------------
def _ratio_compresion(h, l, c, corto=10, largo=50):
    """Rango medio reciente (corto) / rango medio normal (largo). <1 = contraído."""
    tr = np.maximum(np.asarray(h, float) - np.asarray(l, float), 1e-9)
    s = pd.Series(tr)
    return (s.rolling(corto).mean() / s.rolling(largo).mean()).values


def eventos_compresion(h, l, c, corto=10, largo=50, thr=0.55, buf=0.005, win=40):
    """Eventos para el backtest: cuando una compresión fuerte ROMPE su rango (arriba/abajo).

    Máquina de estados, vela a vela: se arma con la primera vela comprimida, vigila ese rango
    hasta que rompe o caduca, y solo entonces puede armarse otra. (La versión anterior elegía la
    vela de partida sabiendo si acabaría rompiendo, y contaba la misma ruptura varias veces.)"""
    n = len(c)
    ratio = _ratio_compresion(h, l, c, corto, largo)
    ev, i = [], largo
    while i < n:
        if not np.isfinite(ratio[i]) or ratio[i] >= thr:
            i += 1
            continue
        alto = float(np.max(h[i - corto + 1:i + 1])) * (1 + buf)
        bajo = float(np.min(l[i - corto + 1:i + 1])) * (1 - buf)
        fin = i + win
        for j in range(i + 1, min(i + win, n)):
            if c[j] > alto or c[j] < bajo:
                ev.append((j, "compresion", +1 if c[j] > alto else -1))
                fin = max(j, i + corto)
                break
        i = fin + 1
    return ev


# --------------------------- datos ---------------------------
def _ohlc_sintetico(seed, n=2600):
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.012, n)
    c = 100 * np.exp(np.cumsum(r))
    ruido = np.abs(rng.normal(0, 0.006, n)) * c
    h = c + ruido; l = c - ruido
    o = np.empty(n); o[0] = c[0]; o[1:] = c[:-1]      # apertura ≈ cierre anterior
    o = np.clip(o, l, h)
    return o, h, l, c


def _orden(idx):
    """Índice temporal -> segundos UTC: el calendario común de todos los valores."""
    idx = pd.DatetimeIndex(idx)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    return ((idx - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).values


def _muestra_sintetica(n_tickers=25):
    for s in range(n_tickers):
        o, h, l, c = _ohlc_sintetico(1000 + s)
        yield f"SYN{s}", (o, h, l, c, None, np.arange(len(c)), c)


FORMATO = {"diario": "%Y-%m-%d", "semanal": "%Y-%m-%d", "mensual": "%Y-%m", "intradia": "%Y-%m-%d %H:%M"}
_LARGAS = {}


def velas_de(d, plazo):
    """(O, H, L, C cotizados, fechas, orden común, cierre con dividendos) de un DataFrame ya en su plazo."""
    return (*(d[k].values.astype(float) for k in ("Open", "High", "Low", "Close")), [f.strftime(FORMATO[plazo]) for f in d.index],
            _orden(d.index), d["Adj Close" if "Adj Close" in d else "Close"].values.astype(float))


def _muestra_real(plazo, n_tickers, anos):
    """Diario, semanal y mensual salen de una misma descarga de velas diarias; las de una hora, aparte
    (Yahoo solo guarda dos años)."""
    import datetime as dt
    import data
    import escaner as esc
    tickers = esc.obtener_sp500()[:n_tickers]
    if plazo == "intradia":
        datos = data.descargar_ohlcv(tickers, None, lote=20, cotizado=True, period="2y", interval="1h")
    else:
        if not _LARGAS:
            _LARGAS.update(data.descargar_ohlcv(tickers, (dt.date.today() - dt.timedelta(days=int(15.3 * 365.25))).isoformat(), cotizado=True))
        datos = _LARGAS
    minimo = {"diario": 300, "intradia": 200, "semanal": 100, "mensual": 40}[plazo]
    for tk in tickers:
        d = datos.get(tk)
        if d is None:
            continue
        if plazo == "diario":
            d = d[d.index >= d.index[-1] - pd.Timedelta(days=int(anos * 365.25))]
        elif plazo != "intradia":
            d = data.agrupa(d, {"semanal": "S", "mensual": "M"}[plazo])
        if len(d) >= minimo:
            yield tk, velas_de(d, plazo)


# --------------------------- backtest ---------------------------
def backtest_figuras(sintetico=False, n_tickers=60, anos=10, plazo="diario"):
    hz, lab, id_exp, etiqueta, tipo_txt_fmt, intro_extra = {
        "diario": (HZ_FIG, LAB_FIG, "figuras_tecnicas", "Figuras técnicas (S&P 500)", "Chartismo · event study · {u} valores · backtest %d años" % anos, ""),
        "intradia": (HZ_FIG_INTRA, LAB_FIG_INTRA, "figuras_intradia", "Figuras técnicas · intradía (1h)", "Chartismo intradía · velas 1h · event study · {u} valores · ~2 años",
                     " Detección sobre velas de 1 hora; la ventaja se mide a horizontes intradía y de pocos días. El histórico horario gratuito llega a ~2 años."),
        "semanal": (HZ_FIG_SEMANAL, LAB_FIG_SEMANAL, "figuras_semanal", "Figuras técnicas · semanal", "Chartismo semanal · velas 1 semana · event study · {u} valores · ~15 años",
                    " Detección sobre velas semanales; la ventaja se mide de dos semanas a un año."),
        "mensual": (HZ_FIG_MENSUAL, LAB_FIG_MENSUAL, "figuras_mensual", "Figuras técnicas · mensual", "Chartismo mensual · velas 1 mes · event study · {u} valores · ~15 años",
                    " Detección sobre velas mensuales; la ventaja se mide a horizontes de meses a un año. Con tan pocas velas, las figuras son escasas y lentas."),
    }[plazo]
    fuente = _muestra_sintetica(25 if plazo == "diario" else 20) if sintetico else _muestra_real(plazo, n_tickers, anos)
    kw = REGLAS[plazo]
    est = es.EstudioEventos(hz)
    try:
        for _tk, (_o, H, L, C, _fechas, orden, con_div) in fuente:
            try:
                ev = detectar(H, L, C, **kw) + eventos_compresion(H, L, C)
            except Exception:
                continue
            por_tipo = {}
            for (i, tipo, d) in sorted(set(ev)):      # una ruptura cuenta una vez por tipo
                por_tipo.setdefault(tipo, []).append((i, d))
            est.añade(_tk, orden, con_div, por_tipo)
    except Exception as e:
        print(f"   (figuras: {e})", flush=True)
        return None
    tickers_usados = list(est.datos)
    usados = len(tickers_usados)

    res = est.mide()
    figuras = []
    for tipo, (nombre, _dir, color) in FIGURAS.items():
        pts = [es.punto(lab[h], res[(tipo, h)]) for h in hz if res.get((tipo, h))]
        if pts:
            figuras.append({"tipo": tipo, "nombre": nombre, "color": color,
                            "n_eventos": est.n_eventos(tipo), "puntos": pts})
    if not figuras:
        if not usados:
            return None
        n = sum(est.n_eventos(t) for t in FIGURAS)
        return {"id": id_exp, "etiqueta": etiqueta, "tipo": tipo_txt_fmt.format(u=usados), "modelo": "figuras",
                "sin_datos": True, "sin_datos_txt": (
                    f"Con las reglas de los manuales solo aparecen {n} figuras completas en {usados} valores, menos de 40 de "
                    "cada tipo. No bastan para medir nada.")}
    n_celdas, favor, contra = es.cerrar_lote(figuras)
    return {
        "id": id_exp,
        "etiqueta": etiqueta,
        "tipo": tipo_txt_fmt.format(u=usados),
        "modelo": "figuras",
        "figuras_panel": True,
        "tickers": sorted(tickers_usados),
        "intro": ("Cada figura se detecta con reglas fijas y se mide su retorno tras la ruptura, "
                  "orientado a su dirección (alcista = sube; bajista = baja), frente a la tasa base "
                  "del valor. «Ventaja» positiva = la figura funciona en su sentido." + intro_extra),
        "figuras": figuras,
        "n_celdas": n_celdas,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": (f"Se han evaluado {n_celdas} combinaciones figura×horizonte. Corrigiendo "
                     f"por haber hecho tantas (Benjamini-Hochberg, FDR 10%), <b>{favor}</b> quedan a favor "
                     f"de la figura y <b>{contra}</b> en su contra."),
        "nota": ("Las reglas son las de los manuales (Murphy): zonas de soporte y resistencia con dos giros o más, "
                 "líneas de tendencia con tres toques repartidos y sin cortar el precio, dobles techos y suelos con tendencia "
                 "previa y el valle centrado, y un cierre al otro lado con margen (un 1% en diario). Se buscan en el precio cotizado y en "
                 "escala logarítmica; la rentabilidad posterior incluye los dividendos. Las reglas se afinaron el 2 de enero de 2027 "
                 "mirando los dibujos, antes de volver a medir. "
                 "Cada giro cuenta desde el día en que se confirma, no desde el día en que ocurrió. La "
                 "significancia se mide por fechas y tramos de calendario, no por señales sueltas: varias "
                 "acciones que rompen el mismo día son casi un solo "
                 "dato. Universo: miembros ACTUALES del S&P 500, con el sesgo de supervivencia que eso "
                 "implica. No es recomendación de inversión."),
    }
