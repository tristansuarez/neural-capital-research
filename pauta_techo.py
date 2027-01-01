"""
pauta_techo.py — Método de techo con pauta plana (estrategia de un especulador).
===============================================================================
Estrategia concreta propuesta públicamente, implementada literalmente y testeada.
Busca CORTOS contra tendencia alcista cuando se cumplen TODAS estas condiciones:

  1. Tendencia alcista ACELERADA: dos directrices alcistas, la segunda con más
     pendiente que la primera (los retrocesos se quedan por encima de la original).
  2. FIGURA DE TECHO: dos máximos crecientes y perforación del mínimo del valle
     entre ellos.
  3. RUPTURA de la directriz alcista. (No se comprueba aparte: perforar el valle que hay
     entre dos máximos crecientes ya la implica.)
  4. RESISTENCIA RELEVANTE previa superada antes del giro (máximos históricos de
     la ventana anterior).
  5. PAUTA PLANA ABC en el último tramo bajista, con entrada al tocar la zona de
     medias de 20-50 y girarse a la baja.

Se mide el retorno del CORTO (positivo = el precio baja, la estrategia acierta),
como exceso sobre la tasa base del propio valor.

AVISO METODOLÓGICO CENTRAL: cinco condiciones encadenadas reducen los eventos
drásticamente. Por eso se cuenta cuántos sobreviven a CADA capa: si al final
quedan pocos, el resultado no es evaluable y así se declara. Una estrategia muy
específica siempre «parece» funcionar porque solo se ven los casos que encajan.
NO es asesoramiento financiero.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import estadistica as es

HZ = [5, 10, 21, 42]
LAB = {5: "1 sem", 10: "2 sem", 21: "1 mes", 42: "2 meses"}
N_TICKERS = 120
ANOS = 15
MIN_EVENTOS = 30          # por debajo de esto, se declara no evaluable


def _panel(sintetico=False):
    if sintetico:
        rng = np.random.default_rng(103)
        n, k = 2600, 40
        idx = pd.bdate_range("2015-01-01", periods=n)
        return pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.014, (n, k)), axis=0)),
                            index=idx, columns=[f"SYN{i}" for i in range(k)])
    import datetime as dt
    import yfinance as yf
    import escaner_senales_telegram as esc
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
                if len(s) > 600:
                    cierres[tk] = s
            except Exception:
                continue
    return pd.DataFrame(cierres).ffill() if len(cierres) >= 20 else None


def _pivotes(c, k=5):
    n = len(c)
    ph = [i for i in range(k, n - k) if c[i] == max(c[i - k:i + k + 1])]
    pl = [i for i in range(k, n - k) if c[i] == min(c[i - k:i + k + 1])]
    return ph, pl


def detectar_pauta(c, contadores):
    """Aplica las cinco condiciones por capas, contando supervivientes en cada una.

    CAUSAL: el segundo máximo solo se conoce K velas después, y la pauta ABC se busca vela a
    vela con los giros ya confirmados. (Antes se miraban los 40 días siguientes a la ruptura
    para elegir el último rebote, y se entraba en él: eso exigía conocer el futuro.)"""
    n = len(c)
    if n < 200:
        return []
    K, K2 = 5, 2
    ph, _pl = _pivotes(c, K)
    m20 = pd.Series(c).rolling(20).mean().values
    m50 = pd.Series(c).rolling(50).mean().values
    eventos = []

    # CAPA 1+2: dos máximos crecientes + perforación del valle (figura de techo)
    for a, b in zip(ph, ph[1:]):
        if not (10 <= b - a <= 90) or c[b] <= c[a]:
            continue
        valle = float(np.min(c[a:b + 1]))
        rot = None
        for j in range(b + 1, min(b + 60, n)):
            if c[j] < valle:
                rot = j
                break
        if rot is None or rot < b + K:        # rompe antes de que el máximo esté confirmado
            continue
        contadores["1_techo"] += 1

        # CAPA 3: tendencia alcista previa acelerada (pendiente creciente)
        ini = max(0, a - 150)
        if b - ini < 60:
            continue
        mitad = ini + (a - ini) // 2
        p1 = (c[mitad] - c[ini]) / max(1, mitad - ini)
        p2 = (c[a] - c[mitad]) / max(1, a - mitad)
        if not (p1 > 0 and p2 > p1):
            continue
        contadores["2_acelerada"] += 1

        # CAPA 4: resistencia relevante previa superada antes del giro
        prev = c[max(0, ini - 250):ini]
        if len(prev) < 100 or c[b] <= float(np.max(prev)):
            continue
        contadores["3_resistencia"] += 1

        # CAPA 5: pauta plana ABC tras la ruptura (rebote, caída, rebote) y, con los giros ya
        # confirmados, entrada cuando el precio toca la zona de medias de 20-50 y se gira
        altos = bajos = 0
        ultimo = pauta = entrada = None
        for j in range(rot + 2 * K2, min(rot + 40, n)):
            i = j - K2                                     # giro que se confirma en la vela j
            if i - K2 >= rot:
                v = c[i - K2:j + 1]
                if c[i] == v.max():
                    altos, ultimo = altos + 1, i
                elif c[i] == v.min():
                    bajos += 1
            if altos < 2 or bajos < 1:
                continue
            if pauta is None:
                pauta = j
                contadores["4_pauta_plana"] += 1
            if j - ultimo > 15 or not (np.isfinite(m20[j - 1]) and np.isfinite(m50[j - 1])):
                continue
            alta, baja = max(m20[j - 1], m50[j - 1]) * 1.01, min(m20[j - 1], m50[j - 1]) * 0.99
            if baja <= c[j - 1] <= alta and c[j] < c[j - 1]:
                entrada = j
                break
        if entrada is None:
            continue
        contadores["5_entrada"] += 1
        eventos.append(entrada)
    return eventos


def backtest_pauta(sintetico=False):
    px = _panel(sintetico)
    if px is None:
        return None
    contadores = {"1_techo": 0, "2_acelerada": 0, "3_resistencia": 0,
                  "4_pauta_plana": 0, "5_entrada": 0}
    est = es.EstudioEventos(HZ, min_eventos=20)
    tickers = 0
    for tk in px.columns:
        serie = px[tk].dropna()
        if len(serie) < 300:
            continue
        tickers += 1
        # CORTO: gana si el precio baja -> dirección -1. Una entrada por vela.
        ent = sorted(set(detectar_pauta(serie.values, contadores)))
        est.añade(tk, es.dias_ordinales(serie.index), serie.values, {"corto": [(i, -1) for i in ent]})

    n_final = contadores["5_entrada"]
    filas_capas = "".join(
        f"<tr><td>{k.split('_', 1)[1].replace('_', ' ').capitalize()}</td>"
        f"<td class='mono'>{v}</td></tr>" for k, v in contadores.items())
    tabla_capas = ("<b>Eventos que sobreviven a cada condición</b> (cinco filtros encadenados):"
                   "<div class='ops-scroll'><table class='ops'><thead><tr><th>Condición</th>"
                   f"<th>Casos</th></tr></thead><tbody>{filas_capas}</tbody></table></div>")

    if n_final < MIN_EVENTOS:
        return {
            "id": "pauta_techo",
            "etiqueta": "Método de techo con pauta plana",
            "tipo": f"{tickers} valores · {ANOS} años · NO EVALUABLE (muestra insuficiente)",
            "modelo": "pauta",
            "sin_datos": True,
            "intro": (f"La estrategia exige cinco condiciones simultáneas. Tras aplicarlas todas "
                      f"quedan solo <b>{n_final} casos</b> en {ANOS} años y {tickers} valores, por "
                      f"debajo del mínimo de {MIN_EVENTOS} para decir nada con fundamento."),
            "nota": (tabla_capas +
                     "<br><b>Este es el hallazgo, y es importante:</b> una estrategia con cinco "
                     "condiciones encadenadas casi nunca se dispara. Con tan pocos casos, cualquier "
                     "resultado —bueno o malo— es indistinguible del azar, y quien la promociona "
                     "puede enseñar siempre los aciertos porque son contables con los dedos. "
                     "No es que la estrategia sea mala: es que <b>no es verificable</b>, que a "
                     "efectos científicos es peor. No es recomendación de inversión."),
        }

    res = est.mide()
    puntos = [es.punto(LAB[h], res[("corto", h)]) for h in HZ if res.get(("corto", h))]
    if not puntos:
        return None
    figs = [{"tipo": "pauta_techo", "nombre": "Corto tras pauta de techo", "color": "#d2566a",
             "n_eventos": est.n_eventos("corto"), "puntos": puntos}]
    n_celdas, favor, contra = es.cerrar_lote(figs)

    return {
        "id": "pauta_techo",
        "etiqueta": "Método de techo con pauta plana",
        "tipo": f"{tickers} valores · {ANOS} años · {n_final} señales · cortos contra tendencia",
        "modelo": "pauta",
        "figuras_panel": True,
        "intro": ("Estrategia concreta de un especulador público, implementada literalmente: "
                  "tendencia alcista acelerada, figura de techo con perforación del valle, ruptura "
                  "de directriz, resistencia relevante previa y pauta plana ABC con entrada en la "
                  "zona de medias 20-50. Se abre CORTO: «ventaja» positiva = el precio baja después, "
                  "es decir, la estrategia acierta."),
        "figuras": figs,
        "n_celdas": n_celdas,
        "n_fdr": favor + contra,
        "n_favor": favor,
        "nota_fdr": (f"Se evalúan {n_celdas} horizontes con corrección Benjamini-Hochberg (FDR 10%): "
                     f"<b>{favor}</b> sobreviven a favor del método y <b>{contra}</b> en contra. La "
                     f"estrategia opera CONTRA la tendencia, que es estadísticamente lo más difícil."),
        "nota": (tabla_capas +
                 "<br>Ojo al embudo: cada condición añadida reduce los casos. Una estrategia muy "
                 "específica parece infalible porque solo se ven los casos que encajaron, y rara vez "
                 "hay muestra suficiente para probarlo. Aquí se cuenta el embudo entero. "
                 "No es recomendación de inversión."),
    }
