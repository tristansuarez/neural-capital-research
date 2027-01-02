"""Los registros en vivo se valoran con lo que de verdad se tenía en cartera, sin huecos callados."""
import csv
import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

import avisos
import estadistica as es
import forward_carteras as fc
import forward_mineras as fm
import koncorde_forward as kf
import registro as rg
import run_lab
import salud

SES = pd.bdate_range("2026-08-03", periods=60)


def px(**series):
    return pd.DataFrame({k: np.asarray(v, float) for k, v in series.items()}, index=SES)


def test_no_se_compra_antes_de_registrar():
    assert rg.sesion_entrada("2026-08-03T14:26:00+00:00", SES) == SES[0]     # mercado abierto: ese cierre
    assert rg.sesion_entrada("2026-08-03T21:23:00+00:00", SES) == SES[1]     # ya cerrado: el siguiente
    assert rg.sesion_entrada("2026-08-08T10:00:00+00:00", SES) == pd.Timestamp("2026-08-10")   # sábado


def test_la_60_40_lleva_bonos():
    """El error de 2026: se valoraba como 100% bolsa."""
    p = px(SPY=np.linspace(100, 110, 60), TLT=np.full(60, 50.0))
    c, _ = rg.valorar([(SES[0], fc.pesos("C4", {"posicion": "", "exposicion": "1.0"}))], p, pd.Series(0.0, SES), 0)
    assert c.iloc[-1] == pytest.approx(1.06)


def test_defensiva_no_lleva_bolsa():
    w = fc.pesos("B3", {"posicion": "50% defensivos (XLU/XLP) + 50% oro (GLD)", "exposicion": "1.0"})
    assert "SPY" not in w and sum(w.values()) == pytest.approx(1)


def test_el_apalancamiento_se_paga_y_el_efectivo_cobra():
    p, rf = px(SPY=np.full(60, 100.0)), pd.Series(0.0001, SES)
    medio = rg.valorar([(SES[0], {"SPY": 0.5})], p, rf, 0)[0].iloc[-1]
    doble = rg.valorar([(SES[0], {"SPY": 2.0})], p, rf, 0)[0].iloc[-1]
    assert medio == pytest.approx(0.5 + 0.5 * 1.0001 ** 59)
    assert doble < 1 - 59 * 0.0001


def test_la_que_sale_de_la_seleccion_tambien_cuenta():
    """El otro error de 2026: la minera que no repetía al mes siguiente desaparecía de la cuenta."""
    p = px(A=np.r_[np.linspace(10, 5, 30), np.full(30, 5.0)], B=np.full(60, 20.0))
    c, huecos = rg.valorar([(SES[0], {"A": .5, "B": .5}), (SES[29], {"B": 1.0})], p, pd.Series(0.0, SES), 0)
    assert c.iloc[-1] == pytest.approx(0.75) and huecos == []


def test_un_hueco_se_declara():
    p = px(B=np.full(60, 20.0))
    c, huecos = rg.valorar([(SES[0], {"A": .5, "B": .5})], p, pd.Series(0.0, SES), 0)
    assert huecos == [(SES[0], "A")] and c.iloc[-1] == pytest.approx(1.0)


def test_cuentas_en_rands_pasan_a_dolares():
    info = {"financialCurrency": "ZAR", "regularMarketPrice": 14.0, "marketCap": 8.8e9, "enterpriseValue": 9.9e9,
            "totalDebt": 9.5e9, "totalCash": 8.6e9, "ebitda": 45.2e9, "freeCashflow": 9.8e9, "priceToBook": 1.9}
    d = fm.normaliza(info, {"ZAR": 0.06}.get)
    assert d["ev"] / d["ebitda"] == pytest.approx((8.8e9 + 0.9e9 * .06) / (45.2e9 * .06))
    assert 3 < d["ev"] / d["ebitda"] < 4
    assert fm.normaliza(info, lambda _d: None) is None          # sin tipo de cambio no se inventa


def test_ev_absurdo_se_recalcula():
    base = {"financialCurrency": "USD", "regularMarketPrice": 30.0, "marketCap": 31e9, "totalDebt": 2.6e9,
            "totalCash": 2.2e9, "ebitda": 7.1e9}
    assert fm.normaliza(base | {"enterpriseValue": 64e9})["ev"] == pytest.approx(31.4e9)
    assert fm.normaliza(base | {"enterpriseValue": 33e9})["ev"] == 33e9


def test_el_registro_de_mineras_no_se_reescribe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fila = (1.0, "AAA", {"precio": 1.0, "acciones": 10, "ebitda": 5.0}, "EV/EBITDA 1.0")
    assert fm._registrar(dt.date(2027, 2, 1), [fila], [], {"GDX": 1}) == 1
    antes = open(fm.LOG).read()
    assert fm._registrar(dt.date(2027, 2, 20), [fila, fila], [], {"GDX": 2}) == 0
    assert open(fm.LOG).read() == antes


def test_con_datos_atrasados_no_se_registra_la_cartera(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = px(SPY=np.full(60, 1.0))
    assert fc._registrar(SES[-1].date() + dt.timedelta(days=20), {"V1": {"detalle": "", "expo": 1}}, p) == 0
    assert not (tmp_path / fc.LOG).exists()


def test_koncorde_cierra_aunque_la_venta_fuera_hace_dias(monkeypatch):
    n = len(SES)
    d = pd.DataFrame({"Open": np.linspace(10, 20, n), "High": 21.0, "Low": 9.0, "Close": np.linspace(10, 20, n), "Volume": 1.0}, SES)
    marron = np.r_[np.full(20, 5.0), np.full(n - 20, -5.0)]
    import escaner as esc
    monkeypatch.setattr(esc, "koncorde_propio", lambda x: x.assign(marron=marron, media=0.0))
    ops, diario = kf.operar([{"ticker": "X", "fecha": SES[4].strftime("%Y-%m-%d"), "precio": 1}], {"X": d}, d)
    o = ops[0]
    assert o["estado"] == "cerrada" and o["fecha_venta"] == SES[20].strftime("%Y-%m-%d")
    assert o["retorno"] == pytest.approx((d.Open.iloc[21] / d.Open.iloc[5] - 1) * 100 - kf.COSTE, abs=0.01)
    comp = np.prod([1 + v[0][0] for v in diario.values()]) - 1      # la suma diaria coincide con la operación
    assert comp * 100 == pytest.approx(o["retorno"], abs=0.1)


def test_el_ensayo_no_deja_rastro(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(avisos, "REAL", False)
    avisos.anexar("x.csv", ["a"], [[1]])
    assert not (tmp_path / "x.csv").exists()
    monkeypatch.setattr(avisos, "REAL", True)
    avisos.anexar("x.csv", ["a"], [[1]])
    assert avisos.leer("x.csv") == [{"a": "1"}]


def test_numeros_a_la_espanola():
    assert avisos.num(-1234.56, 1) == "−1.234,6"
    assert avisos.num(0.5, 2, False) == "0,50"
    assert avisos.num(-0.04, 1) == "0,0"


def test_global_exige_las_dos_correcciones():
    def exp(i, p, lote):
        return {"id": i, "etiqueta": i, "figuras": [{"tipo": "t", "puntos": [
            {"etiqueta": "1 mes", "valor": 1.0, "p": p, "sig_fdr": lote}]}]}
    g = run_lab.fdr_global([exp("a", 0.001, True), exp("b", 0.001, False), exp("c", 0.9, True)])
    assert g["pruebas"] == 3 and [x["id"] for x in g["supervivientes"]] == ["a"]


def test_salud_se_entera(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    json.dump({"generado": "2027-01-04 05:00 UTC", "salud": {"faltan": ["figuras_tecnicas"], "errores": []}}, open("resultados.json", "w"))
    f = salud.revisar(dt.date(2027, 1, 4))
    assert any("figuras_tecnicas" in x for x in f) and any("senales_log.csv" in x for x in f)


def test_los_csv_publicados_se_leen():
    """Los registros del repositorio tienen las columnas que el código espera."""
    for ruta, cols in salud.LOGS.items():
        filas = list(csv.DictReader(open(ruta, encoding="utf-8")))
        assert filas and cols <= set(filas[0]), ruta


def test_rf_diario_suma_el_anual():
    r = es.rf_diario(pd.bdate_range("2024-01-01", "2024-12-31"), sintetico=True)
    assert r.sum() == pytest.approx(es.RF_RESPALDO, rel=0.05)


def test_velas_con_precio_cero_fuera():
    """Yahoo sirvió una apertura a cero y tumbó el registro de KONCORDE entero (2-ene-2027)."""
    import data
    d = pd.DataFrame({"Open": [1, 0, 1, np.nan], "High": 2.0, "Low": [1, 1, 1, 1], "Close": 1.5, "Volume": 1}, SES[:4])
    assert list(data.limpia_ohlc(d).index) == [SES[0], SES[2]]
