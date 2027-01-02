"""
avisos.py — Lo común a los registros y al canal de Telegram.
============================================================
  - En ensayo no se escribe ni se envía nada.
  - Al canal solo escribe radar.py, una vez por semana como mucho.
  - Las cifras de los mensajes salen de resultados.json: nada de números escritos a mano.
"""
from __future__ import annotations
import csv
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

WEB = "https://tristansuarez.github.io/neural-capital-research"
REAL = False          # lo activa cada guion con --guardar o --enviar


def ahora():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def num(x, dec=1, signo=True):
    """Número a la española: 1234.5 -> +1.234,5"""
    x = round(float(x), dec) + 0.0                       # sin «−0,0»
    s = f"{x:+,.{dec}f}" if signo and x else f"{x:,.{dec}f}"
    return s.replace(",", "·").replace(".", ",").replace("·", ".").replace("-", "−")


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


# ------------------------------------------------------------- Telegram ----
def telegram(metodo, **datos):
    """Llama a la API del bot. Devuelve (ok, respuesta o motivo del fallo)."""
    url = f"https://api.telegram.org/bot{os.environ.get('TELEGRAM_TOKEN', '')}/{metodo}"
    datos = {"chat_id": os.environ.get("TELEGRAM_CHANNEL", ""), **datos}
    try:
        with urllib.request.urlopen(url, data=urllib.parse.urlencode(datos).encode(), timeout=30) as r:
            return True, json.loads(r.read().decode()).get("result")
    except urllib.error.HTTPError as e:
        try:
            return False, f"{e.code}: {json.loads(e.read().decode()).get('description', '')}"
        except Exception:
            return False, f"HTTP {e.code}"
    except Exception as e:
        return False, type(e).__name__          # sin detalle: el mensaje podría llevar la URL con el token


def publicar(texto, html=False):
    """Manda el mensaje (o lo imprime, en ensayo), sin sonido si en España es de noche. Si Telegram
    falla, la ejecución sale en rojo."""
    if not REAL:
        print("--- ENSAYO ---\n" + texto)
        return
    noche = not 9 <= dt.datetime.now(ZoneInfo("Europe/Madrid")).hour < 22
    ok, det = telegram("sendMessage", text=texto, disable_web_page_preview="true", disable_notification=str(noche).lower(), **({"parse_mode": "HTML"} if html else {}))
    print("Telegram:", "publicado" if ok else f"FALLO: {det}")
    if not ok:
        raise SystemExit(f"Telegram no aceptó el mensaje: {det}")
