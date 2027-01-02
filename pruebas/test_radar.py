"""La lista de la semana: a quién elige, qué dice de cada uno y quién puede escribir en el canal."""
import glob
import json
import re

import numpy as np
import pandas as pd
import pytest

import avisos
import radar


def serie(ultimos=None, n=1100, vol_final=1.0, semilla=3, sigma=0.008):
    """OHLCV tranquila durante `n` sesiones; las últimas son los retornos que se pidan."""
    r = np.random.default_rng(semilla).normal(0, sigma, n)
    r = np.clip(r, -2 * sigma, 2 * sigma)
    if ultimos is not None:
        r[-len(ultimos):] = ultimos
    c = 100 * np.exp(np.cumsum(r - r[:-10].mean()))
    v = np.full(n, 1e6)
    v[-5:] *= vol_final
    return pd.DataFrame({"Open": c, "High": c * 1.003, "Low": c * 0.997, "Close": c, "Volume": v}, pd.bdate_range(end="2026-12-31", periods=n))


PLANA = serie([0.0] * 5, semilla=9)["Close"]


def test_una_semana_normal_no_suma():
    m = radar.motivos(serie([0.005, -0.004, 0.003, 0.0, 0.002]), PLANA)
    assert m["puntos"] == 0


def test_una_caida_grande_con_volumen_si():
    m = radar.motivos(serie([0, 0, 0, 0, -0.25], vol_final=3), PLANA)
    assert m["puntos"] >= 3 and m["dir"] == -1 and {"semana", "volumen"} <= set(m["claves"])


def test_si_toda_la_bolsa_cae_igual_no_es_noticia_de_la_empresa():
    """Se pide que la empresa se aparte diez puntos de su referencia."""
    bolsa = serie([0, 0, 0, 0, -0.20], semilla=9)["Close"]
    m = radar.motivos(serie([0, 0, 0, 0, -0.22], vol_final=1), bolsa)
    assert "semana" not in m["claves"]


def test_los_datos_cortos_no_se_juzgan():
    assert radar.motivos(serie([0.3], n=200), PLANA) is None


def test_solo_mira_hacia_atras():
    """Lo que se decide hoy no cambia porque mañana pase algo."""
    d = serie([0, 0, 0, 0, -0.25, 0.1, 0.1, 0.1])
    a = radar.motivos(d.iloc[:-3], PLANA)
    d.iloc[-3:] *= 5
    assert radar.motivos(d.iloc[:-3], PLANA) == a


def cand(t, puntos, r, sector="tecnología", clase="empresa"):
    return {"ticker": t, "nombre": t, "sector": sector, "clase": clase, "puntos": puntos, "r": r, "rr": 0.0}


def test_la_lista_es_corta_y_variada():
    c = [cand(f"T{i}", 5, 0.5 - i / 100) for i in range(5)] + [cand("B", 3, 0.2, "finanzas"), cand("F", 2, 0.9, "energía")]
    c += [cand(m, 2, 0.1, clase="materia") for m in ("GLD", "SLV", "USO")]
    e = [x["ticker"] for x in radar.elegir(c)]
    assert len([x for x in e if x in ("GLD", "SLV", "USO")]) == radar.MAX_MATERIAS
    assert [x for x in e if x.startswith("T")] == ["T0", "T1"]      # como mucho dos de un sector
    assert "B" in e and "F" not in e                                # con dos puntos una empresa no entra
    assert len(e) <= radar.MAX_EMPRESAS + radar.MAX_MATERIAS


def test_la_frase_se_entiende():
    x = {**cand("XYZ", 4, -0.23), "rr": 0.01, "dir": -1, "claves": ["semana", "precio", "volumen"],
         "frases": ["su mayor caída semanal desde marzo de 2020", "el precio más bajo desde mayo de 2021", "se negocia 4 veces lo habitual"]}
    assert radar._frase(x) == ("Cae un 23% en la semana, mientras la bolsa sube un 1%. Es su mayor caída semanal desde marzo de 2020 "
                               "y está en el precio más bajo desde mayo de 2021. Se negocia 4 veces lo habitual.")


def doc(hasta="2026-12-31"):
    return {"desde": "2026-12-24", "hasta": hasta, "examinados": 531, "generado": "", "items": [
        {**cand("A&B", 4, -0.23), "nombre": "A&B <Co>", "dir": -1, "precio": 10.0, "claves": ["semana"], "frase": "Cae un 23%.", "noticias": "x",
         "fechas": [], "cierres": [], "niveles": []}]}


def test_el_mensaje_no_rompe_el_html():
    m = radar.mensaje(doc())
    assert "A&amp;B &lt;Co&gt;" in m and len(m) < 4096
    assert not re.search(r"<(?!/?(b|a)\b)", m)


def _corre(monkeypatch, tmp_path, d, *args):
    monkeypatch.chdir(tmp_path)
    enviados = []
    monkeypatch.setattr(radar, "calcular", lambda: (d, {}, pd.DataFrame({"Close": [1.0]}), pd.DataFrame({"Close": [1.0]}), []))
    monkeypatch.setattr(radar, "para_el_visor", lambda *a: {})
    monkeypatch.setattr(avisos, "telegram", lambda metodo, **k: (enviados.append(k["text"]), (True, {}))[1])
    monkeypatch.setattr("sys.argv", ["radar.py", *args])
    monkeypatch.setattr(avisos, "REAL", False)
    radar.main()
    return enviados


def test_cada_semana_se_manda_una_sola_vez(monkeypatch, tmp_path):
    assert len(_corre(monkeypatch, tmp_path, doc(), "--enviar")) == 1
    assert _corre(monkeypatch, tmp_path, doc(), "--enviar") == []
    assert len(_corre(monkeypatch, tmp_path, doc("2027-01-08"), "--enviar")) == 1
    assert len(avisos.leer("radar_log.csv")) == 2                   # una fila por semana, sin repetir


def test_guardar_no_envia_y_no_gasta_el_aviso(monkeypatch, tmp_path):
    assert _corre(monkeypatch, tmp_path, doc(), "--guardar") == []
    assert len(_corre(monkeypatch, tmp_path, doc(), "--enviar")) == 1


def test_sin_nada_que_contar_no_se_escribe(monkeypatch, tmp_path):
    assert _corre(monkeypatch, tmp_path, {**doc(), "items": []}, "--enviar") == []
    assert json.load(open("radar.json"))["items"] == []


def test_el_ensayo_no_envia_ni_guarda(monkeypatch, tmp_path):
    assert _corre(monkeypatch, tmp_path, doc()) == []
    assert not glob.glob(str(tmp_path / "*"))


def test_si_telegram_falla_la_semana_queda_pendiente(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    d = doc()
    monkeypatch.setattr(radar, "calcular", lambda: (d, {}, pd.DataFrame({"Close": [1.0]}), pd.DataFrame({"Close": [1.0]}), []))
    monkeypatch.setattr(radar, "para_el_visor", lambda *a: {})
    monkeypatch.setattr(avisos, "telegram", lambda *a, **k: (False, "400"))
    monkeypatch.setattr("sys.argv", ["radar.py", "--enviar"])
    with pytest.raises(SystemExit):
        radar.main()
    assert not (tmp_path / "radar.json").exists()


def test_solo_el_radar_escribe_en_el_canal():
    quien = [f for f in glob.glob("*.py") if re.search(r"avisos\.(publicar|telegram)\(|api\.telegram", open(f, encoding="utf-8").read())]
    assert sorted(quien) == ["avisos.py", "radar.py"]
    con_token = [f for f in glob.glob(".github/workflows/*.yml") if "TELEGRAM_TOKEN" in open(f, encoding="utf-8").read()]
    assert con_token == [".github/workflows/radar.yml"]
