"""
garch_forward.py
================
Modelo GARCH(1,1) de volatilidad, como experimento del laboratorio.

A diferencia de los demas, NO predice direccion ni opera: predice la VOLATILIDAD
(el tamano de los movimientos) un dia por delante. La direccion del precio es casi
impredecible, pero la volatilidad SI tiene estructura: se agrupa (dias movidos con
movidos, tranquilos con tranquilos). Eso es lo que captura un GARCH (Nobel de Engle).

Como se mide, con honestidad y fuera de muestra:
  - Walk-forward: se ajusta el GARCH sobre el pasado, se preve la varianza de manana,
    se avanza en el tiempo y se reajusta cada trimestre. Entre reajustes, los parametros
    quedan fijos y la varianza se actualiza cada dia con el retorno realizado (filtro).
  - Se compara contra la alternativa sencilla que usa la banca desde 1996 (RiskMetrics): una media de
    los movimientos pasados que pesa mas los ultimos dias, con factor 0,94. No tiene nada que estimar.
  - La metrica de error es la QLIKE (estandar para previsiones de volatilidad).
  - El titular es cuanto mejora el GARCH el error de esa media (%), con su significancia
    por bootstrap por bloques. Si el intervalo no cruza el cero, la mejora es real.

CORRECCIONES DE ENERO DE 2027. El rival era la volatilidad de los ultimos 21 dias, medida ademas
alrededor de la media de esos mismos dias, lo que la dejaba siempre un 5% corta. Las dos cosas
regalaban ventaja al modelo: en platino, toda. Frente a la media exponencial el GARCH aporta en el
S&P 500 y casi nada en los metales a un dia vista. Y la «correlacion prevision-realidad» que se publicaba (0,93 en
oro) comparaba la prevision con la volatilidad de los 21 dias ANTERIORES, es decir, con algo
que el modelo ya habia visto. Ahora se compara con la de los 21 dias SIGUIENTES, que es lo
que se intenta prever, y se publica al lado la de la media sencilla. El titular (mejora del
error) no tenia ese problema.

NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import zlib

import config
import data
import estadistica as es

ANNUAL = float(np.sqrt(252))
LAMBDA = 0.94           # RiskMetrics (1996): peso de la media exponencial, fijo
MES = 21                # «repetir el último mes», la comparación que se da como contexto
REFIT_GARCH = 63        # reajustar el GARCH cada ~trimestre (estable, mas rapido)
ACTIVO = "oro"

# Metales sobre los que corre el GARCH (oro ya estaba; los demas se anaden aqui).
METALES = ["oro", "plata", "platino", "paladio", "cobre"]
# El S&P 500 se añade porque la cartera de volatilidad objetivo y el aviso de saltos dependen de que
# también ahí se pueda prever. No entra en el panel de metales.
ACTIVOS = METALES + ["sp500"]
NOMBRE_METAL = {"oro": "oro", "plata": "plata", "platino": "platino",
                "paladio": "paladio", "cobre": "cobre", "sp500": "S&P 500"}
ARTICULO = {"oro": "del oro", "plata": "de la plata", "platino": "del platino",
            "paladio": "del paladio", "cobre": "del cobre", "sp500": "del S&P 500"}
COLOR_METAL = {"oro": "#e8b23a", "plata": "#c0c5cc", "platino": "#8fb8c9",
               "paladio": "#b48ad6", "cobre": "#d08a5a", "sp500": "#6ec08a"}

HORIZONTES_G = [1, 5, 10, 21, 63]
LABEL_H = {1: "1 día", 5: "1 sem", 10: "2 sem", 21: "1 mes", 63: "3 meses"}

# Estructura de plazos de la PREVISIÓN actual (hasta el máximo plazo útil ~1 año).
PREV_H = [1, 5, 10, 21, 42, 63, 126, 252]
LABEL_PREV = {1: "1 día", 5: "1 sem", 10: "2 sem", 21: "1 mes",
              42: "2 meses", 63: "3 meses", 126: "6 meses", 252: "1 año"}
SKILL_SET = set(HORIZONTES_G)


def _serie_sintetica(activo):
    """Serie de precios sintética con clustering de volatilidad (para pruebas offline)."""
    seed = zlib.crc32(activo.encode())       # hash() cambia en cada ejecución
    rng = np.random.default_rng(seed)
    n = 3500
    sigma2 = 1.0
    om, al, be = 0.02, 0.08, 0.90
    r = np.empty(n)
    for i in range(n):
        sigma2 = om + al * (r[i - 1] ** 2 if i else 0.0) + be * sigma2
        r[i] = rng.normal(0, np.sqrt(sigma2))
    precio = 100.0 * np.exp(np.cumsum(r) / 100.0)
    idx = pd.bdate_range(end="2024-07-01", periods=n)
    return pd.Series(precio, index=idx)


def _retornos(sintetico=False, activo=ACTIVO):
    if sintetico:
        if activo in ("oro", "plata"):
            serie = data.cargar_sinteticos()[activo]
        else:
            serie = _serie_sintetica(activo)
    else:
        serie = data.cargar_panel([activo])[activo]
    r = (np.log(serie / serie.shift(1)).dropna()) * 100.0   # retornos diarios en %
    return r


def _qlike(realized_var, forecast_var):
    """Perdida QLIKE: penaliza igual de bien sobre/infra-estimar; robusta para volatilidad."""
    fv = np.maximum(forecast_var, 1e-8)
    rv = np.maximum(realized_var, 1e-12)
    return rv / fv - np.log(rv / fv) - 1.0


def _sin_datos(msg, activo="oro"):
    return {"id": f"garch_{activo}", "etiqueta": f"GARCH (volatilidad {ARTICULO[activo]})",
            "tipo": "Volatilidad · GARCH(1,1) · fuera de muestra",
            "modelo": "garch_1_1", "sin_datos": True, "sin_datos_txt": msg}


def evaluar_garch(sintetico=False, activo="oro"):
    from arch import arch_model
    try:
        r = _retornos(sintetico=sintetico, activo=activo)
    except Exception:
        return _sin_datos(f"No se pudieron cargar datos {ARTICULO[activo]} todavía.", activo)
    fechas, vals, n = r.index, r.values, len(r)
    train = config.TRAIN_WINDOW
    if n < train + 100:
        return _sin_datos("No hay suficiente histórico para evaluar el GARCH todavía.", activo)

    fc_g, fc_n, fc_m, rv_real = [], [], [], []
    HZ_g = {h: [] for h in HORIZONTES_G}   # QLIKE del GARCH por horizonte
    HZ_n = {h: [] for h in HORIZONTES_G}   # QLIKE de la media exponencial por horizonte
    V21 = []                               # (i, vol prevista, la de la media exponencial, vol realizada DESPUÉS), a 21 sesiones
    RATIO = {h: [] for h in PREV_H}        # vol_real/vol_prevista por horizonte (calibra bandas)
    omega = alpha = beta = mu = sigma2 = last_r = None
    alpha_beta = None
    med = float(vals[:60].mean())
    ew = float(np.var(vals[:60]))
    for x in vals[:train]:                 # la media exponencial llega rodada al primer día evaluado
        ew = LAMBDA * ew + (1.0 - LAMBDA) * (x - med) ** 2
    t = train
    while t < n:
        if sigma2 is None or (t - train) % REFIT_GARCH == 0:
            try:
                res = arch_model(vals[:t], mean="Constant", vol="Garch",
                                 p=1, q=1, rescale=False).fit(disp="off", show_warning=False)
                mu = float(res.params.get("mu", 0.0))
                omega = float(res.params["omega"])
                alpha = float(res.params["alpha[1]"])
                beta = float(res.params["beta[1]"])
                alpha_beta = alpha + beta
                sigma2 = float(res.conditional_volatility[-1] ** 2)
                last_r = vals[t - 1]
            except Exception:
                if sigma2 is None:
                    t += 1
                    continue
        # previsión de varianza para el día t (1 día por delante)
        f_var = omega + alpha * (last_r - mu) ** 2 + beta * sigma2
        n_var = ew                                               # el rival: no se estima nada
        rv = float((vals[t] - mu) ** 2)                          # varianza realizada del día
        fc_g.append(f_var); fc_n.append(n_var); rv_real.append(rv)
        fc_m.append(float(np.mean((vals[t - MES:t] - mu) ** 2)))
        # multi-horizonte: previsión de la varianza MEDIA de los próximos h días
        ab = alpha + beta
        lr = omega / (1.0 - ab) if 0 < ab < 1 else f_var
        for hh in PREV_H:
            if t + hh > n:
                continue
            geom = (1.0 - ab ** hh) / (1.0 - ab) if 0 < ab < 1 else float(hh)
            fc_avg = lr + (f_var - lr) * (geom / hh)               # varianza media prevista
            real_avg = float(np.mean((vals[t:t + hh] - mu) ** 2))  # varianza media realizada
            if fc_avg > 0:
                RATIO[hh].append(np.sqrt(max(real_avg, 0.0)) / np.sqrt(fc_avg))
            if hh in SKILL_SET:
                HZ_g[hh].append(_qlike(real_avg, fc_avg))
                HZ_n[hh].append(_qlike(real_avg, n_var))       # una media no vuelve a ningún sitio: igual a todo plazo
                if hh == MES:
                    V21.append((t, np.sqrt(fc_avg), np.sqrt(n_var), np.sqrt(real_avg)))
        # actualizar el filtro para mañana
        sigma2 = f_var
        last_r = vals[t]
        ew = LAMBDA * ew + (1.0 - LAMBDA) * (vals[t] - mu) ** 2
        t += 1

    if len(fc_g) < 100:
        return _sin_datos("El ajuste del GARCH no produjo suficientes previsiones.", activo)

    fc_g = np.array(fc_g); fc_n = np.array(fc_n); rv_real = np.array(rv_real)
    perd_g, perd_n = _qlike(rv_real, fc_g), _qlike(rv_real, fc_n)
    sig = es.boot_mejora(perd_n, perd_g, bloque=MES)
    frente_mes = es.boot_mejora(_qlike(rv_real, np.array(fc_m)), perd_g, bloque=MES)["m"]
    mejora = sig["m"]

    # prevista para los 21 días siguientes frente a la que de verdad hubo en esos 21 días
    V = np.array(V21, float)
    vp, vn, vr = V[:, 1] * ANNUAL, V[:, 2] * ANNUAL, V[:, 3] * ANNUAL
    fechas_ev = [fechas[int(i)].strftime("%Y-%m-%d") for i in V[:, 0]]
    corr, corr_n = float(np.corrcoef(vp, vr)[0, 1]), float(np.corrcoef(vn, vr)[0, 1])
    acierto = float(np.mean((vp > np.median(vp)) == (vr > np.median(vr)))) * 100.0

    PASO = max(1, len(vp) // 600)   # no más de ~600 puntos en el gráfico
    curva = [{"fecha": fechas_ev[i], "valor": round(float(vp[i]), 1)} for i in range(0, len(vp), PASO)]
    curva2 = [{"fecha": fechas_ev[i], "valor": round(float(vr[i]), 1)} for i in range(0, len(vr), PASO)]

    color = COLOR_METAL[activo]
    return {
        "id": f"garch_{activo}",
        "etiqueta": f"GARCH (volatilidad {ARTICULO[activo]})",
        "tipo": "Volatilidad · GARCH(1,1) · fuera de muestra",
        "modelo": "garch_1_1",
        "metal": activo,
        "color": color,
        "headline": {"valor": round(mejora, 1),
                     "etiqueta": "Mejora frente a una media que pesa más los últimos días",
                     "sufijo": "%", "decimales": 1},
        "significancia": {"p_valor": sig["p"], "ic90": sig["ic"],
                          "etiqueta": "mejora del error (%)"},
        "cards": [
            {"k": "Correlación con la volatilidad del mes siguiente", "v": f"{corr:.2f}", "tono": ""},
            {"k": "La misma, con la media sencilla", "v": f"{corr_n:.2f}", "tono": ""},
            {"k": "Mejora frente a repetir el último mes", "v": f"{frente_mes:+.1f}%", "tono": ""},
            {"k": "Persistencia (α+β)", "v": f"{alpha_beta:.2f}", "tono": ""},
            {"k": "Acierta si el mes siguiente será movido o tranquilo", "v": f"{acierto:.0f}%", "tono": ""},
            {"k": "Volatilidad media anual", "v": f"{np.nanmean(vr):.1f}%", "tono": ""},
            {"k": "Días evaluados", "v": str(len(vp)), "tono": ""},
        ],
        "diagnostico": {},
        "curva": curva,
        "curva2": {"nombre": "Volatilidad que hubo después (21 días)", "datos": curva2},
        "curva_color": color,
        "curva_nombre": "Volatilidad prevista",
        "curva_unidad": "%",
        "curva_base": round(float(np.nanmean(vr)), 1),
        "curva_titulo": f"Volatilidad {ARTICULO[activo]}: prevista vs realizada",
        "curva_sub": ("La línea de color es la volatilidad que el modelo anticipa para los 21 días siguientes; "
                      "la otra, la que de verdad hubo en esos 21 días. Donde se separan, el modelo no vio venir "
                      "el cambio: suele ocurrir al empezar los sustos, no al terminar. La línea de puntos es "
                      "la volatilidad media."),
        "nota": ("Prever la volatilidad no es prever la dirección: esto dice si el precio se moverá mucho, no "
                 "hacia dónde. El rival es la media exponencial de RiskMetrics (factor 0,94), que no necesita modelo. Hasta "
                 "enero de 2027 se usaba uno más flojo, la volatilidad del último mes, y la correlación publicada (0,93 "
                 "en oro) comparaba la previsión con los 21 días ya pasados."),
        "horizonte": _horizonte_garch(HZ_g, HZ_n, alpha_beta),
        "prevision": _prevision_actual(vals, fechas, RATIO, activo),
    }


def _prevision_actual(vals, fechas, RATIO, activo="oro"):
    """Estructura de plazos de la volatilidad esperada DESDE HOY (1 día..1 año), con banda."""
    from arch import arch_model
    try:
        res = arch_model(vals, mean="Constant", vol="Garch", p=1, q=1,
                         rescale=False).fit(disp="off", show_warning=False)
        omega = float(res.params["omega"])
        ab = float(res.params["alpha[1]"]) + float(res.params["beta[1]"])
        f_next = float(res.forecast(horizon=1, reindex=False).variance.values[-1, 0])
    except Exception:
        return None
    lr = omega / (1.0 - ab) if 0 < ab < 1 else f_next      # varianza de largo plazo
    puntos = []
    for hh in PREV_H:
        geom = (1.0 - ab ** hh) / (1.0 - ab) if 0 < ab < 1 else float(hh)
        avg_var = lr + (f_next - lr) * (geom / hh)
        vol = float(np.sqrt(max(avg_var, 1e-12)) * ANNUAL)
        rr = np.array(RATIO.get(hh, []))
        lo_r, hi_r = (np.percentile(rr, [5, 95]) if len(rr) > 30 else (0.7, 1.4))
        puntos.append({"h": hh, "etiqueta": LABEL_PREV[hh], "vol": round(vol, 1),
                       "lo": round(float(vol * lo_r), 1), "hi": round(float(vol * hi_r), 1)})
    vol_lr = float(np.sqrt(max(lr, 1e-12)) * ANNUAL)
    vol_1d = puntos[0]["vol"]
    if vol_1d > vol_lr:
        regimen = (f"Movido: la volatilidad está por encima de su media (~{vol_lr:.1f}%). "
                   f"El modelo espera que se vaya calmando hacia ese nivel.")
    else:
        regimen = (f"Tranquilo: la volatilidad está por debajo de su media (~{vol_lr:.1f}%). "
                   f"El modelo espera que repunte hacia ese nivel.")
    return {
        "titulo": f"Previsión actual de volatilidad {ARTICULO[activo]}",
        "color": COLOR_METAL[activo],
        "sub": ("Volatilidad anualizada que el GARCH espera DESDE LA ÚLTIMA SESIÓN, para cada "
                "horizonte. Es una estimación viva: cambia cada día con los datos nuevos."),
        "fecha": fechas[-1].strftime("%Y-%m-%d"),
        "actual": vol_1d,
        "largo_plazo": round(vol_lr, 1),
        "regimen": regimen,
        "unidad": "%",
        "puntos": puntos,
        "nota": ("Las bandas reflejan cuánto se ha desviado históricamente la volatilidad real de la "
                 "prevista a cada plazo (percentiles 5–95). A partir de ~1 año la previsión es ya, en "
                 "esencia, la volatilidad media de largo plazo: el GARCH no aporta más allá."),
    }


def _horizonte_garch(HZ_g, HZ_n, alpha_beta):
    """Mejora del error de previsión frente a la media sencilla, por horizonte (1d..3 meses)."""
    puntos = []
    for hh in HORIZONTES_G:
        qg, qn = np.array(HZ_g[hh]), np.array(HZ_n[hh])
        if len(qg) < 50 or qn.mean() == 0:
            continue
        b = es.boot_mejora(qn, qg, bloque=max(21, 2 * hh))     # bloque mayor que la ventana solapada
        if b:
            puntos.append({"h": hh, **es.punto(LABEL_H[hh], b)})
    if not puntos:
        return None
    return {
        "titulo": "Habilidad del GARCH según el horizonte",
        "sub": ("Cuánto se equivoca menos que la media sencilla al prever la volatilidad MEDIA de los "
                "próximos días, a cada plazo."),
        "unidad": "%",
        "puntos": puntos,
        "nota": (f"La media sencilla supone que todo seguirá como está. El GARCH cuenta con que la volatilidad vuelve "
                 f"poco a poco a su nivel de siempre (persistencia {alpha_beta:.2f}), y por eso su ventaja, si la hay, "
                 "aparece en los plazos largos."),
    }


def panel_metales(resultados):
    """Construye el experimento 'panel' conjunto a partir de los GARCH individuales.

    `resultados` es {activo: dict_resultado}. Reutiliza la previsión (estructura de
    plazos) y la curva de volatilidad realizada de cada metal: no recalcula nada.
    """
    metales = []
    for activo in METALES:
        ex = resultados.get(activo)
        if not ex or ex.get("sin_datos"):
            continue
        prev = ex.get("prevision") or {}
        pts = prev.get("puntos", [])
        # serie histórica (submuestreada a ~220 puntos para que el conjunto no pese)
        hist = ex.get("curva2", {}).get("datos", [])
        paso = max(1, len(hist) // 220)
        hist_ds = hist[::paso]
        metales.append({
            "nombre": NOMBRE_METAL[activo].capitalize(),
            "metal": activo,
            "color": COLOR_METAL[activo],
            "aporta": (ex.get("significancia") or {}).get("p_valor", 1.0) <= 0.10 and ex["headline"]["valor"] > 0,
            "actual": prev.get("actual"),
            "largo_plazo": prev.get("largo_plazo"),
            "prev": [{"etiqueta": p["etiqueta"], "vol": p["vol"]} for p in pts],
            "hist": hist_ds,
        })
    if len(metales) < 2:
        return None
    # etiquetas de plazo comunes (del primero que tenga previsión)
    etiquetas = next((["", *[p["etiqueta"] for p in m["prev"]]][1:] for m in metales if m["prev"]), [])
    return {
        "id": "panel_metales",
        "etiqueta": "Panel de volatilidad de metales",
        "tipo": "Volatilidad · GARCH(1,1) · comparativa de metales",
        "modelo": "garch_1_1",
        "panel": True,
        "metales": metales,
        "plazos": etiquetas,
        "prev_titulo": "Previsión actual de volatilidad por metal",
        "prev_sub": ("Estructura de plazos que el GARCH espera hoy para cada metal (1 día → 1 año). "
                     "La pendiente dice el régimen: si baja, el metal está movido y se espera calma; "
                     "si sube, está tranquilo y se espera repunte."),
        "hist_titulo": "Volatilidad realizada por metal (anualizada, 21 días)",
        "hist_sub": ("La volatilidad que de verdad ocurrió en cada metal a lo largo del tiempo. "
                     "Permite comparar quién es estructuralmente más nervioso."),
        "unidad": "%",
        "nota": ("Industriales (cobre, paladio) suelen ser más volátiles que los refugios (oro). "
                 "El paladio, por su mercado pequeño y concentrado, es de los más extremos. "
                 "No es recomendación de inversión."),
    }
