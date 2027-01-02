"""El canal calla salvo que pase algo de verdad, y nunca cuenta lo mismo dos veces."""
import datetime as dt
import glob
import json

import numpy as np
import pandas as pd
import pytest

import avisos
import implied_vol
import novedades as nv

D = dt.date
CARTERAS = [{"mes": m, "estrategia": k, "posicion": p, "exposicion": e} for m, k, p, e in (
    ("2026-12", "V1", "SPY al 38%", "0.38"), ("2026-12", "B3", "SPY al 100%", "1.0"),
    ("2027-01", "V1", "SPY al 59%", "0.59"), ("2027-01", "B3", "50% defensivos + 50% oro", "1.0"))]
MINERAS = [{"mes": m, "ticker": t} for m, ts in (("2026-12", "ABC"), ("2027-01", "ABD")) for t in ts]


def doc(valor=17.0, salto="2026-11-05", favor=("T15",), alerta=None):
    return {"experimentos": [
        {"id": "vol_implicita_sp500", "alarma": {"valor": valor, "habitual": 14.0, "salto": salto, "antes": 12.0}},
        {"id": "forward_carteras", "resumen_vivo": {"difs": {"V1": 0.8, "B3": -0.05}, "meses": 5}},
        {"id": "forward_mineras", "descartadas": {"C": "FCF negativo"}, "resumen_vivo": {"difs": {"mineras": -1.44}}}],
        "global": {"supervivientes": [{"id": "x", "nombre": f"14 · {n} · 1583 eventos", "favor": True, "alerta": alerta}
                                      for n in favor]}}


def test_solo_novedades_escribe_en_el_canal():
    usan = {f for f in glob.glob("*.py") if "avisos.publicar(" in open(f, encoding="utf-8").read()
            or "sendMessage" in open(f, encoding="utf-8").read()}
    assert usan == {"novedades.py", "avisos.py"}


def test_la_primera_vez_solo_cuenta_el_mes():
    ms, e = nv.novedades(doc(), CARTERAS, MINERAS, {}, D(2027, 1, 2))
    assert len(ms) == 1 and ms[0].startswith("📅 Enero de 2027")
    assert "59% en bolsa (antes, 38%)" in ms[0] and "sale de la bolsa" in ms[0]
    assert "entra D; sale C (FCF negativo)" in ms[0] and "GDX: −1,4 puntos" in ms[0] and "volatilidad objetivo +0,8" in ms[0]
    assert e["volatilidad"]["vol_implicita_sp500"]["alta"]
    assert nv.novedades(doc(), CARTERAS, MINERAS, e, D(2027, 1, 3))[0] == []


def test_el_mes_espera_a_que_esten_los_dos_registros():
    solo = [r for r in MINERAS if r["mes"] == "2026-12"]
    assert nv.novedades(doc(), CARTERAS, solo, {}, D(2027, 1, 2))[0] == []
    assert len(nv.novedades(doc(), CARTERAS, solo, {}, D(2027, 1, 5))[0]) == 1


def _tras(e, *args, dia, **k):
    return nv.novedades(doc(*args, **k), CARTERAS, MINERAS, e, dia)


def test_un_salto_se_avisa_una_vez_y_su_final_tambien():
    _, e = _tras({}, dia=D(2027, 1, 2), valor=13.0)
    ms, e = _tras(e, dia=D(2027, 1, 12), valor=30.0, salto="2027-01-11")
    assert len(ms) == 1 and "Salto de volatilidad en el S&P 500" in ms[0] and "un 9%" in ms[0]
    ms, e = _tras(e, dia=D(2027, 1, 13), valor=33.0, salto="2027-01-11")
    assert ms == []
    ms, e = _tras(e, dia=D(2027, 1, 29), valor=13.9, salto="2027-01-11")
    assert len(ms) == 1 and "Vuelve la calma" in ms[0] and "11 de enero" in ms[0]
    assert _tras(e, dia=D(2027, 1, 30), valor=14.5, salto="2027-01-11")[0] == []      # el mismo salto no se repite


def test_un_salto_viejo_no_es_noticia():
    _, e = _tras({}, dia=D(2027, 1, 2), valor=13.0)
    assert _tras(e, dia=D(2027, 1, 30), valor=30.0, salto="2027-01-11")[0] == []


def test_un_veredicto_debe_durar_una_semana():
    _, e = _tras({}, dia=D(2027, 1, 2))
    ms, e = _tras(e, dia=D(2027, 1, 4), favor=("T15", "L100"))
    assert ms == []
    ms, e = _tras(e, dia=D(2027, 1, 6))                         # se esfumó: la cuenta vuelve a empezar
    ms, e = _tras(e, dia=D(2027, 1, 8), favor=("L100",))
    assert ms == []
    ms, e = _tras(e, dia=D(2027, 1, 15), favor=("L100",))
    assert len(ms) == 1 and "Entra: 14 · L100." in ms[0] and "Deja de estarlo: 14 · T15." in ms[0]
    assert _tras(e, dia=D(2027, 1, 16), favor=("L100",))[0] == []


def test_lo_que_tiene_sesgo_no_cuenta_como_demostrado():
    assert nv.demostrado(doc(alerta="supervivencia")) == {}


def test_si_telegram_falla_no_se_da_por_contado(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "resultados.json").write_text(json.dumps(doc()), encoding="utf-8")
    monkeypatch.setattr(nv, "novedades", lambda *a: (["hola"], {"mensual": "x"}))
    monkeypatch.setattr(avisos, "telegram", lambda *a, **k: (False, "500"))
    monkeypatch.setattr("sys.argv", ["novedades.py", "--enviar"])
    with pytest.raises(SystemExit):
        nv.main()
    assert not (tmp_path / nv.ESTADO).exists()
    monkeypatch.setattr(avisos, "REAL", False)


def test_alarma_de_volatilidad():
    idx = pd.bdate_range("2022-01-03", periods=900)
    f = pd.Series(15 + np.sin(np.arange(900) / 9), idx)
    assert implied_vol.alarma(f)["salto"] is None
    g = f.copy()
    g.iloc[-10:] = 32.0
    a = implied_vol.alarma(g)
    assert a["salto"] == idx[-10].strftime("%Y-%m-%d") and a["antes"] < 17 and a["valor"] == 32.0
