"""Pares, volatilidad y datos: los errores que se encontraron en la revisión de enero de 2027 no vuelven."""
import numpy as np
import pandas as pd
import pytest

import data
import garch_forward as gf
from horizonte import z_par
from models import PairsModel


def _par(n=900, semilla=4):
    g = np.random.default_rng(semilla)
    b = np.log(25) + np.cumsum(g.normal(0, 0.01, n))
    ruido = np.zeros(n)
    for t in range(1, n):
        ruido[t] = 0.9 * ruido[t - 1] + g.normal(0, 0.01)
    return 1.0 + 0.8 * b + ruido, b


def test_la_posicion_del_par_es_proporcional_a_la_separacion():
    """Antes, una separación de una décima de desviación abría la posición entera."""
    m = PairsModel("a", "b")
    m.cointegrated, m.beta, m.alpha, m.spread_mean, m.spread_std = True, 0.8, 1.0, 0.0, 0.05
    bruto = []
    for z in (0.1, 1.0, 2.0, 5.0):
        lb = np.log(25)
        w = m.weights(pd.DataFrame({"a": [np.exp(1.0 + 0.8 * lb + z * 0.05)], "b": [25.0]}))
        assert w["a"] < 0 < w["b"]                                  # caro el primero: corto de él
        bruto.append(abs(w["a"]) + abs(w["b"]))
    assert bruto == pytest.approx([0.05, 0.5, 1.0, 1.0])


def test_z_par_es_el_residuo_de_la_regresion_de_ese_dia():
    a, b = _par()
    beta, z = z_par(a, b, 252)
    t = 600
    x, y = b[t - 251:t + 1], a[t - 251:t + 1]
    m, c = np.polyfit(x, y, 1)
    res = y - m * x - c
    assert beta[t] == pytest.approx(m) and z[t] == pytest.approx(res[-1] / res.std(ddof=1))


def test_z_par_no_depende_del_nivel_de_precios():
    """El defecto antiguo: multiplicar un precio por mil cambiaba la señal."""
    a, b = _par()
    assert np.allclose(z_par(a, b)[1][300:], z_par(a, b + np.log(1000))[1][300:])


def test_el_garch_no_gana_a_un_rival_justo_si_no_hay_nada_que_ganar(monkeypatch):
    """Con volatilidad constante, el modelo no puede presumir de una gran ventaja sobre la media sencilla."""
    g = np.random.default_rng(1)
    r = pd.Series(g.normal(0, 1.0, 1500), pd.bdate_range("2018-01-01", periods=1500))
    monkeypatch.setattr(gf, "_retornos", lambda **k: r)
    e = gf.evaluar_garch(activo="oro")
    assert -2 < e["headline"]["valor"] < 4


def test_una_descarga_atrasada_no_pisa_la_copia():
    idx = pd.bdate_range("2020-01-01", periods=500)
    buena = pd.Series(1.0, idx)
    assert data._truncada(None, buena) and data._truncada(buena[:400], buena) and data._truncada(buena[:-2], buena)
    assert not data._truncada(buena, buena) and not data._truncada(buena, None)
