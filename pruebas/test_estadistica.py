"""La estadística común hace lo que dice: no da falsos positivos de más y cuenta grupos."""
import numpy as np
import pandas as pd
import estadistica as es


def test_p_nunca_es_cero_y_es_de_dos_colas():
    assert 0 < es.p_dos_colas(np.ones(1000)) <= 0.002
    assert es.p_dos_colas(np.array([-1.0, 1.0] * 500)) == 1.0


def test_bh_conocido():
    assert es.bh([0.001, 0.02, 0.04, 0.9], 0.10).tolist() == [True, True, True, False]
    assert es.bh([0.5, 0.6]).tolist() == [False, False]
    assert len(es.bh([])) == 0


def test_bloque_respeta_la_autocorrelacion():
    """Con una serie persistente, el bootstrap de bloque ensancha el intervalo frente al simple."""
    rng = np.random.default_rng(0)
    x = np.zeros(600)
    for i in range(1, 600):
        x[i] = 0.8 * x[i - 1] + rng.normal()
    simple, bloque = es.boot_media(x, bloque=1), es.boot_media(x, bloque=25)
    assert (bloque["ic"][1] - bloque["ic"][0]) > 1.7 * (simple["ic"][1] - simple["ic"][0])


def test_falsos_positivos_de_boot_media():
    rng = np.random.default_rng(1)
    fallos = sum(es.boot_media(rng.normal(0, 1, 240), b=600, semilla=i)["p"] < 0.10 for i in range(200))
    assert 0.04 < fallos / 200 < 0.19


def test_grupos_evita_la_pseudorreplicacion():
    """40 acciones que comparten el choque del mes: por evento parece significativo, por grupo no."""
    rng = np.random.default_rng(2)
    falsos_evento = falsos_grupo = 0
    for s in range(120):
        g = np.repeat(np.arange(36), 40)
        x = np.repeat(rng.normal(0, 1, 36), 40) + rng.normal(0, 0.5, 36 * 40)
        falsos_evento += es.boot_media(x, bloque=10, b=400, semilla=s)["p"] < 0.10
        falsos_grupo += es.boot_grupos(x, g, b=600, semilla=s)["p"] < 0.10
    assert falsos_evento / 120 > 0.30          # el método antiguo se equivoca mucho
    assert falsos_grupo / 120 < 0.19           # el nuevo, lo que promete


def test_grupos_insuficientes_no_afirman_nada():
    r = es.boot_grupos(np.ones(500) + np.arange(500) * 1e-6, np.repeat(np.arange(5), 100))
    assert r["p"] == 1.0 and r["evaluable"] is False


def test_sharpe_descuenta_el_tipo_sin_riesgo():
    r = np.full(60, 0.01) + np.tile([0.02, -0.02], 30)
    assert es.metricas(r, 0.01)["sharpe"] == 0.0
    assert es.metricas(r, 0.0)["sharpe"] > 1


def test_caida_cuenta_el_capital_inicial():
    assert es.metricas(np.r_[-0.5, np.zeros(40)])["dd"] == -50.0


def test_dsharpe_detecta_y_no_inventa():
    rng = np.random.default_rng(3)
    a = rng.normal(0.01, 0.03, 240)
    assert es.boot_dsharpe(a, a)["m"] == 0.0 and es.boot_dsharpe(a, a)["p"] == 1.0
    assert es.boot_dsharpe(a + 0.01, a)["p"] < 0.01


def test_mes_en_curso_fuera():
    hoy = pd.Timestamp.today().normalize()
    px = pd.DataFrame({"a": 1.0}, index=pd.bdate_range(hoy - pd.Timedelta(days=200), hoy))
    assert es.mensual(px).index[-1].to_period("M") < hoy.to_period("M")


def _mercado_comun(semilla, T=900, K=12):
    """Valores con un factor común y señales que saltan a la vez, sin ninguna ventaja real."""
    rng = np.random.default_rng(semilla)
    r = 0.009 * rng.normal(size=(T, 1)) + 0.009 * rng.normal(size=(T, K))
    px = 100 * np.exp(np.cumsum(r, axis=0))
    dias = rng.random(T) < 0.03
    ev = (dias[:, None] & (rng.random((T, K)) < 0.6)).astype(float)
    return px, ev


def test_rotacion_no_inventa_hallazgos():
    """Con señales simultáneas y ventanas solapadas, los falsos positivos se quedan cerca del 10%."""
    h, falsos = 21, 0
    for s in range(150):
        px, ev = _mercado_comun(s)
        fut = np.full(px.shape, np.nan)
        fut[:-h] = px[h:] / px[:-h] - 1
        fut -= np.nanmean(fut, axis=0)
        falsos += es.rotacion(ev, fut * 100, solape=h)["p"] < 0.10
    assert falsos / 150 < 0.20


def test_rotacion_encuentra_lo_que_hay():
    px, ev = _mercado_comun(3)
    fut = np.random.default_rng(4).normal(0, 1, px.shape) + 1.0 * ev
    r = es.rotacion(ev, fut, solape=1)
    assert r["p"] < 0.01 and r["m"] > 0.6


def test_cerrar_lote_cuenta_las_tres_pruebas():
    idx = pd.date_range("2005-01-31", periods=200, freq="ME")
    rng = np.random.default_rng(5)
    b = pd.Series(rng.normal(0.006, 0.045, 200), idx)
    rf = pd.Series(0.002, idx)
    mitad = es.comparar("mitad", "", "#fff", 0.5 * b + 0.5 * rf, b, "bolsa", rf)
    igual = es.comparar("igual", "", "#fff", b + rng.normal(0, 1e-4, 200), b, "bolsa", rf)
    n, favor, contra = es.cerrar_lote([mitad, igual])
    assert n == 6
    assert mitad["comp"]["ddd_fdr"] and mitad["comp"]["ddd"] > 0      # media bolsa cae menos
    assert abs(mitad["comp"]["dsh"]) < 0.02                           # y paga el riesgo igual
    assert not igual["comp"]["dsh_fdr"]
