"""
ml_forward.py — Machine learning (gradient boosting) con walk-forward estricto.
==============================================================================
PROTOCOLO FIJADO DE ANTEMANO (antes de mirar ningún resultado):

  - Modelo   : HistGradientBoosting sobre features de precio estándar.
  - Features : momentum 21/63/126/252d, volatilidad 21/63d, distancia a máximo de
               252d, RSI(14), retorno 5d. Todas causales (solo pasado).
  - Objetivo : retorno relativo del valor frente a la media de la sección cruzada
               en los siguientes 21 días.
  - Validación: WALK-FORWARD estricto. Entrena con datos hasta el día t, predice
               t+1..t+21, refit cada 21 días. Nunca ve el futuro.
  - Cartera  : largo del quintil superior de la predicción, equiponderado.
  - Métrica  : retorno NETO de costes (COST_BPS por rotación) frente a comprar y
               mantener el mismo universo, y bootstrap sobre periodos.
  - Veredicto: se acepta el resultado, gane o pierda. UNA configuración, no cien.

Motivo del protocolo: probar muchas configuraciones y quedarse con la mejor
produce ganadores falsos por azar (multiple testing). Aquí se fija una sola.

CORRECCIONES DE ENERO DE 2027: el protocolo no cambia. Un árbol solo es inestable: con los
mismos precios alterados en una millonésima, el exceso por periodo pasaba de 0,17 a 0,30, y de
un día para otro bailaba entre 0,30 y 0,46. Ahora se promedian cinco, cada uno con una de cada
diez fechas, y con esas alteraciones se queda entre 0,39 y 0,42. Además, se entrenaba dos
veces lo mismo (una para la rentabilidad y otra para el IC); el efectivo del filtro de
régimen rendía 0; y se afirmaba que el sesgo de supervivencia no infla el IC, cosa que
es falsa: que falten las empresas que se hundieron favorece a quien compra castigadas.
NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

H = 21          # horizonte de predicción (días)
REFIT = 21      # refit del modelo cada N días
MIN_TRAIN = 756 # ~3 años mínimos de entrenamiento antes de predecir
COMITE, SALTO = 5, 10   # cinco modelos promediados, cada uno con una de cada diez fechas
COST_BPS = 2.0  # coste por rotación (ida) en puntos básicos
N_TICKERS = 80
ANOS = 30       # máximo con sentido: incluye 2000-2002, 2008, 2020, 2022.
                # Antes de ~1995 la composición del índice y la calidad del dato
                # cambian tanto que la comparación deja de ser limpia.


def _features(px: pd.DataFrame) -> dict:
    """Features causales por fecha x ticker (solo información pasada).
    Tres familias: (a) del propio valor, (b) relativas al mercado y (c) de estado
    del mercado. Las (b) y (c) son información que el modelo antes NO tenía."""
    logp = np.log(px)
    f = {}
    # --- (a) propias del valor ---
    for w in (21, 63, 126, 252):
        f[f"mom{w}"] = logp.diff(w)
    ret1 = logp.diff(1)
    for w in (21, 63):
        f[f"vol{w}"] = ret1.rolling(w).std()
    f["dist_max252"] = px / px.rolling(252).max() - 1.0
    f["ret5"] = logp.diff(5)
    d = px.diff()
    up = d.clip(lower=0).rolling(14).mean()
    dn = (-d.clip(upper=0)).rolling(14).mean()
    f["rsi14"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))

    # --- (b) relativas a la sección cruzada (¿destaca frente a sus pares?) ---
    for w in (21, 126, 252):
        m = f[f"mom{w}"]
        f[f"mom{w}_rel"] = m.sub(m.mean(axis=1), axis=0)          # exceso sobre la media
        f[f"mom{w}_rank"] = m.rank(axis=1, pct=True)              # percentil transversal
    f["vol21_rank"] = f["vol21"].rank(axis=1, pct=True)
    f["reversion_1m"] = -f["mom21_rel"]                            # los rezagados rebotan

    # --- (c) estado del mercado (mismo valor para todos, define el régimen) ---
    idx = px.mean(axis=1)
    ridx = np.log(idx).diff(1)
    mercado = {
        "mkt_mom126": np.log(idx).diff(126),
        "mkt_vol21": ridx.rolling(21).std(),
        "mkt_vol_ratio": ridx.rolling(21).std() / ridx.rolling(126).std(),
        "mkt_dist_max": idx / idx.rolling(252).max() - 1.0,
        "dispersion": px.pct_change().rolling(21).std().std(axis=1),   # dispersión entre valores
    }
    for k, s in mercado.items():
        f[k] = pd.DataFrame(np.repeat(s.values[:, None], px.shape[1], axis=1),
                            index=px.index, columns=px.columns)
    # interacción: momentum del valor x régimen del mercado
    f["mom126_x_regimen"] = f["mom126"] * np.sign(f["mkt_mom126"])
    return f


def _panel(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(4)
        n, k = 1800, 40
        idx = pd.bdate_range("2016-01-01", periods=n)
        cols = [f"SYN{i}" for i in range(k)]
        r = rng.normal(0.0003, 0.015, (n, k))
        return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=cols)
    import datetime as dt
    import yfinance as yf
    import escaner as esc
    inicio = (dt.date.today() - dt.timedelta(days=int(ANOS * 365.25))).isoformat()
    tickers = esc.obtener_sp500()[:N_TICKERS]
    cierres = {}
    for j in range(0, len(tickers), 40):
        chunk = tickers[j:j + 40]
        try:
            df = yf.download(chunk, start=inicio, auto_adjust=True, progress=False,
                             group_by="ticker", threads=True)
        except Exception:
            continue
        for tk in chunk:
            try:
                s = df[tk]["Close"].dropna()
                if len(s) > 800:
                    cierres[tk] = s
            except Exception:
                continue
    if len(cierres) < 30:
        return None
    # Requerir historia completa desde el inicio deja SOLO supervivientes: las que
    # existían hace ANOS años y siguen HOY en el índice. Es un sesgo grave que infla
    # el resultado. Se mide y se reporta (ver _aviso_supervivencia).
    return pd.DataFrame(cierres).dropna(how="all").ffill().dropna(axis=1)


def _boot(x):
    """(media, IC90, p) por bloques; periodos de 21 días que no se solapan."""
    r = es.boot_media(x, minimo=20)
    if r is None:
        return float("nan"), [None, None], 1.0
    return r["m"], r["ic"], r["p"]


def _num(v, f="+.2f", suf=""):
    return "—" if v is None or not np.isfinite(v) else f"{v:{f}}{suf}"


def _capacidad(pr, rl, t, ic_lista, top_bot, aciertos_par):
    """¿Ordena bien? IC de rangos, quintil alto menos bajo y acierto por pares, en un periodo."""
    v = np.isfinite(pr) & np.isfinite(rl)
    pr, rl = pr[v], rl[v]
    if len(pr) < 20:
        return
    rp, rr = pd.Series(pr).rank().values, pd.Series(rl).rank().values
    if np.std(rp) > 0 and np.std(rr) > 0:
        ic_lista.append(float(np.corrcoef(rp, rr)[0, 1]))
    alto, bajo = rl[pr >= np.quantile(pr, 0.8)], rl[pr <= np.quantile(pr, 0.2)]
    if len(alto) >= 3 and len(bajo) >= 3:
        top_bot.append(float(np.mean(alto) - np.mean(bajo)) * 100)
    i, j = np.triu_indices(len(pr), 1)                    # todos los pares, no una muestra al azar
    dp, dr = pr[i] - pr[j], rl[i] - rl[j]
    m = (dp != 0) & (dr != 0)
    if m.sum() > 20:
        aciertos_par.append(float(np.mean(np.sign(dp[m]) == np.sign(dr[m])) * 100))


def evaluar_ml(sintetico=False):
    from sklearn.ensemble import HistGradientBoostingRegressor

    px = _panel(sintetico)
    if px is None or px.shape[1] < 20 or len(px) < MIN_TRAIN + 200:
        return None
    feats = _features(px)
    nombres = list(feats.keys())
    fechas = px.index
    tickers = list(px.columns)
    n, k = len(fechas), len(tickers)

    fwd = px.shift(-H) / px - 1.0                       # retorno futuro a H
    fwd_rel = fwd.sub(fwd.mean(axis=1), axis=0)         # relativo a la sección cruzada

    F = np.stack([feats[c].values for c in nombres], axis=2)   # (n, k, p)
    Y = fwd_rel.values

    modelo = None
    ret_ml, ret_bh, ret_mom, regimen, fechas_op = [], [], [], [], []
    ic_lista, top_bot, aciertos_par = [], [], []
    # Régimen causal: media del universo por encima de su media de 200 sesiones
    idx_eq = px.mean(axis=1)
    alcista = (idx_eq > idx_eq.rolling(200).mean()).values
    mom252 = feats["mom252"].values
    t = MIN_TRAIN
    while t < n - H:
        if modelo is None or (t - MIN_TRAIN) % REFIT == 0:
            # entrenamiento: solo datos cuyo objetivo ya se conocía en t. Cada árbitro del comité ve
            # una de cada SALTO fechas, contadas hacia atrás: reparten la historia sin repetirla.
            lim, comite = t - H, []
            for m0 in range(COMITE):
                dias = np.arange(lim - 1 - m0 * SALTO // COMITE, -1, -SALTO)[::-1]
                Xtr, ytr = F[dias].reshape(-1, len(nombres)), Y[dias].reshape(-1)
                m = np.isfinite(ytr) & np.isfinite(Xtr).all(axis=1)
                if m.sum() >= 5000 // SALTO:
                    comite.append(HistGradientBoostingRegressor(
                        max_depth=3, max_iter=120, learning_rate=0.05, min_samples_leaf=200 // (SALTO // COMITE),
                        l2_regularization=1.0, random_state=0).fit(Xtr[m], ytr[m]))
            if len(comite) < COMITE:
                t += REFIT; continue
            modelo = comite

        Xt = F[t]
        ok = np.isfinite(Xt).all(axis=1)
        if ok.sum() >= 20:
            pred = np.full(k, np.nan)
            pred[ok] = np.mean([c.predict(Xt[ok]) for c in modelo], axis=0)
            umbral = np.nanquantile(pred, 0.80)
            sel = np.where(np.isfinite(pred) & (pred >= umbral))[0]
            if len(sel) >= 3 and t + H < n:
                r_sel = (px.values[t + H, sel] / px.values[t, sel] - 1.0)
                r_all = (px.values[t + H, ok] / px.values[t, ok] - 1.0)
                coste = 2 * COST_BPS / 10000.0            # entrada + salida
                _capacidad(pred[ok], r_all, t, ic_lista, top_bot, aciertos_par)
                ret_ml.append(float(np.nanmean(r_sel)) - coste)
                ret_bh.append(float(np.nanmean(r_all)))
                # benchmark: momentum simple a 12 meses, mismas reglas
                mm = np.where(ok, mom252[t], np.nan)
                if np.isfinite(mm).sum() >= 20:
                    u2 = np.nanquantile(mm, 0.80)
                    s2 = np.where(np.isfinite(mm) & (mm >= u2))[0]
                    r_mom = float(np.nanmean(px.values[t + H, s2] / px.values[t, s2] - 1.0)) - coste \
                        if len(s2) >= 3 else np.nan
                else:
                    r_mom = np.nan
                ret_mom.append(r_mom)
                regimen.append(bool(alcista[t]))
                fechas_op.append(fechas[t].strftime("%Y-%m-%d"))
        t += H                                            # operaciones no solapadas

    if len(ret_ml) < 20:
        return None
    ml = np.array(ret_ml); bh = np.array(ret_bh)
    mom = np.array(ret_mom, dtype=float); reg = np.array(regimen)
    exceso = (ml - bh) * 100.0
    m_ex, ic_ex, p_ex = _boot(exceso)
    acierto = float(np.mean(ml > bh) * 100)
    cagr_ml = float((np.prod(1 + ml) ** (252 / (H * len(ml))) - 1) * 100)
    cagr_bh = float((np.prod(1 + bh) ** (252 / (H * len(bh))) - 1) * 100)

    # --- TORTURAS ---
    # 1) quitar los 5 mejores periodos
    orden = np.argsort(exceso)[::-1]
    keep = np.ones(len(exceso), bool); keep[orden[:5]] = False
    m_t5, ic_t5, p_t5 = _boot(exceso[keep])
    # 2) por régimen (causal: índice sobre/bajo su media de 200 sesiones)
    m_al, _i, p_al = _boot(exceso[reg]) if reg.sum() >= 20 else (float('nan'), None, 1.0)
    m_ba, _i2, p_ba = _boot(exceso[~reg]) if (~reg).sum() >= 20 else (float('nan'), None, 1.0)
    # 3) ¿bate el ML al momentum simple con las mismas reglas?
    okm = np.isfinite(mom)
    if okm.sum() >= 20:
        ex_mom = (mom[okm] - bh[okm]) * 100.0
        m_mm, _i3, p_mm = _boot(ex_mom)
        dif = (ml[okm] - mom[okm]) * 100.0
        m_df, ic_df, p_df = _boot(dif)
    else:
        m_mm = p_mm = m_df = p_df = float('nan'); ic_df = None

    tort = (
        "<br><br><b>Pruebas de robustez (un artefacto no las supera):</b>"
        f"<br>• <b>Sin los 5 mejores periodos</b>: exceso {m_t5:+.2f}%/periodo (p={p_t5}) — "
        f"si aquí desaparece, la ventaja eran cuatro golpes de suerte."
        f"<br>• <b>Por régimen</b>: mercado alcista {_num(m_al)}% (p={p_al}, n={int(reg.sum())}) · "
        f"bajista/lateral {_num(m_ba)}% (p={p_ba}, n={int((~reg).sum())}) — si solo gana en alcista, "
        f"es beta disfrazada de alfa."
        f"<br>• <b>Vs momentum simple</b> (ranking por retorno a 12 meses, mismas reglas): el momentum "
        f"da {_num(m_mm)}%/periodo sobre el índice; el ML le saca <b>{_num(m_df)}%</b> (p={p_df}) — si no le saca nada, "
        f"el ML solo redescubrió el momentum.")

    eq_ml = np.cumprod(1 + ml); eq_bh = np.cumprod(1 + bh)
    curva = [{"fecha": f, "valor": round(float(v), 4)} for f, v in zip(fechas_op, eq_ml)]
    curva2 = [{"fecha": f, "valor": round(float(v), 4)} for f, v in zip(fechas_op, eq_bh)]

    # --- ¿Se comporta igual en todos los regímenes? Desglose honesto ---
    fechas_arr = np.array(fechas_op)
    decadas = {}
    for i, f in enumerate(fechas_arr):
        d = f[:3] + "0s"
        decadas.setdefault(d, []).append(i)
    filas_dec = []
    for d in sorted(decadas):
        idx = np.array(decadas[d])
        if len(idx) < 8:
            continue
        ex = exceso[idx]
        m = float(np.mean(ex))
        ganados = float(np.mean(ml[idx] > bh[idx]) * 100)
        mercado = float((np.prod(1 + bh[idx]) ** (252 / (H * len(idx))) - 1) * 100)
        filas_dec.append(
            f"<tr><td>{d}</td><td class='{'pos' if m > 0 else 'neg'}'>{m:+.2f}%</td>"
            f"<td class='est-obs'>{ganados:.0f}%</td>"
            f"<td class='{'pos' if mercado > 0 else 'neg'}'>{mercado:+.1f}%</td>"
            f"<td class='est-obs'>{len(idx)}</td></tr>")

    # por signo del mercado en cada periodo: ¿aporta cuando el mercado cae?
    sube = bh > 0
    filas_reg = []
    for etq, m_ in (("Mercado al alza", sube), ("Mercado a la baja", ~sube)):
        if m_.sum() < 5:
            continue
        ex = exceso[m_]
        mm, ic, pp = _boot(ex)
        filas_reg.append(
            f"<tr><td>{etq}</td><td class='{'pos' if mm > 0 else 'neg'}'>{mm:+.2f}%</td>"
            f"<td class='est-obs'>[{_num(ic[0])}, {_num(ic[1])}]</td>"
            f"<td class='{'pos' if pp <= 0.10 else 'est-obs'}'>{pp}</td>"
            f"<td class='est-obs'>{int(m_.sum())}</td></tr>")

    regimenes = ""
    if filas_dec:
        regimenes += ("<br><br><b>¿Se comporta igual en todas las épocas?</b> Si el modelo detectase "
                      "algo real, su ventaja no debería depender de la década."
                      "<div class='ops-scroll'><table class='ops'><thead><tr><th>Década</th>"
                      "<th>Exceso medio</th><th>Periodos ganados</th><th>Mercado</th><th>n</th>"
                      f"</tr></thead><tbody>{''.join(filas_dec)}</tbody></table></div>")
    if filas_reg:
        regimenes += ("<br><b>¿Y cuando el mercado cae?</b> La prueba de si sabe defenderse o solo "
                      "sabe subir con la marea."
                      "<div class='ops-scroll'><table class='ops'><thead><tr><th>Régimen</th>"
                      "<th>Exceso medio</th><th>IC 90%</th><th>p</th><th>n</th>"
                      f"</tr></thead><tbody>{''.join(filas_reg)}</tbody></table></div>")

    # ¿Cuánto sesgo de supervivencia arrastra este universo?
    pedidos = N_TICKERS
    usados = px.shape[1]
    grave = usados < 0.75 * pedidos
    aviso_sup = ""
    if grave:
        aviso_sup = (
            f"<div class='ch-sub' style='border-left:3px solid #d2566a;padding-left:12px;margin:14px 0'>"
            f"<b>Sesgo de supervivencia grave.</b> De {pedidos} valores pedidos, solo {usados} "
            f"tienen {ANOS} años de historia continua. Esas {usados} son, por definición, las que "
            f"existían hace {ANOS} años <b>y siguen hoy</b> en el índice: las que quebraron o fueron "
            f"expulsadas no están. Comprar «las que sobrevivieron» gana casi siempre, así que "
            f"<b>cualquier ventaja medida aquí está inflada y no debe tomarse como ventaja real</b>. "
            f"Con datos gratuitos no hay forma de reconstruir la composición histórica del índice. "
            f"<br><br>Además, en versiones anteriores de esta prueba la ventaja cambió de signo al "
            f"modificar la ventana temporal o el tamaño del universo (+0,59%, +0,17%, −0,05%; ahora "
            f"{_num(m_ex)}%). Una ventaja real no se comporta así.</div>")

    cap = ""
    if len(ic_lista) >= 24:
        ic_m, ic_ic, ic_p = _boot(ic_lista)
        tb_m, tb_ic, tb_p = _boot(top_bot)
        ap_m, ap_ic, ap_p = _boot(np.array(aciertos_par) - 50.0)
        sh_max = ic_m * np.sqrt(usados * 252 / H)
        veredicto_ic = (
            "<div class='ch-sub' style='margin-top:10px;border-left:3px solid "
            + ("#6ec08a" if ic_m >= 0.03 else "#d2566a") + ";padding-left:12px'>"
            + (f"<b>Supera el umbral.</b> IC = {ic_m:.3f} &ge; 0,03, el mínimo que se fijó de antemano como "
               f"explotable." if ic_m >= 0.03 else
               f"<b>No supera el umbral.</b> IC = {ic_m:.3f} &lt; 0,03, el mínimo que se fijó de antemano "
               f"como explotable. Aunque fuera distinto de cero, es demasiado pequeño para pagar su operativa.")
            + f" Cota optimista del Sharpe por la regla de Grinold (IC × raíz de las apuestas del año, "
              f"suponiéndolas independientes, que no lo son): {sh_max:.2f} antes de costes."
            + "</div>")

        cap = (
            "<br><br><b>Capacidad predictiva pura</b> (no mide cuánto gana, sino si ORDENA bien "
            "las acciones). Está menos contaminada por el sesgo de supervivencia que la rentabilidad, pero "
            "no libre de él: faltan justo las empresas que se hundieron."
            "<div class='ops-scroll'><table class='ops'><thead><tr><th>Métrica</th><th>Valor</th>"
            "<th>IC 90%</th><th>p</th><th>Qué significaría tener capacidad</th></tr></thead><tbody>"
            f"<tr><td>Coeficiente de información (IC)</td>"
            f"<td class='{'pos' if ic_m > 0 else 'neg'}'>{ic_m:+.3f}</td>"
            f"<td class='est-obs'>[{ic_ic[0]:.3f}, {ic_ic[1]:.3f}]</td>"
            f"<td class='{'pos' if ic_p <= 0.10 else 'est-obs'}'>{ic_p}</td>"
            f"<td class='est-obs'>&gt; 0,03 ya sería explotable; &gt; 0,05 es bueno</td></tr>"
            f"<tr><td>Quintil alto − quintil bajo</td>"
            f"<td class='{'pos' if tb_m > 0 else 'neg'}'>{tb_m:+.2f}%</td>"
            f"<td class='est-obs'>[{tb_ic[0]:.2f}, {tb_ic[1]:.2f}]</td>"
            f"<td class='{'pos' if tb_p <= 0.10 else 'est-obs'}'>{tb_p}</td>"
            f"<td class='est-obs'>positivo y significativo</td></tr>"
            f"<tr><td>Acierto ordenando pares (sobre 50%)</td>"
            f"<td class='{'pos' if ap_m > 0 else 'neg'}'>{ap_m:+.2f} pts</td>"
            f"<td class='est-obs'>[{ap_ic[0]:.2f}, {ap_ic[1]:.2f}]</td>"
            f"<td class='{'pos' if ap_p <= 0.10 else 'est-obs'}'>{ap_p}</td>"
            f"<td class='est-obs'>&gt; +2 pts sobre el 50% del azar</td></tr>"
            "</tbody></table></div>"
            "<div class='ch-sub' style='margin-top:8px'>Si estas tres métricas rondan cero, el modelo "
            "no distingue una acción de otra: su rentabilidad viene de estar invertido, no de elegir.</div>" + veredicto_ic)

    # Variante causal: operar solo cuando el régimen es alcista (info conocida ese día)
    rf21 = es.rf_diario(pd.DatetimeIndex(fechas_op), sintetico).values * H
    ml_filtrado = np.where(reg, ml, rf21)    # fuera del mercado el efectivo cobra el tipo corto
    cagr_fil = float((np.prod(1 + ml_filtrado) ** (252 / (H * len(ml_filtrado))) - 1) * 100)

    return {
        "id": "ml_forward",
        "etiqueta": "Machine learning (walk-forward)",
        "tipo": f"Gradient boosting · {px.shape[1]} valores · {len(ml)} periodos no solapados · neto de costes",
        "modelo": "ml",
        "curva_nombre": "Machine learning",
        "alerta": "supervivencia" if grave else None,
        "color": "#b48ad6",
        "headline": {"valor": round(m_ex, 2),
                     "etiqueta": "Exceso por periodo de 21 días frente a comprar y mantener el mismo universo",
                     "sufijo": "%", "decimales": 2},
        "significancia": {"p_valor": p_ex, "ic90": ic_ex,
                          "etiqueta": "exceso sobre comprar y mantener (%/periodo)"},
        "cards": [
            {"k": "Rentab. anual (CAGR) ML", "v": f"{cagr_ml:.1f}%", "tono": ""},
            {"k": "Rentab. anual (CAGR) comprar y mantener", "v": f"{cagr_bh:.1f}%", "tono": ""},
            {"k": "Periodos que baten al índice", "v": f"{acierto:.1f}%", "tono": ""},
            {"k": "CAGR ML solo en régimen alcista (filtro causal)", "v": f"{cagr_fil:.1f}%", "tono": ""},
            {"k": "Periodos evaluados", "v": str(len(ml)), "tono": ""},
            {"k": "Coste aplicado", "v": f"{COST_BPS:.0f} pb por operación", "tono": ""},
        ],
        "diagnostico": {},
        "curva": curva,
        "curva2": {"nombre": "Comprar y mantener el universo", "datos": curva2},
        "curva_color": "#b48ad6",
        "curva_unidad": "×",
        "curva_base": 1.0,
        "curva_titulo": "Capital acumulado: ML walk-forward vs comprar y mantener",
        "curva_sub": ("Protocolo fijado de antemano: una sola configuración, entrenamiento solo con el "
                      "pasado, reajuste periódico, operaciones no solapadas y costes aplicados. Si la línea "
                      "de color no supera a la gris, el ML no aporta sobre comprar y mantener."),
        "nota": (aviso_sup + cap + "Entrenamiento que avanza en el tiempo, sin mirar al futuro y con una única "
                 "configuración prefijada (probar muchas y quedarse con la mejor fabrica ganadores "
                 "falsos). Es la media de cinco modelos entrenados con fechas distintas: uno solo cambiaba de resultado "
                 "con alteraciones inapreciables de los precios. No es recomendación de inversión."
                 + regimenes + tort),
    }
