#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
novedades.py — Lo único que escribe en el canal de Telegram.
============================================================
Silencio por defecto. Hasta enero de 2027 el canal recibía unos 75 mensajes al mes, casi todos
señales que el propio laboratorio demuestra que no anticipan nada. Ahora solo escribe si ocurre
una de estas tres cosas, con un mensaje al día como máximo (unos 15 al año):

  1. EMPIEZA EL MES: qué cambia en las carteras registradas y cómo van todas.
  2. SALTO DE VOLATILIDAD en el S&P 500 o en el oro, y su final. Es lo único que el laboratorio
     sabe prever. La regla está en implied_vol.alarma.
  3. CAMBIA LO DEMOSTRADO: una estrategia entra o sale de los resultados que superan toda la
     corrección estadística, y se mantiene así una semana.

Solo lee resultados.json y los registros; lo ya contado queda en novedades_estado.json.

    python novedades.py            ensayo: imprime lo que enviaría
    python novedades.py --enviar   lo publica y guarda el estado
NO es asesoramiento financiero.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import re

import avisos
from avisos import num

ESTADO = "novedades_estado.json"
DIAS_VEREDICTO = 7      # lo que debe durar un cambio antes de contarlo
DIAS_SALTO = 7          # un salto más viejo ya no es noticia
MESES_PARA_MEDIR = 24
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
ACTIVO = {"vol_implicita_sp500": ("el S&P 500", "al S&P 500", "el índice"),
          "vol_implicita_oro": ("el oro", "al oro", "el precio")}
PIE = f"{avisos.WEB}\nOperaciones ficticias de un laboratorio. No es recomendación de inversión."


def _dia(iso):
    return f"{int(iso[8:10])} de {MESES[int(iso[5:7]) - 1]}"


def _comas(texto):
    return re.sub(r"(\d)\.(\d)", r"\1,\2", texto)


# ------------------------------------------------------------ 1. el mes ----
def _por_mes(filas, clave):
    out = {}
    for r in filas:
        out.setdefault(r["mes"], {})[r[clave]] = r
    return out


def mensual(exps, carteras, mineras, hoy):
    """Resumen del mes, o None si el registro de este mes aún no está completo."""
    mes = hoy.strftime("%Y-%m")
    c, m = _por_mes(carteras, "estrategia"), _por_mes(mineras, "ticker")
    if mes not in c or (mes not in m and hoy.day < 5):
        return None
    previo = lambda d: d[max(x for x in d if x < mes)] if any(x < mes for x in d) else {}
    cambios, ca = [], previo(c)
    v1, v0 = (float(x["V1"]["exposicion"]) * 100 if "V1" in x else None for x in (c[mes], ca))
    if v1 is not None:
        antes = "" if v0 is None else f" (antes, {v0:.0f}%)" if abs(v1 - v0) >= 5 else ", casi igual que antes"
        cambios.append(f"Volatilidad objetivo: {v1:.0f}% en bolsa{antes}.")
    b1, b0 = (x["B3"]["posicion"].startswith("SPY") if "B3" in x else None for x in (c[mes], ca))
    if b1 is not None:
        cierre = MESES[hoy.month - 2]
        cambios.append("Defensivos + oro: " + (
            "sigue en bolsa." if b1 and b0 is not False else "sigue fuera de la bolsa." if not b1 and b0 is False else
            f"vuelve a la bolsa: el S&P 500 cerró {cierre} por encima de su media de 10 meses." if b1 else
            f"sale de la bolsa y pasa a eléctricas, consumo básico y oro. El S&P 500 cerró {cierre} por debajo de "
            "su media de 10 meses."))
    if mes in m and previo(m):
        entran, salen = sorted(set(m[mes]) - set(previo(m))), sorted(set(previo(m)) - set(m[mes]))
        motivos = exps.get("forward_mineras", {}).get("descartadas") or {}
        if entran or salen:
            # «aprobada, pero hay cinco más baratas (EV/EBITDA 4.9)» se queda en lo que importa
            por = {t: re.sub(r"^aprobada, pero (hay .*?)( \(.*)?$", r"\1", _comas(motivos.get(t, ""))) for t in salen}
            baja = [f"{t} ({por[t]})" if por[t] else t for t in salen]
            cambios.append("Mineras: " + "; ".join(x for x in (
                f"entra{'n' * (len(entran) > 1)} {', '.join(entran)}" if entran else "",
                f"sale{'n' * (len(salen) > 1)} {', '.join(baja)}" if salen else "") if x) + ".")
        else:
            cambios.append("Mineras: sin cambios.")
    dif = {k: v for e in ("forward_carteras", "forward_mineras", "koncorde")
           for k, v in ((exps.get(e, {}).get("resumen_vivo") or {}).get("difs") or {}).items()}
    bolsa = [f"{t} {num(dif[k])}" for k, t in (("V1", "volatilidad objetivo"), ("B3", "defensivos + oro"), ("C4", "60/40")) if k in dif]
    van = (["Frente al S&P 500, en puntos: " + "; ".join(bolsa) + "."] if bolsa else []) + [
        f"{t}: {num(dif[k])}{u}." for k, t, u in (("mineras", "Mineras frente al ETF del sector, GDX", " puntos"),
                                                   ("koncorde", "Señales KONCORDE frente al S&P 500", "%")) if k in dif]
    n = (exps.get("forward_carteras", {}).get("resumen_vivo") or {}).get("meses", 0)
    partes = [f"📅 {MESES[hoy.month - 1].capitalize()} de {hoy.year}", "", "Las carteras que registramos en público", *("• " + x for x in cambios)]
    if van:
        partes += ["", "Cómo van desde que empezaron", *("• " + x for x in van)]
        if n < MESES_PARA_MEDIR:
            partes += ["", f"Las carteras llevan {n} meses. Hasta los {MESES_PARA_MEDIR}, no demuestran nada."]
    return "\n".join(partes)


# ------------------------------------------------------- 2. volatilidad ----
def _oscila(vol):
    return num(vol / 12 ** 0.5, 0, False)


def volatilidad(ident, a, previo, hoy):
    """(mensaje o None, estado nuevo) según la alarma que publica el laboratorio."""
    quien, a_quien, sujeto = ACTIVO[ident]
    e = dict(previo or {})
    salto = a.get("salto")
    fresco = salto and (hoy - dt.date.fromisoformat(salto)).days <= DIAS_SALTO
    if e.get("alta"):
        if a["valor"] > a["habitual"]:
            return None, e
        return (f"🌤 Vuelve la calma {a_quien}\n\nEl modelo espera para el próximo mes una volatilidad anual del "
                f"{num(a['valor'], 0, False)}%, que ya no supera lo habitual ({num(a['habitual'], 0, False)}%). El episodio "
                f"empezó el {_dia(e['salto'])}."), {"alta": False, "salto": e["salto"]}
    if not fresco or salto == e.get("salto") or a["valor"] <= a["habitual"]:
        return None, e
    texto = (f"🌊 Salto de volatilidad en {quien}\n\nEl modelo espera para el próximo mes una volatilidad anual del "
             f"{num(a['valor'], 0, False)}%. Viene de un {num(a['antes'], 0, False)}%; lo habitual es un "
             f"{num(a['habitual'], 0, False)}%.\n\nEn un mes así, {sujeto} se mueve menos de un {_oscila(a['valor'])}% dos de cada "
             f"tres veces; en uno normal, menos de un {_oscila(a['habitual'])}%. Dice cuánto puede moverse, no hacia dónde.")
    if ident == "vol_implicita_sp500":
        texto += "\n\nSi sigue así a fin de mes, la cartera de volatilidad objetivo reducirá bolsa."
    return texto, {"alta": True, "salto": salto}


# -------------------------------------------------------- 3. veredictos ----
def _nombre(x):
    """Nombre estable: sin el recuento de eventos ni de años, que cambian solos."""
    return re.sub(r"\s*\(\d+ años\)", "", " · ".join(x["nombre"].split(" · ")[:2]))


def demostrado(doc):
    """{clave: nombre} de lo que supera las dos correcciones, a favor y sin sesgos conocidos."""
    return {f"{x['id']}|{_nombre(x)}": _nombre(x) for x in doc.get("global", {}).get("supervivientes", [])
            if x["favor"] and not x.get("alerta")}


def veredictos(ahora_, estado, hoy):
    """(mensaje o None, cambios para el estado). Un cambio solo se cuenta si dura una semana."""
    antes = estado.get("demostrado", {})
    cambian = set(ahora_) ^ set(antes)
    pend = {k: estado.get("pendientes", {}).get(k, hoy.isoformat()) for k in cambian}
    firmes = sorted(k for k, d in pend.items() if (hoy - dt.date.fromisoformat(d)).days >= DIAS_VEREDICTO)
    nuevo = dict(antes)
    lineas = []
    for k in firmes:
        pend.pop(k)
        if k in ahora_:
            nuevo[k] = ahora_[k]
            lineas.append(f"• Entra: {ahora_[k]}.")
        else:
            lineas.append(f"• Deja de estarlo: {nuevo.pop(k)}.")
    texto = ("🧪 Cambia lo que el laboratorio da por demostrado\n\n" + "\n".join(lineas) +
             "\n\nEl cambio se mantiene desde hace una semana y cuenta con la corrección por todas las pruebas hechas."
             if lineas else None)
    return texto, {"demostrado": nuevo, "pendientes": pend}


# ---------------------------------------------------------------- todo ----
def novedades(doc, carteras, mineras, estado, hoy):
    """(mensajes, estado nuevo). Sin estado previo, el punto de partida se toma en silencio."""
    exps = {e["id"]: e for e in doc["experimentos"]}
    estado, mensajes = json.loads(json.dumps(estado)), []
    mes = hoy.strftime("%Y-%m")
    if estado.get("mensual") != mes:
        t = mensual(exps, carteras, mineras, hoy)
        if t:
            mensajes.append(t)
            estado["mensual"] = mes
    for ident in ACTIVO:
        a = exps.get(ident, {}).get("alarma")
        if not a:
            continue
        vol = estado.setdefault("volatilidad", {})
        if ident not in vol:
            vol[ident] = {"alta": bool(a.get("salto")) and a["valor"] > a["habitual"], "salto": a.get("salto")}
            continue
        t, vol[ident] = volatilidad(ident, a, vol[ident], hoy)
        if t:
            mensajes.append(t)
    d = demostrado(doc)
    if "demostrado" not in estado:
        estado.update(demostrado=d, pendientes={})
    else:
        t, cambios = veredictos(d, estado, hoy)
        estado.update(cambios)
        if t:
            mensajes.append(t)
    return mensajes, estado


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--enviar", action="store_true")
    avisos.REAL = ap.parse_args().enviar
    with open("resultados.json", encoding="utf-8") as fh:
        doc = json.load(fh)
    estado = {}
    if os.path.exists(ESTADO):
        with open(ESTADO, encoding="utf-8") as fh:
            estado = json.load(fh)
    hoy = dt.datetime.now(dt.timezone.utc).date()
    mensajes, nuevo = novedades(doc, avisos.leer("forward_carteras.csv"), avisos.leer("forward_mineras.csv"), estado, hoy)
    if mensajes:
        avisos.publicar("\n\n".join([*mensajes, PIE]))
    else:
        print("Nada que merezca un aviso.")
    if avisos.REAL:                 # después de enviar: si Telegram falla, mañana se reintenta
        with open(ESTADO, "w", encoding="utf-8") as fh:
            json.dump(nuevo, fh, ensure_ascii=False, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
