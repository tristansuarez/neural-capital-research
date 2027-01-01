import json, re, time, pickle, os, requests, yfinance as yf
os.makedirs("grabacion", exist_ok=True)
# 1) archivo publico del canal
msgs, before = {}, None
for _ in range(80):
    u = "https://t.me/s/neural_capital_research" + (f"?before={before}" if before else "")
    h = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
    ids = [int(x) for x in re.findall(r'data-post="neural_capital_research/(\d+)"', h)]
    for b in re.split(r'(?=<div class="tgme_widget_message_wrap)', h):
        m = re.search(r'data-post="neural_capital_research/(\d+)"', b)
        if not m: continue
        f = re.search(r'<time datetime="([^"]+)"', b)
        t = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', b, re.S)
        msgs[int(m.group(1))] = {"fecha": f.group(1) if f else None, "html": t.group(1) if t else ""}
    if not ids or min(ids) == before or min(ids) <= 1: break
    before = min(ids); time.sleep(0.7)
json.dump(msgs, open("grabacion/telegram.json", "w"), ensure_ascii=False)
print("mensajes:", len(msgs), min(msgs, default=None), max(msgs, default=None))
# 2) fundamentales con su divisa
camp = ["currency","financialCurrency","regularMarketPrice","marketCap","enterpriseValue","totalDebt","totalCash","ebitda","freeCashflow","operatingCashflow","priceToBook","bookValue","sharesOutstanding","longName","quoteType"]
tk = [l.strip() for l in open("mineras_universo.txt") if l.strip() and not l.startswith("#")]
fun = {}
for t in tk:
    try: i = yf.Ticker(t).info; fun[t] = {c: i.get(c) for c in camp}
    except Exception as e: fun[t] = {"error": str(e)[:150]}
    print(t, fun[t])
json.dump(fun, open("grabacion/fundamentales.json", "w"))
for n, t in {"mineras": sorted(set(tk + ["GDX","GDXJ","GLD","SPY","TLT","XLU","XLP","CL=F","^IRX","ZARUSD=X","CADUSD=X","AUDUSD=X"]))}.items():
    pickle.dump(yf.download(t, start="2026-06-01", auto_adjust=True, progress=False, group_by="ticker"), open(f"grabacion/_{n}_aj.pkl","wb"), protocol=4)
    pickle.dump(yf.download(t, start="2026-06-01", auto_adjust=False, actions=True, progress=False, group_by="ticker"), open(f"grabacion/_{n}_sin.pkl","wb"), protocol=4)
