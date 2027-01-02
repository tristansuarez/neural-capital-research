"""
Orquestador del laboratorio.

Corre cada experimento y vuelca todo a resultados.json, que es lo que lee la web.
Un experimento que falla no tumba a los demas, pero tampoco se calla: queda anotado en
`salud`, sale en la web y pone la ejecucion en rojo (ver salud.py).

Al final se aplica una correccion por pruebas multiples a TODO el laboratorio a la vez
(`global`). Para figurar en «Que queda en pie» hay que superar las dos: la del lote y la
global. Con una sola no basta: los aciertos claros de un lote (la volatilidad) abaratarian
el liston de los demas.

Uso:
    python run_lab.py              # datos reales (Yahoo/Stooq)
    python run_lab.py --sintetico  # datos sinteticos, para probar sin red
"""

from __future__ import annotations
import datetime as dt
import json
import math
import sys
import time
import traceback

import config
import data
import estadistica as es
import koncorde_forward
import garch_forward
import horizonte
import figuras
import implied_vol
import sentimiento
import ml_forward
import hipotesis
import pares_sectores
import hipotesis2
import momentum_tsm
import macro_rotacion
import combinaciones
import cartera
import volobjetivo
import volobjetivo2
import primas
import mineras
import forward_mineras
import pauta_techo
import forward_carteras
from validation import evaluate
from models import BuyAndHold, GoldSilverPairs, PairsModel


def _limpiar_json(o):
    """NaN/Infinity son validos para Python pero NO son JSON estandar: el navegador rechaza el
    archivo entero y la web se queda en blanco. Se sustituyen por None."""
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if isinstance(o, dict):
        return {k: _limpiar_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_limpiar_json(v) for v in o]
    if hasattr(o, "item"):                      # escalares de numpy
        return _limpiar_json(o.item())
    return o


PARES = [
    ("par_oro_plata", "Oro-Plata (par cointegrado)", ["oro", "plata"], GoldSilverPairs,
     "Reversión a la media / arbitraje estadístico"),
    ("par_platino_paladio", "Platino-Paladio (par cointegrado)", ["platino", "paladio"],
     lambda: PairsModel("platino", "paladio"), "Reversión a la media / arbitraje estadístico"),
    ("oro_bh", "Oro (comprar y mantener)", ["oro"], lambda: BuyAndHold("oro"), "Referencia"),
    ("plata_bh", "Plata (comprar y mantener)", ["plata"], lambda: BuyAndHold("plata"), "Referencia"),
]


def _par(ident, etiqueta, activos, modelo, tipo, sintetico):
    if sintetico:
        syn = data.cargar_sinteticos()
        panel = syn[activos] if set(activos) <= set(syn.columns) else \
            syn[["oro", "plata"]].set_axis(activos, axis=1)
    else:
        panel = data.cargar_panel(activos)
    e = evaluate(panel, modelo(), train_window=config.TRAIN_WINDOW, refit_every=config.REFIT_EVERY,
                 cost_bps=config.COST_BPS, sintetico=sintetico)
    e.update({"id": ident, "etiqueta": etiqueta, "tipo": tipo})
    if len(activos) == 2:
        a, b = activos
        hz = horizonte.horizonte_par(panel, a, b, f"par {a}-{b}")
        if hz:
            e["horizonte"] = hz
        porque = {"par_oro_plata": "Oro y plata comparten casi todos sus motores (tipos reales, dólar, demanda refugio)",
                  "par_platino_paladio": "Platino y paladio se sustituyen entre sí en los catalizadores"}[ident]
        e["intro"] = (f"{porque}, así que su ratio debería oscilar alrededor de una media. Cuando se estira, el modelo "
                      "compra el barato y vende el caro, pero solo mientras un test de cointegración confirme que la "
                      "relación existe.")
        activo = float((e.get("dias_activos") or 0) * 100)
        e["nota"] = (("En toda la muestra el test no ha confirmado la relación ni una sola vez: el modelo no ha llegado a "
                      "operar, y por eso todo sale a cero. Es la respuesta correcta cuando no hay relación que explotar. "
                      if activo == 0 else
                      f"El test solo ha dado permiso para operar el {activo:.0f}% de los días. ")
                     + "No es recomendación de inversión.")
    else:
        e["referencia"] = True
        e["horizonte_na"] = ("Comprar y mantener no tiene señal ni entrada: se está siempre invertido, así que no "
                             "hay un plazo que medir. Sirve de vara para las demás.")
    if ident == "par_oro_plata":
        e["operaciones"], e["op_cols"] = koncorde_forward.operaciones_plata()
    return e


def _koncorde(sintetico):
    e = koncorde_forward.evaluar_koncorde(sintetico=sintetico)
    hz = horizonte.horizonte_koncorde(sintetico=sintetico)
    if hz:
        e["horizonte"] = hz
    return e


def _garch(sintetico):
    res = {m: garch_forward.evaluar_garch(sintetico=sintetico, activo=m) for m in garch_forward.ACTIVOS}
    panel = garch_forward.panel_metales(res)
    return list(res.values()) + ([panel] if panel else [])


def tareas(graf):
    """(ids que debe producir, función) de cada experimento, en el orden del menú."""
    out = [([p[0]], lambda s, p=p: _par(*p, s)) for p in PARES]
    return out + [
        (["koncorde"], _koncorde),
        ([f"garch_{m}" for m in garch_forward.ACTIVOS] + ["panel_metales"], _garch),
        (["vol_implicita_sp500", "vol_implicita_oro"], lambda s: implied_vol.evaluar_todas(sintetico=s)),
        (["ml_forward"], lambda s: ml_forward.evaluar_ml(sintetico=s)),
        (["hipotesis_clasicas"], lambda s: hipotesis.backtest_hipotesis(sintetico=s)),
        (["pares_sectores"], lambda s: pares_sectores.evaluar_pares_sectores(sintetico=s)),
        (["hipotesis_nuevas"], lambda s: hipotesis2.backtest_hipotesis2(sintetico=s)),
        (["momentum_tsm"], lambda s: momentum_tsm.evaluar_tsm(sintetico=s)),
        (["macro_rotacion"], lambda s: macro_rotacion.evaluar_macro(sintetico=s)),
        (["combinaciones"], lambda s: combinaciones.evaluar_combinaciones(sintetico=s)),
        (["cartera"], lambda s: cartera.evaluar_cartera(sintetico=s)),
        (["vol_objetivo"], lambda s: volobjetivo.evaluar(sintetico=s)),
        (["vol_lote2"], lambda s: volobjetivo2.evaluar(sintetico=s)),
        (["primas_riesgo"], lambda s: primas.evaluar(sintetico=s)),
        (["mineras_macro"], lambda s: mineras.evaluar(sintetico=s)),
        (["forward_mineras"], lambda s: forward_mineras.evaluar_forward(sintetico=s)),
        (["forward_carteras"], lambda s: forward_carteras.evaluar_forward(sintetico=s)),
        (["pauta_techo"], lambda s: pauta_techo.backtest_pauta(sintetico=s)),
        (["sentimiento_vix"], lambda s: sentimiento.backtest_sentimiento(sintetico=s)),
        (["figuras_tecnicas"], lambda s: figuras.backtest_figuras(sintetico=s, graf=graf["diario"])),
        (["figuras_intradia"], lambda s: figuras.backtest_figuras(sintetico=s, intradia=True, graf=graf["intradia"])),
        (["figuras_mensual"], lambda s: figuras.backtest_figuras(sintetico=s, mensual=True, graf=graf["mensual"])),
    ]


def pruebas_de(e):
    """Todas las pruebas de hipótesis de un experimento:
    (dict donde marcar, nombre, medida, valor, p, alerta, supera la corrección de su lote)."""
    if e.get("referencia") or e.get("modelo") == "forward" or e.get("id") == "koncorde":
        return                                  # referencias y registros en vivo no son pruebas del lote
    for f in e.get("figuras") or []:
        for p in f["puntos"]:
            if p.get("p") is not None:
                yield p, f.get("nombre") or f["tipo"], p["etiqueta"], p["valor"], p["p"], f.get("alerta"), p.get("sig_fdr")
        c = f.get("comp")
        if c:
            yield c, f["nombre"], "Sharpe", c["dsh"], c["dsh_p"], f.get("alerta"), c["dsh_fdr"]
            yield c, f["nombre"], "caída máxima", c["ddd"], c["ddd_p"], f.get("alerta"), c["ddd_fdr"]
    puntos = (e.get("horizonte") or {}).get("puntos", [])
    for p in puntos:
        if p.get("p") is not None:
            yield p, e["etiqueta"], p["etiqueta"], p["valor"], p["p"], None, True
    s, h = e.get("significancia") or {}, e.get("headline") or {}
    if s.get("p_valor") is not None and h and not (puntos and e["id"].startswith("garch_")):
        # en los GARCH el titular es el mismo dato que su horizonte de 1 día: no se cuenta dos veces
        yield s, e.get("nombre_prueba") or e["etiqueta"], s.get("etiqueta", ""), h["valor"], s["p_valor"], \
            e.get("alerta"), True


def fdr_global(experimentos, q=0.10):
    """Benjamini-Hochberg sobre todas las pruebas del laboratorio. Marca `<medida>_global`."""
    todo = [(e, *x) for e in experimentos for x in pruebas_de(e)]
    mask = es.bh([x[5] for x in todo], q)
    lista = []
    for (e, d, nombre, medida, valor, p, alerta, lote), ok in zip(todo, mask):
        if not (ok and lote):
            continue
        d.setdefault("global", []).append(medida)
        lista.append({"id": e["id"], "experimento": e["etiqueta"], "nombre": nombre, "medida": medida,
                      "valor": valor, "p": p, "favor": bool(valor > 0), "alerta": alerta})
    lista.sort(key=lambda x: (not x["favor"], x["p"]))
    por_exp = {}
    for x in todo:
        por_exp[x[0]["id"]] = por_exp.get(x[0]["id"], 0) + 1
    return {"pruebas": len(todo), "por_experimento": por_exp, "q": q,
            "favor": sum(x["favor"] for x in lista), "contra": sum(not x["favor"] for x in lista),
            "supervivientes": lista}


def main(sintetico: bool = False):
    graf = {"diario": {}, "intradia": {}, "mensual": {}}
    salida, errores, esperados = [], [], []
    for ids, fn in tareas(graf):
        esperados += ids
        t0 = time.time()
        try:
            r = fn(sintetico)
        except Exception as err:
            traceback.print_exc()
            errores.append(f"{ids[0]}: {type(err).__name__}: {str(err)[:160]}")
            r = None
        r = [x for x in (r if isinstance(r, list) else [r]) if x]
        salida += r
        for x in r:
            h, s = x.get("headline") or {}, x.get("significancia") or {}
            print(f"{x['id']:22s} " + (f"{h.get('valor')}{h.get('sufijo', '')}  p={s.get('p_valor')}" if h else
                                       f"{x.get('n_celdas', '-')} pruebas · {x.get('n_favor', '-')} a favor"), flush=True)
        if not r:
            print(f"{ids[0]:22s} SIN RESULTADO", flush=True)
        print(f"{'':22s} {time.time() - t0:.0f} s", flush=True)

    ahora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open("graficos.json", "w", encoding="utf-8") as f:
        json.dump(_limpiar_json({"generado": ahora, **graf}), f, ensure_ascii=False, allow_nan=False)
    tengo = {x["id"] for x in salida}
    faltan = [] if sintetico else [i for i in esperados if i not in tengo]
    doc = {
        "generado": ahora,
        "sintetico": bool(sintetico),
        "aviso": (("DATOS SINTÉTICOS DE VERIFICACIÓN (no son reales). " if sintetico else "")
                  + "Laboratorio de experimentación de modelos. NO es recomendación de inversión. Un p-valor alto "
                  "significa que el resultado no se distingue del azar."),
        "global": fdr_global(salida),
        "salud": {"faltan": faltan, "errores": errores, "avisos": list(data.AVISOS)},
        "experimentos": salida,
    }
    with open("resultados.json", "w", encoding="utf-8") as f:
        json.dump(_limpiar_json(doc), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    g = doc["global"]
    print(f"\nresultados.json: {len(salida)} experimentos · {g['pruebas']} pruebas · FDR global: {g['favor']} a favor, "
          f"{g['contra']} en contra · faltan {faltan or 'ninguno'} · errores {errores or 'ninguno'}")


if __name__ == "__main__":
    main(sintetico="--sintetico" in sys.argv)
