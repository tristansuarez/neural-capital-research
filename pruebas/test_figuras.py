"""Lo que se dibuja tiene que cumplir las reglas que se cuentan en la web, en cualquier serie y en todos los plazos."""
import datetime as dt
import numpy as np
import pandas as pd
import pytest
import data, figuras


def _serie(semilla, n=900):
    rng = np.random.default_rng(semilla)
    c = 50 * np.exp(np.cumsum(rng.normal(0, 0.018, n)))
    o = np.r_[c[0], c[:-1]] * np.exp(rng.normal(0, 0.004, n))
    h, l = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.006, n))), np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.006, n)))
    return o, h, l, c


@pytest.mark.parametrize("plazo", list(figuras.REGLAS))
def test_las_figuras_cumplen_sus_reglas(plazo):
    kw, vistas = figuras.REGLAS[plazo], set()
    separa, margen = kw.get("separa", figuras.SEPARA), kw.get("margen", figuras.MARGEN)
    for s in range(12):
        _o, h, l, c = _serie(s)
        atr = figuras._atr(*(np.log(x) for x in (h, l, c)))
        for f in figuras._rupturas(h, l, c, **kw):
            j, d = f["j"], f["dir"]
            vistas.add(f["tipo"])
            nivel = f.get("y1", f.get("y"))
            assert (np.log(c[j]) - np.log(nivel)) * d > margen * 0.99                          # rompe un cierre, con margen
            if "puntos" in f:
                (a, ya), (v, yv), (b, yb) = f["puntos"]
                assert f["base"] < a < v < b < j and b - a >= separa
                assert min(v - a, b - v) >= 0.2 * (b - a)                                      # el valle, hacia el centro
                assert (ya - yv) * d < 0 and (yb - yv) * d < 0
                lado = h if d < 0 else l
                assert ya == pytest.approx(lado[a]) and yb == pytest.approx(lado[b])           # los vértices están en las velas
                assert (lado[a:b + 1].max() <= max(ya, yb) * 1.000001) if d < 0 else (lado[a:b + 1].min() >= min(ya, yb) * 0.999999)
            elif "x0" in f:
                ts = f["toques"]
                assert len(ts) >= 3
                m = (np.log(f["y1"]) - np.log(f["y0"])) / (j - f["x0"])
                for x, y in ts:
                    assert abs(np.log(f["y0"]) + m * (x - f["x0"]) - np.log(y)) <= figuras.ATR_LINEA * atr[x] + 1e-9
                t = np.arange(f["x0"], j)
                assert ((np.log(c[t]) - np.log(f["y0"]) - m * (t - f["x0"])) * d <= max(margen, 0.25 * atr[t].max()) + 1e-9).all()   # nadie la cruzó antes
            else:
                ys = [y for _, y in f["toques"]]
                assert len(ys) >= 2 and max(ys) / min(ys) - 1 < 0.16
    assert {"ruptura_resistencia", "ruptura_soporte", "doble_techo", "doble_suelo"} <= vistas


def test_lo_dibujado_cabe_y_no_se_amontona():
    for s in range(12):
        o, h, l, c = _serie(s)
        g = figuras._exportar_ticker(o, h, l, c, [str(i) for i in range(len(c))])
        assert len(g["velas"]) == len(g["fechas"]) == 250 and len(g["figuras"]) <= 3
        for f in g["figuras"] + g["vigentes"]:
            for t in f["trazos"]:
                xs = [p[0] for p in t["p"]] if "p" in t else [t[k] for k in ("x", "x0", "x1") if k in t]
                assert all(0 <= x < 250 for x in xs)
        assert len({f["break"] for f in g["figuras"]}) == len(g["figuras"])
        for v in g["vigentes"]:
            assert abs(v["nivel"] / c[-1] - 1) <= 0.41


def _dias(desde, hasta):
    i = pd.bdate_range(desde, hasta)
    c = np.linspace(100, 120, len(i))
    return pd.DataFrame({"Open": c - 1, "High": c + 2, "Low": c - 2, "Close": c, "Adj Close": c * 0.9, "Volume": 10.0}, i)


def test_semanas_y_meses_completos():
    d = _dias("2026-11-02", "2026-12-16")                                  # acaba un miércoles
    sem, mes = data.agrupa(d, "S", dt.date(2026, 12, 17)), data.agrupa(d, "M", dt.date(2026, 12, 17))
    assert sem.index[-1] == pd.Timestamp("2026-12-11") and list(mes.index) == [pd.Timestamp("2026-11-30")]
    una = d["2026-12-07":"2026-12-11"]
    assert tuple(sem.iloc[-1][["Open", "High", "Low", "Close", "Volume"]]) == pytest.approx((una.Open.iloc[0], una.High.max(), una.Low.min(), una.Close.iloc[-1], 50))
    # una semana que acaba en jueves por ser fiesta el viernes también cuenta, pasado ese viernes
    corta = data.agrupa(_dias("2026-12-14", "2026-12-31"), "S", dt.date(2027, 1, 2))
    assert corta.index[-1] == pd.Timestamp("2026-12-31")


def test_un_precio_suelto_sin_negociacion_se_descarta():
    d = _dias("2026-11-02", "2026-11-30")
    d.iloc[10, :5] *= 0.6
    d.iloc[10, 5] = 0
    assert len(data.limpia_ohlc(d)) == len(d) - 1
    d.iloc[10, 5] = 500                                                     # con volumen es una caída de verdad
    assert len(data.limpia_ohlc(d)) == len(d)
