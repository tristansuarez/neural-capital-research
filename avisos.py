"""
avisos.py — Lo común a todos los bots de Telegram.
==================================================
  - Un aviso se manda UNA vez: cada bot apunta lo que ya dijo y ese registro se guarda.
  - Las cifras de los mensajes se leen de resultados.json: nada de números escritos a mano
    que se quedan viejos.
  - En ensayo (sin --telegram) no se manda ni se apunta nada.
  - Si Telegram rechaza un mensaje, el bot termina con error y la ejecución sale en rojo.
"""
from __future__ import annotations
import csv
import datetime as dt
import json
import os

WEB = "https://tristansuarez.github.io/neural-capital-research"
LOG = "avisos_log.csv"
REAL = False          # lo activa cada bot con --telegram; en ensayo no se escribe ningún registro
PIE = f"⚠️ Contenido educativo. No es recomendación de inversión.\n🌐 {WEB}/lab.html"


def ahora():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def experimento(ident):
    try:
        with open("resultados.json", encoding="utf-8") as fh:
            return next((e for e in json.load(fh)["experimentos"] if e.get("id") == ident), {})
    except Exception:
        return {}


def num(x, dec=1, signo=True):
    """Número a la española: 1234.5 -> +1.234,5"""
    x = round(float(x), dec) + 0.0                       # sin «−0,0»
    s = f"{x:+,.{dec}f}" if signo and x else f"{x:,.{dec}f}"
    return s.replace(",", "·").replace(".", ",").replace("·", ".").replace("-", "−")


def fecha_es(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


# ------------------------------------------------------------- registros ----
def leer(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def anexar(ruta, cabecera, filas):
    filas = list(filas)
    if not filas:
        return
    if not REAL:
        print(f"(ensayo: {len(filas)} fila(s) sin apuntar en {ruta})")
        return
    nuevo = not os.path.exists(ruta)
    with open(ruta, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(cabecera)
        w.writerows(filas)


def ya_dicho(clave):
    return any(r.get("clave") == clave for r in leer(LOG))


def apunta(clave):
    anexar(LOG, ["clave", "registrado"], [[clave, ahora()]])


# ------------------------------------------------------------- publicar ----
def publicar(cuerpo, enviar, pie=PIE):
    """Manda el mensaje (o lo imprime, en ensayo). Termina con error si Telegram falla."""
    import escaner_senales_telegram as esc
    for trozo in esc.trocear_con_pie(cuerpo, pie):
        if not enviar:
            print("--- ENSAYO ---\n" + trozo)
            continue
        ok, det = esc.enviar_telegram(trozo)
        print("Telegram:", "publicado" if ok else "FALLO: " + det)
        if not ok:
            raise SystemExit("Telegram no aceptó el mensaje: " + det)


# ---------------------------------------------- veredictos de las figuras ----
def veredictos(ident):
    """{tipo de figura: 'favor' | 'contra' | 'nada'}: 'favor' o 'contra' solo si alguna medición de
    esa figura supera la corrección por pruebas múltiples."""
    out = {}
    for f in experimento(ident).get("figuras", []):
        firmes = [p["valor"] for p in f["puntos"] if p.get("sig_fdr")]
        out[f["tipo"]] = ("contra" if sum(firmes) < 0 else "favor") if firmes else "nada"
    return out


EMOJI = {"favor": "🟢", "contra": "🔴", "nada": "⚪"}


def leyenda(ident, vd):
    import figuras
    if not vd:
        return "Veredicto histórico no disponible hoy."
    favor = [figuras.FIGURAS[t][0] for t, v in vd.items() if v == "favor"]
    contra = [figuras.FIGURAS[t][0] for t, v in vd.items() if v == "contra"]
    if not favor and not contra:
        return "Medido en nuestro histórico, ninguna figura anticipa nada que no explique el azar."
    return ("Medido en nuestro histórico: " +
            ("con ventaja 🟢 " + ", ".join(favor) if favor else "ninguna figura con ventaja") +
            (". 🔴 " + ", ".join(contra) + ": el precio tendió a ir al contrario" if contra else "") +
            ". ⚪ Las demás no se distinguen del azar.")
