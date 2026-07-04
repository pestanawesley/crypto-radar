# -*- coding: utf-8 -*-
"""Radar Cripto — app local (Python puro, zero dependencia).
Sobe um servidor local, puxa dado REAL da Crypto.com (REST publica) e mostra:
  /            -> radar de oportunidades (mercado ao vivo) + escolha de ativo
  /estudos     -> ficha day trade (candles 1h) de cada ativo liquido
  /grafico?a=X -> estudo SWING (diario) + DAY TRADE (1h) do ativo X + VEREDITO

REGRA DE OURO: o codigo calcula os numeros; nada e inventado.
Isto e LEITURA de dados / educativo. NAO executa ordem e NAO e recomendacao
de investimento. Quem decide e executa e o usuario.
"""
import urllib.request, json, statistics as st, datetime, webbrowser, threading, socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = 5077
API = "https://api.crypto.com/exchange/v1/public"
MIN_VOL_USD = 100_000
NOMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "XRP": "XRP",
         "ADA": "Cardano", "DOGE": "Dogecoin", "AVAX": "Avalanche", "LTC": "Litecoin",
         "LINK": "Chainlink", "DOT": "Polkadot", "SHIB": "Shiba Inu", "NEAR": "Near",
         "SUI": "Sui", "AAVE": "Aave", "ARB": "Arbitrum", "XLM": "Stellar",
         "HBAR": "Hedera", "TAO": "Bittensor", "CRO": "Cronos"}
# stablecoins (valem ~US$1, nao oscilam) — nao servem pra estudo de trade
STABLES = {"USDT", "USDC", "USD", "DAI", "TUSD", "FDUSD", "USDD", "PYUSD", "EURR",
           "GUSD", "USDP", "BUSD", "USDG", "RLUSD", "EURC", "USDE"}

# ---------------- dados ----------------
def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "radar-cripto/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)

def tickers():
    d = _get(f"{API}/get-tickers")["result"]["data"]
    best = {}
    for t in d:
        name = t.get("i", "")
        if "PERP" in name or "-" in name or "_" not in name: continue
        base, q = name.rsplit("_", 1)          # "BTC_USD" -> ("BTC","USD")
        if q not in ("USD", "USDT") or not base or base in STABLES: continue
        try:
            last = float(t["a"]); hi = float(t["h"]); lo = float(t["l"])
            chg = float(t.get("c", 0)); vv = float(t.get("vv", 0))
        except (ValueError, KeyError, TypeError): continue
        if last <= 0 or hi <= 0 or vv < MIN_VOL_USD: continue
        rng = hi - lo
        rec = {"s": base, "q": q, "last": last, "hi": hi, "lo": lo,
               "chg": chg*100, "vol": vv, "pos": (last-lo)/rng*100 if rng > 0 else 50}
        if base not in best or vv > best[base]["vol"]:
            best[base] = rec
    return sorted(best.values(), key=lambda r: r["vol"], reverse=True)

def candles(base, quote, count=49, tf="1h"):
    for q in [quote, "USDT" if quote == "USD" else "USD"]:
        try:
            d = _get(f"{API}/get-candlestick?instrument_name={base}_{q}&timeframe={tf}&count={count}")["result"]["data"]
            if d and len(d) >= 20:
                d.sort(key=lambda x: x["t"])
                return d, q
        except Exception: continue
    return None, None

def ohlc(d):
    return ([float(x["o"]) for x in d], [float(x["h"]) for x in d],
            [float(x["l"]) for x in d], [float(x["c"]) for x in d], [float(x["v"]) for x in d])

# ---------------- indicadores ----------------
def _sma(a, w):
    return [sum(a[max(0, i-w+1):i+1])/len(a[max(0, i-w+1):i+1]) for i in range(len(a))]

def _rsi_ser(c, p=14):
    out = [50]*len(c)
    for i in range(p, len(c)):
        w = [c[k]/c[k-1]-1 for k in range(i-p+1, i+1)]
        ag = sum(max(0, x) for x in w)/p; al = sum(max(0, -x) for x in w)/p
        out[i] = 100 if al == 0 else 100-100/(1+ag/al)
    return out

def analisa(O, H, L, C, V):
    """Métricas de um horizonte (serve p/ diario=swing e 1h=day trade)."""
    n = len(C); px = C[-1]
    smaS = _sma(C, 12); smaL = _sma(C, 24)
    rsiser = _rsi_ser(C); rsi = rsiser[-1]
    R = max(H); S = min(L); ret = (px/C[0]-1)*100
    pos = (px-S)/(R-S)*100 if R > S else 50
    dS = (px-S)/px*100; dR = (R-px)/px*100
    rets = [C[i]/C[i-1]-1 for i in range(1, n)]
    volat = st.pstdev(rets)*100 if len(rets) > 1 else 0
    vx = (sum(V[-6:])/6)/(sum(V)/n) if sum(V) else 1
    trend = "alta" if px > smaS[-1] > smaL[-1] else ("baixa" if px < smaS[-1] < smaL[-1] else "lateral")
    return {"n": n, "px": px, "smaS": smaS, "smaL": smaL, "rsiser": rsiser, "rsi": rsi,
            "R": R, "S": S, "ret": ret, "pos": pos, "dS": dS, "dR": dR, "volat": volat,
            "vx": vx, "trend": trend, "O": O, "H": H, "L": L, "C": C}

def estudo(base, quote):
    d, q = candles(base, quote, 49, "1h")
    if not d: return None
    O, H, L, C, V = ohlc(d)
    a = analisa(O, H, L, C, V)
    rsi, pos, vx, trend = a["rsi"], a["pos"], a["vx"], a["trend"]
    if rsi >= 70 and pos >= 80: setup, sc = "esticado (sobrecompra)", -2
    elif rsi <= 30 and vx > 1.2: setup, sc = "sobrevendido c/ volume", 3
    elif rsi <= 35: setup, sc = "sobrevendido", 2
    elif pos >= 85 and vx > 1.3 and trend == "alta": setup, sc = "rompimento c/ volume", 2
    elif trend == "alta" and 40 <= rsi <= 65: setup, sc = "alta saudavel", 1
    elif trend == "baixa": setup, sc = "tendencia de baixa", -1
    else: setup, sc = "lateral", 0
    a.update({"s": base, "q": q, "setup": setup, "sc": sc, "spark": [round(x, 8) for x in C[-24:]]})
    return a

# ---------------- veredito (confluencia dos 2 horizontes) ----------------
def veredito(sw, dt):
    arw = {"alta": "⬆️", "baixa": "⬇️", "lateral": "➡️"}
    head = f'Swing {arw[sw["trend"]]} {sw["trend"]}  &middot;  Day trade {arw[dt["trend"]]} {dt["trend"]}'
    st_, dtt = sw["trend"], dt["trend"]
    if st_ == "alta" and dtt == "alta":
        if dt["rsi"] >= 70:
            t = "Alta nos dois horizontes — mas o curto prazo esta ESTICADO."
            d = (f'Quadro maior e curto prazo sobem juntos (bom sinal de fundo), porem o RSI de 1h esta em {dt["rsi"]:.0f} '
                 f'(sobrecompra). Pela teoria, entrar agora e comprar no topo do repique; um recuo ate o suporte de 1h '
                 f'(${fmt(dt["S"])}) daria entrada com menos risco.'); c = "vneu"
        else:
            t = "✅ CONFLUENCIA DE ALTA — os dois horizontes apontam pra cima."
            d = (f'O cenario mais favoravel da teoria: quadro maior e curto prazo alinhados (operar a favor da mare). '
                 f'Referencias — suporte ${fmt(dt["S"])} (1h) / ${fmt(sw["S"])} (diario); '
                 f'resistencia ${fmt(dt["R"])} (1h) / ${fmt(sw["R"])} (diario).'); c = "vpos"
    elif st_ == "alta" and dtt == "lateral":
        t = "Tendencia maior de ALTA, curto prazo de lado (respiro)."
        d = (f'O fundo e comprador, mas o 1h esta consolidando. Pela teoria, romper o teto de 1h (${fmt(dt["R"])}) '
             f'confirmaria a retomada; perder o suporte (${fmt(dt["S"])}) pediria cautela.'); c = "vneu"
    elif st_ == "alta" and dtt == "baixa":
        t = "ALTA no quadro maior, mas o curto prazo esta CAINDO."
        d = (f'Costuma ser lido como um desconto dentro da tendencia de alta — MAS tambem pode ser o inicio de uma '
             f'reversao. Quem decide e o suporte diario (${fmt(sw["S"])}): segurou = alta continua; perdeu = vira o jogo.'); c = "vneu"
    elif st_ == "lateral" and dtt == "alta":
        t = "Quadro maior SEM direcao, curto prazo subindo."
        d = ("Pode ser so um repique de curto prazo, sem tendencia de fundo pra sustentar. Menos confiavel — a teoria "
             "da mais peso quando os dois horizontes concordam."); c = "vneu"
    elif st_ == "baixa" and dtt in ("alta", "lateral"):
        t = "⚠️ Tendencia maior de BAIXA, curto prazo repicando."
        d = (f'Comprar aqui e ir CONTRA a mare principal — a teoria classifica como risco alto (repique em tendencia de '
             f'baixa costuma ser vendido). So mudaria com o rompimento da resistencia diaria (${fmt(sw["R"])}).'); c = "vneg"
    elif st_ == "baixa" and dtt == "baixa":
        t = "⛔ CONFLUENCIA DE BAIXA — os dois horizontes apontam pra baixo."
        d = ("Os dois quadros caem juntos. A teoria diz evitar compra; e o cenario que quem opera vendido (short) "
             "procura. Esperar sinal de fundo antes de pensar em compra."); c = "vneg"
    else:
        t = "Sem direcao clara — mercado indeciso."
        d = ("Horizontes de lado ou divergentes, sem tendencia definida. A teoria sugere esperar o mercado escolher um "
             "lado antes de agir."); c = "vneu"
    # --- modificador de VOLUME (confirma ou enfraquece o movimento) ---
    vxd, vxs = dt["vx"], sw["vx"]
    subindo = dt["trend"] == "alta" or sw["trend"] == "alta"
    if vxd >= 1.3:
        vol = f'📊 <b>Volume confirma:</b> as ultimas horas tem {vxd:.1f}x o volume medio — movimento com conviccao.'
    elif vxd < 0.8:
        vol = f'📊 <b>Volume fraco</b> ({vxd:.1f}x a media): pouca conviccao atras do movimento — atencao a sinal falso.'
        if c == "vpos": c = "vneu"   # alta sem volume nao merece o verde forte
    else:
        vol = f'📊 <b>Volume normal</b> ({vxd:.1f}x a media no 1h).'
    if vxs >= 1.3 and subindo:
        vol += f' No diario o volume tambem esta forte ({vxs:.1f}x) — reforca o quadro maior.'
    d = d + " " + vol
    return head, t, d, c

# ---------------- formato / layout ----------------
def fmt(v): return f"{v:,.2f}" if v >= 1 else f"{v:.4f}"
def gen(): return datetime.datetime.utcnow().strftime("%d/%m/%Y %H:%M UTC")

CSS = """
:root{--bg:#0b0e14;--card:#151a23;--card2:#1c2230;--line:#232a38;--txt:#e6e9ef;--dim:#8a93a6;--up:#26c281;--down:#ff5c5c;--acc:#4c8dff;--warn:#e6b800}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--txt);font:14px/1.55 -apple-system,Segoe UI,Roboto,sans-serif;padding:18px;max-width:1080px;margin:0 auto}
a{color:var(--acc);text-decoration:none}
h1{font-size:21px;letter-spacing:-.3px}
.sub{color:var(--dim);font-size:12.5px;margin-top:3px}
.nav{display:flex;gap:8px;margin:14px 0;flex-wrap:wrap}
.nav a{background:var(--card);border:1px solid var(--line);border-radius:9px;padding:8px 14px;font-size:13px;font-weight:600;color:var(--txt)}
.nav a.on{background:var(--acc);color:#fff;border-color:var(--acc)}
.warn{background:#221a10;border:1px solid #4a3a1a;color:#f0c674;border-radius:10px;padding:11px 14px;font-size:12.5px;margin:14px 0;line-height:1.55}
.up{color:var(--up)}.down{color:var(--down)}
form{display:flex;gap:8px;margin:14px 0;flex-wrap:wrap}
input{background:var(--card);border:1px solid var(--line);border-radius:9px;padding:9px 13px;color:var(--txt);font-size:14px;width:150px;text-transform:uppercase}
button{background:var(--acc);border:0;border-radius:9px;padding:9px 18px;color:#fff;font-weight:700;font-size:14px;cursor:pointer}
.chips{display:flex;gap:7px;flex-wrap:wrap;margin:10px 0}
.chip{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:5px 13px;font-size:13px;font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:11px;margin:14px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 15px}
.kpi .lbl{color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:.4px}
.kpi .val{font-size:21px;font-weight:700;margin-top:3px}
table{width:100%;border-collapse:collapse;font-size:13px;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{padding:9px 14px;text-align:right;white-space:nowrap}
th{color:var(--dim);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.4px}
td:first-child,th:first-child{text-align:left}
tbody tr{border-top:1px solid var(--line)}tbody tr:hover{background:var(--card2)}
.sym{font-weight:700}
.panel{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media(max-width:760px){.panel{grid-template-columns:1fr}}
.box{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:12px 0}
.box h2{font-size:14px;margin-bottom:8px}.box p{margin:6px 0;color:#d3d8e2}.box b{color:#fff}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px;margin:12px 0}
.c{background:var(--card2);border-radius:10px;padding:11px 13px}
.c .k{color:var(--dim);font-size:10.5px;text-transform:uppercase}.c .v{font-size:16px;font-weight:700;margin-top:2px}
.tag{font-size:11px;padding:3px 9px;border-radius:20px;font-weight:600}
.t3{background:rgba(38,194,129,.15);color:var(--up)}.t2{background:rgba(38,194,129,.1);color:var(--up)}
.t1{background:rgba(76,141,255,.12);color:var(--acc)}.t0{background:#252b38;color:var(--dim)}
.tm1{background:rgba(255,92,92,.1);color:var(--down)}.tm2{background:rgba(255,92,92,.16);color:var(--down)}
.verd{border-radius:12px;padding:16px 18px;margin:14px 0;border:1px solid}
.verd .pl{font-size:12.5px;color:var(--dim);margin-bottom:7px;font-weight:600;letter-spacing:.3px}
.verd h2{font-size:17px;margin-bottom:7px}.verd p{color:#d7dbe4;font-size:13.5px;line-height:1.6}
.vpos{background:rgba(38,194,129,.08);border-color:rgba(38,194,129,.45)}.vpos h2{color:var(--up)}
.vneg{background:rgba(255,92,92,.08);border-color:rgba(255,92,92,.45)}.vneg h2{color:var(--down)}
.vneu{background:rgba(230,184,0,.07);border-color:rgba(230,184,0,.4)}.vneu h2{color:var(--warn)}
.gt{font-size:13px;font-weight:700;margin:2px 0 6px;color:var(--dim)}
"""

def page(title, body):
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>{CSS}</style></head><body>{body}
<div class="warn">⚠️ <b>Leitura de dados / educativo — nao e recomendacao de investimento.</b> Os numeros sao reais e calculados, mas o mercado nao tem garantia. Cripto e day trade sao de altissimo risco. Voce decide e voce executa a ordem.</div>
</body></html>"""

def nav(active):
    it = [("/", "Radar"), ("/estudos", "Estudos (day trade)")]
    s = "".join(f'<a href="{h}" class="{"on" if h==active else ""}">{n}</a>' for h, n in it)
    return f'<div class="nav">{s}</div>'

def spark_svg(a, up):
    if not a or len(a) < 2: return ""
    w, h = 110, 28; mn, mx = min(a), max(a); r = mx-mn or 1
    pts = " ".join(f"{i/(len(a)-1)*w:.1f},{h-(v-mn)/r*h:.1f}" for i, v in enumerate(a))
    col = "var(--up)" if up else "var(--down)"
    return f'<svg width="{w}" height="{h}"><polyline fill="none" stroke="{col}" stroke-width="1.5" points="{pts}"/></svg>'

def chart_svg(an):
    O, H, L, C = an["O"], an["H"], an["L"], an["C"]; n = an["n"]; px = an["px"]
    smaS, smaL, RSI = an["smaS"], an["smaL"], an["rsiser"]; R, S = an["R"], an["S"]
    W, PH, RH, ML, MR, MT, GAP = 920, 300, 80, 8, 80, 12, 24
    plotW = W-ML-MR; step = plotW/(n-1); cw = max(2, step*0.6)
    pmin = min(L)*0.997; pmax = max(H)*1.003
    xf = lambda i: ML+i*step
    yP = lambda v: MT+(pmax-v)/(pmax-pmin)*PH
    rt = MT+PH+GAP; yR = lambda v: rt+(100-v)/100*RH
    sv = []
    for k in range(5):
        v = pmin+(pmax-pmin)*k/4; yy = yP(v)
        sv.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+plotW}" y2="{yy:.1f}" stroke="#1c2230"/>')
        sv.append(f'<text x="{ML+plotW+6}" y="{yy+3:.1f}" fill="#8a93a6" font-size="11">${fmt(v)}</text>')
    for i in range(n):
        up = C[i] >= O[i]; col = "#26c281" if up else "#ff5c5c"; cx = xf(i)
        sv.append(f'<line x1="{cx:.1f}" y1="{yP(H[i]):.1f}" x2="{cx:.1f}" y2="{yP(L[i]):.1f}" stroke="{col}"/>')
        top = yP(max(O[i], C[i])); h = max(1, yP(min(O[i], C[i]))-top)
        sv.append(f'<rect x="{cx-cw/2:.1f}" y="{top:.1f}" width="{cw:.1f}" height="{h:.1f}" fill="{col}"/>')
    for a, col in [(smaS, "#4c8dff"), (smaL, "#e6b800")]:
        sv.append(f'<polyline fill="none" stroke="{col}" stroke-width="1.7" opacity="0.9" points="{" ".join(f"{xf(i):.1f},{yP(a[i]):.1f}" for i in range(n))}"/>')
    for val, col, lab in [(R, "#ff5c5c", "TETO"), (S, "#26c281", "PISO")]:
        yy = yP(val)
        sv.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+plotW}" y2="{yy:.1f}" stroke="{col}" stroke-width="1.3" stroke-dasharray="6 4" opacity="0.85"/>')
        sv.append(f'<text x="{ML+6}" y="{yy-5:.1f}" fill="{col}" font-size="11" font-weight="700">{lab} ${fmt(val)}</text>')
    yy = yP(px)
    sv.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+plotW}" y2="{yy:.1f}" stroke="#e6e9ef" stroke-dasharray="2 3" opacity="0.6"/>')
    sv.append(f'<text x="{ML+plotW+6}" y="{yy+3:.1f}" fill="#e6e9ef" font-size="11" font-weight="700">${fmt(px)}</text>')
    sv.append(f'<rect x="{ML}" y="{rt}" width="{plotW}" height="{RH}" fill="#0f131b" stroke="#1c2230"/>')
    for lvl, col in [(70, "#ff5c5c"), (30, "#26c281")]:
        yy = yR(lvl)
        sv.append(f'<line x1="{ML}" y1="{yy:.1f}" x2="{ML+plotW}" y2="{yy:.1f}" stroke="{col}" stroke-dasharray="4 4" opacity="0.5"/>')
        sv.append(f'<text x="{ML+plotW+6}" y="{yy+3:.1f}" fill="{col}" font-size="10">{lvl}</text>')
    sv.append(f'<polyline fill="none" stroke="#b48cff" stroke-width="1.6" points="{" ".join(f"{xf(i):.1f},{yR(RSI[i]):.1f}" for i in range(n))}"/>')
    sv.append(f'<text x="{ML}" y="{rt-6}" fill="#8a93a6" font-size="11">RSI</text>')
    return f'<svg viewBox="0 0 {W} {rt+RH+8}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI,sans-serif">{"".join(sv)}</svg>'

def mini_cards(a):
    tl = {"alta": '🟢 alta', "baixa": '🔴 baixa', "lateral": '⚪ lateral'}[a["trend"]]
    rc = "down" if a["rsi"] >= 70 else "up" if a["rsi"] <= 30 else ""
    return (f'<div class="cards">'
            f'<div class="c"><div class="k">Tendencia</div><div class="v">{tl}</div></div>'
            f'<div class="c"><div class="k">RSI</div><div class="v {rc}">{a["rsi"]:.0f}</div></div>'
            f'<div class="c"><div class="k">Piso</div><div class="v up">${fmt(a["S"])}</div></div>'
            f'<div class="c"><div class="k">Teto</div><div class="v down">${fmt(a["R"])}</div></div>'
            f'<div class="c"><div class="k">Volume</div><div class="v {"up" if a["vx"]>1.2 else ""}">{a["vx"]:.1f}x</div></div>'
            f'<div class="c"><div class="k">Retorno</div><div class="v {"up" if a["ret"]>=0 else "down"}">{"+" if a["ret"]>=0 else ""}{a["ret"]:.1f}%</div></div>'
            f'</div>')

LEG = ('<div class="sub" style="margin-top:8px">🟩 alta &middot; 🟥 baixa &middot; '
       '<span style="color:#4c8dff">━</span> media curta &middot; <span style="color:#e6b800">━</span> media longa &middot; '
       '<span style="color:#ff5c5c">┄</span> teto &middot; <span style="color:#26c281">┄</span> piso &middot; RSI embaixo</div>')

# ---------------- paginas ----------------
def home():
    data = tickers()
    total = len(data); alta = sum(1 for r in data if r["chg"] > 0)
    pct = alta/total*100 if total else 0
    btc = next((r for r in data if r["s"] == "BTC"), None)
    byc = sorted(data, key=lambda r: r["chg"], reverse=True)
    def rows(lst):
        return "".join(
            f'<tr onclick="location.href=\'/grafico?a={r["s"]}\'" style="cursor:pointer"><td class="sym">{r["s"]}</td>'
            f'<td>${fmt(r["last"])}</td><td class="{ "up" if r["chg"]>=0 else "down"}">{"+" if r["chg"]>=0 else ""}{r["chg"]:.1f}%</td>'
            f'<td>${r["vol"]/1e6:.1f}M</td></tr>' for r in lst)
    chips = "".join(f'<a class="chip" href="/grafico?a={r["s"]}">{r["s"]}</a>' for r in data[:16])
    body = f"""<h1>Radar Cripto <span style="color:var(--dim);font-weight:400">/ mercado ao vivo</span></h1>
<div class="sub">{gen()} &middot; {total} ativos liquidos (&ge; US$100k/24h) &middot; dado real Crypto.com</div>
{nav("/")}
<div class="kpis">
<div class="kpi"><div class="lbl">Sentimento</div><div class="val {"up" if pct>=50 else "down"}">{pct:.0f}% em alta</div></div>
{f'<div class="kpi"><div class="lbl">Bitcoin</div><div class="val">${fmt(btc["last"])}</div></div>' if btc else ''}
<div class="kpi"><div class="lbl">Ativos</div><div class="val">{total}</div></div>
<div class="kpi"><div class="lbl">Subindo / caindo</div><div class="val"><span class="up">{alta}</span> / <span class="down">{total-alta}</span></div></div>
</div>
<form action="/grafico" method="get">
<input name="a" placeholder="ex: BTC, SOL, ADA" autofocus>
<button>Ver estudo completo</button></form>
<div class="chips">{chips}</div>
<div class="panel">
<div><h2 style="font-size:14px;margin:8px 0">🟢 Maiores altas</h2><table><thead><tr><th>Ativo</th><th>Preco</th><th>24h</th><th>Vol</th></tr></thead><tbody>{rows(byc[:12])}</tbody></table></div>
<div><h2 style="font-size:14px;margin:8px 0">🔴 Maiores quedas</h2><table><thead><tr><th>Ativo</th><th>Preco</th><th>24h</th><th>Vol</th></tr></thead><tbody>{rows(byc[-12:][::-1])}</tbody></table></div>
</div>
<p class="sub" style="margin-top:12px">Clique num ativo (ou digite acima) pra abrir o estudo Swing + Day trade com veredito.</p>"""
    return page("Radar Cripto", body)

def estudos_page():
    data = tickers()
    studies = [s for s in (estudo(r["s"], r["q"]) for r in data) if s]
    studies.sort(key=lambda s: s["sc"], reverse=True)
    def cls(sc): return "t"+("m"+str(-sc) if sc < 0 else str(sc))
    rows = "".join(
        f'<tr onclick="location.href=\'/grafico?a={s["s"]}\'" style="cursor:pointer"><td class="sym">{s["s"]}</td>'
        f'<td><span class="tag {cls(s["sc"])}">{s["setup"]}</span></td>'
        f'<td>${fmt(s["px"])}</td>'
        f'<td class="{ "up" if s["ret"]>=0 else "down"}">{"+" if s["ret"]>=0 else ""}{s["ret"]:.1f}%</td>'
        f'<td>{s["trend"]}</td><td>{s["rsi"]:.0f}</td>'
        f'<td>{spark_svg(s["spark"], s["ret"]>=0)}</td></tr>' for s in studies)
    body = f"""<h1>Estudos <span style="color:var(--dim);font-weight:400">/ day trade &middot; candles 1h</span></h1>
<div class="sub">{gen()} &middot; {len(studies)} ativos &middot; ordenados por sinal mais interessante</div>
{nav("/estudos")}
<table><thead><tr><th>Ativo</th><th>Sinal</th><th>Preco</th><th>Ret 48h</th><th>Tend.</th><th>RSI</th><th>24h</th></tr></thead>
<tbody>{rows}</tbody></table>
<div class="box"><h2>Legenda</h2>
<p><span class="tag t3">sobrevendido c/ volume</span> caiu e o volume subiu &middot; <span class="tag tm2">esticado</span> subiu demais, risco de correcao &middot; <span class="tag t1">alta saudavel</span> tendencia boa sem exagero &middot; <span class="tag tm1">baixa</span> em queda.</p>
<p class="sub">Clique no ativo pra ver o estudo completo (swing + day trade + veredito).</p></div>"""
    return page("Estudos Cripto", body)

def grafico_page(ativo):
    ativo = (ativo or "BTC").upper().strip()
    if ativo in STABLES:
        return page("Estudo", f'<h1>{ativo} e uma stablecoin</h1>{nav("")}<p class="sub">{ativo} vale sempre ~US$1 (atrelada ao dolar), entao nao oscila e nao ha grafico/estudo de trade pra ela. Escolha uma cripto de verdade — BTC, ETH, SOL, ADA...</p><p style="margin-top:10px"><a href="/">← voltar ao radar</a></p>')
    ddt, q = candles(ativo, "USD", 120, "1h")
    if not ddt:
        return page("Estudo", f'<h1>Ativo "{ativo}" nao encontrado</h1>{nav("")}<p class="sub">Tente outro ticker (ex: BTC, ETH, SOL) com liquidez na Crypto.com.</p>')
    dsw, _ = candles(ativo, q, 60, "1D")
    nome = NOMES.get(ativo, ativo)
    dt = analisa(*ohlc(ddt))
    sw = analisa(*ohlc(dsw)) if dsw else dt
    px = dt["px"]; ret5 = dt["ret"]
    vhead, vt, vd, vc = veredito(sw, dt)
    swin = f"""<div class="box"><div class="gt">📅 SWING — grafico diario (~60 dias)</div>{chart_svg(sw)}{LEG}{mini_cards(sw)}</div>""" if dsw else '<div class="box"><div class="sub">Sem historico diario suficiente pra swing.</div></div>'
    body = f"""<h1>{nome} <span style="color:var(--dim);font-weight:400">/ {ativo} &middot; swing + day trade</span></h1>
<div class="sub">{gen()} &middot; dado real Crypto.com</div>
{nav("")}
<div style="display:flex;gap:16px;align-items:baseline;margin:8px 0"><span style="font-size:27px;font-weight:800">${fmt(px)}</span>
<span class="{ "up" if ret5>=0 else "down"}">{"+" if ret5>=0 else ""}{ret5:.1f}% (5d)</span></div>

<div class="verd {vc}"><div class="pl">VEREDITO — {vhead}</div><h2>{vt}</h2><p>{vd}</p>
<p class="sub" style="margin-top:9px">Isto e sintese do que os <b>dados</b> mostram nos dois horizontes — nao e ordem de compra/venda. A decisao e o risco sao seus.</p></div>

{swin}
<div class="box"><div class="gt">⚡ DAY TRADE — grafico de 1 hora (~5 dias)</div>{chart_svg(dt)}{LEG}{mini_cards(dt)}</div>

<div class="box"><h2>📖 Como ler (pra leigo)</h2>
<p>O <b>swing</b> (diario) e o <b>quadro grande</b>: pra onde a moeda vai em dias/semanas. O <b>day trade</b> (1h) e o <b>curto prazo</b>: o que ta rolando agora, no intraday.</p>
<p>Em cada grafico: <b>vela</b> verde subiu / vermelha caiu; <b>linhas curvas</b> sao medias; <b>TETO</b> e onde travou de subir e <b>PISO</b> onde parou de cair. O <b>RSI</b> (embaixo) mede forca — &gt;70 esticado, &lt;30 sobrevendido.</p>
<p>O <b>VEREDITO</b> la em cima cruza os dois: quando os dois horizontes concordam, a leitura e mais forte; quando brigam, e sinal de cautela.</p></div>
<div class="box"><h2>🎯 Teoria de entrada e saida (educativo, NAO e ordem)</h2>
<ul style="margin-left:20px">
<li><b>Compra</b> costuma ser observada perto do <b class="up">PISO</b> (day trade ${fmt(dt["S"])}).</li>
<li><b>Venda / realizar</b> perto do <b class="down">TETO</b> (day trade ${fmt(dt["R"])}).</li>
<li><b>Protecao (stop):</b> saida abaixo do piso, pra limitar perda se a ideia falhar.</li>
<li>Nivel e probabilidade, nao garantia — preco rompe teto/piso o tempo todo.</li>
</ul></div>"""
    return page(f"Estudo {ativo}", body)

# ---------------- servidor ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, html, code=200):
        b = html.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); qs = parse_qs(u.query)
        try:
            if u.path == "/": self._send(home())
            elif u.path == "/estudos": self._send(estudos_page())
            elif u.path == "/grafico": self._send(grafico_page(qs.get("a", [""])[0]))
            elif u.path == "/favicon.ico": self._send("", 204)
            else: self._send(page("404", '<h1>Pagina nao encontrada</h1><a href="/">Voltar ao radar</a>'), 404)
        except Exception as e:
            self._send(page("Erro", f'<h1>Ops, erro ao puxar dados</h1><p class="sub">{type(e).__name__}: {e}</p><a href="/">Tentar de novo</a>'), 500)

def porta_livre(p):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try: s.bind(("127.0.0.1", p)); return True
    except OSError: return False
    finally: s.close()

if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}/"
    if not porta_livre(PORT):
        print("App ja esta rodando. Abrindo no navegador..."); webbrowser.open(url)
    else:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        print("=" * 46)
        print("  RADAR CRIPTO rodando em", url)
        print("  Feche esta janela para PARAR o app.")
        print("=" * 46)
        ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
