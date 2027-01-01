"""Ningún detector puede usar el futuro: al tapar las velas posteriores a t, los eventos
hasta t tienen que ser exactamente los mismos."""
import numpy as np
import pytest
import figuras, hipotesis, pauta_techo


def _velas(semilla, n=700):
    o, h, l, c = figuras._ohlc_sintetico(semilla, n)
    return h, l, c


def _comparar(detector, n, pasos):
    completo = set(detector(n))
    for t in pasos:
        antes = {e for e in completo if e[0] <= t - 1}
        assert set(detector(t)) == antes, f"cambia al tapar el futuro en t={t}"


@pytest.mark.parametrize("semilla", range(6))
def test_figuras(semilla):
    h, l, c = _velas(semilla)
    _comparar(lambda t: figuras.detectar(h[:t], l[:t], c[:t]), len(c), range(200, 700, 37))


@pytest.mark.parametrize("semilla", range(6))
def test_compresion(semilla):
    rng = np.random.default_rng(semilla)
    n = 700
    sd = np.where((np.arange(n) // 40) % 2 == 0, 0.02, 0.003)      # alterna calma y agitación
    c = 100 * np.exp(np.cumsum(rng.normal(0, sd)))
    w = np.abs(rng.normal(0, sd)) * c + c * sd
    h, l = c + w, c - w
    assert len(figuras.eventos_compresion(h, l, c)) > 0
    _comparar(lambda t: figuras.eventos_compresion(h[:t], l[:t], c[:t]), n, range(200, 700, 37))


@pytest.mark.parametrize("semilla", range(6))
def test_hipotesis(semilla):
    _h, _l, c = _velas(semilla)
    _comparar(lambda t: hipotesis._eventos_deriva(c[:t], gap=0.025), len(c), range(200, 700, 53))
    _comparar(lambda t: hipotesis._eventos_reversion(c[:t], umbral=-0.03), len(c), range(200, 700, 53))


def test_pauta_techo():
    total = 0
    for semilla in range(40):
        c = figuras._ohlc_sintetico(semilla, 2200)[3]
        det = lambda t: [(i,) for i in pauta_techo.detectar_pauta(c[:t], dict.fromkeys(
            ["1_techo", "2_acelerada", "3_resistencia", "4_pauta_plana", "5_entrada"], 0))]
        total += len(det(len(c)))
        _comparar(det, len(c), range(600, 2200, 171))
    assert total > 0


def test_vivo_coincide_con_el_backtest():
    """Lo que el bot avisaría cada día (figura en la última vela) es lo que mide el backtest."""
    h, l, c = _velas(3)
    vivo = set()
    for t in range(200, 701):
        vivo |= {e for e in figuras.detectar(h[:t], l[:t], c[:t]) if e[0] == t - 1}
    assert vivo == {e for e in figuras.detectar(h, l, c) if e[0] >= 199}
