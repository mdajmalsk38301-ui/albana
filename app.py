"""Albana 40 Chor API. Reads the files the daily job commits to this repo, so it needs no database."""
import json, os, time
from flask import Flask, jsonify, request, abort
from albana import memory, portfolio, rank, drafts, personalities

app = Flask(__name__)
KEY = os.environ.get("ALBANA_KEY", "")                      # set the same value in the website's admin so only it can call
ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "https://www.stockscopes.in,https://app.stockscopes.in,https://stockscopes.in").split(",") if o.strip()]
_cache = {"t": 0, "latest": None, "mt": 0}
_hits = {}

def latest():
    p = os.path.join(memory.DATA, "latest.json")
    try: mt = os.path.getmtime(p)
    except OSError: return None
    if _cache["latest"] is None or mt != _cache["mt"]:
        with open(p) as f: _cache["latest"] = json.load(f)
        _cache["mt"] = mt
    return _cache["latest"]

def compact_today(L): return {"date": L["date"], "regime": L["regime"], "s": {k: [v["score"], v["lean"][0], v["price"], v["sector"], v["agree"], v["rsi"]] for k, v in L["stocks"].items()}}

@app.before_request
def guard():
    if request.path == "/health" or request.method == "OPTIONS": return
    if KEY and request.headers.get("X-Albana-Key") != KEY: abort(401)
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(); now = time.time()
    q = [t for t in _hits.get(ip, []) if now - t < 60]
    if len(q) >= 60: abort(429)
    q.append(now); _hits[ip] = q
    if len(_hits) > 5000: _hits.clear()

@app.after_request
def cors(r):
    o = request.headers.get("Origin", "")
    if o in ORIGINS: r.headers["Access-Control-Allow-Origin"] = o; r.headers["Vary"] = "Origin"
    r.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Albana-Key"; r.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    r.headers["Cache-Control"] = "public, max-age=300"
    return r

@app.errorhandler(401)
def e401(e): return jsonify(error="Missing or wrong key"), 401
@app.errorhandler(429)
def e429(e): return jsonify(error="Too many requests. Wait a minute."), 429

@app.get("/health")
def health():
    L = latest(); return jsonify(ok=True, last_reading=L["date"] if L else None)

@app.get("/v1/today")
def today():
    L = latest()
    if not L: return jsonify(error="No reading saved yet"), 503
    st = L["stocks"]; pos = sorted((k for k, v in st.items() if v["lean"] == "Positive"), key=lambda k: -st[k]["score"])
    cau = sorted((k for k, v in st.items() if v["lean"] == "Cautious"), key=lambda k: st[k]["score"])
    conf = [{"symbol": k, "conflicts": v["conflicts"]} for k, v in st.items() if v["conflicts"]][:15]
    return jsonify(date=L["date"], regime=L["regime"], counts={"positive": len(pos), "neutral": len(st) - len(pos) - len(cau), "cautious": len(cau)},
                   positive=[{"symbol": k, **{x: st[k][x] for x in ("score", "agree", "signals", "why", "warn")}} for k in pos[:15]],
                   cautious=[{"symbol": k, **{x: st[k][x] for x in ("score", "agree", "signals", "why", "warn")}} for k in cau[:15]], conflicts=conf,
                   disclaimer="Description of past numbers by fixed rules. Not investment advice and not a prediction.")

@app.get("/v1/stock/<sym>")
def one(sym):
    L = latest(); s = (L or {}).get("stocks", {}).get(sym.upper())
    if not s: return jsonify(error="Not covered"), 404
    peers = [v["score"] for v in L["stocks"].values() if v["sector"] and v["sector"] == s["sector"]]
    rank = 1 + sum(1 for x in peers if x > s["score"]) if peers else None
    return jsonify(symbol=sym.upper(), date=L["date"], **s, sector_rank=rank, sector_size=len(peers), mood=L["regime"]["label"])

_rk = {"mt": 0, "d": None}
def ranks():
    p = os.path.join(memory.DATA, "rank_latest.json")
    try: mt = os.path.getmtime(p)
    except OSError: return None
    if _rk["d"] is None or mt != _rk["mt"]:
        with open(p) as f: _rk["d"] = json.load(f)
        _rk["mt"] = mt
    return _rk["d"]

@app.get("/v1/rank")
def r_rank():
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    by = request.args.get("sort", "overall"); sec = request.args.get("sector", "").strip().lower()
    if by not in ["overall"] + rank.FACT: return jsonify(error="sort must be overall, momentum, quality, value or safety"), 400
    items = [(k, v) for k, v in R["stocks"].items() if not sec or v["sector"].lower() == sec]
    items = [(k, v) for k, v in items if v.get(by) is not None]; items.sort(key=lambda x: -x[1][by])
    try: lim = max(1, min(200, int(request.args.get("limit", 25)))); off = max(0, int(request.args.get("offset", 0)))
    except ValueError: lim, off = 25, 0
    return jsonify(date=R["date"], total=len(items), sort=by, sector=sec or None, stocks=[{"symbol": k, **v} for k, v in items[off:off + lim]],
                   how_ranked="Overall = 27% momentum + 27% quality + 18% value + 18% safety + 10% news tone (only when headlines exist). Past numbers only.",
                   disclaimer="A ranking of past numbers by fixed rules. Not a recommendation and not a prediction.")

@app.get("/v1/movers")
def r_movers():
    R = ranks(); return jsonify(date=R["date"], **R["movers"]) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/alerts")
def r_alerts():
    R = ranks(); return jsonify(date=R["date"], since=R["prev_date"], alerts=R["alerts"]) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/insight/<sym>")
def r_insight(sym):
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    day = {"date": R["date"], "n": R["n"], "stocks": R["stocks"]}; hist = rank.load_all(); prev = rank.previous(day, hist)
    i = rank.insight(sym.upper(), day, prev); return jsonify(i) if i else (jsonify(error="Not covered"), 404)

@app.get("/v1/news")
def r_news():
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    its = [(k, v["news_pulse"]) for k, v in R["stocks"].items() if v.get("news_pulse")]; its.sort(key=lambda x: (-x[1]["n24h"], -x[1]["n"]))
    return jsonify(date=R["date"], stocks=[{"symbol": k, "rank": R["stocks"][k]["rank"], **p} for k, p in its[:30]], note="Headlines are matched to company names. Tone counts words in headlines and can be wrong; read the headline.")

@app.get("/v1/summary")
def r_sum():
    R = ranks(); return jsonify(date=R["date"], text=R.get("summary", ""), n=R["n"]) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/draft")
def r_draft():
    """Article draft for the editor. type=wrap | sector&name=Banks | stock&symbol=TCS"""
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    t = request.args.get("type", "wrap")
    if t == "weekly":
        dd = os.path.join(memory.DATA, "drafts"); fs = sorted(os.listdir(dd)) if os.path.isdir(dd) else []
        want = "weekly-" + request.args.get("date", "") + ".json"; pick = want if want in fs else (fs[-1] if fs else None)
        return jsonify(draft=json.load(open(os.path.join(dd, pick)))) if pick else (jsonify(error="No weekly draft saved yet"), 404)
    d = drafts.market_wrap(R) if t == "wrap" else drafts.sector_focus(R, request.args.get("name", "")) if t == "sector" else drafts.stock_explainer(R, request.args.get("symbol", "")) if t == "stock" else None
    return jsonify(draft=d) if d else (jsonify(error="Nothing found for that request"), 404)

@app.get("/v1/personalities")
def r_personalities():
    R = ranks()
    return jsonify(personalities.build(R)) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/personality/<sym>")
def r_personality(sym):
    R = ranks(); d = personalities.of(R, sym.upper()) if R else None
    return jsonify(d) if d else (jsonify(error="Not found"), 404)

@app.get("/v1/sectors")
def r_secs():
    R = ranks(); return jsonify(date=R["date"], sectors=R.get("sectors", [])) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/streaks")
def r_streaks():
    R = ranks(); return jsonify(date=R["date"], **R.get("streaks", {"leaders": [], "laggards": []}), note="Readings in a row inside the top or bottom 40.") if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/rank-track")
def r_rtrack():
    R = ranks(); return jsonify(date=R["date"], track=R.get("rank_track", {})) if R else (jsonify(error="No ranking saved yet"), 503)

@app.get("/v1/changes/<sym>")
def r_changes(sym):
    if not sym.replace("&", "").replace("-", "").replace(".", "").isalnum() or len(sym) > 20: abort(400)
    return jsonify(symbol=sym.upper(), changes=rank.changelog(sym.upper(), rank.load_all()), note="Dated notes from fixed rules on saved daily readings. They describe past numbers only.")

@app.get("/v1/history/<sym>")
def r_hist(sym):
    R = ranks()
    if not R or sym.upper() not in R["stocks"]: return jsonify(error="Not covered"), 404
    return jsonify(symbol=sym.upper(), history=rank.history_of(sym.upper(), rank.load_all()))

@app.get("/v1/similar/<sym>")
def r_sim(sym):
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    r = rank.similar(sym.upper(), {"stocks": R["stocks"]}); return jsonify(symbol=sym.upper(), similar=r) if r is not None else (jsonify(error="Not covered"), 404)

@app.post("/v1/watch")
def r_watch():
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    syms = [str(x).upper().strip() for x in ((request.get_json(silent=True) or {}).get("symbols") or [])][:40]
    rows = [{"symbol": s, **R["stocks"][s]} for s in syms if s in R["stocks"]]
    al = [a for a in R["alerts"] if a["symbol"] in set(syms)]
    mv = {m["symbol"]: m for m in R["movers"]["gainers"] + R["movers"]["losers"]}
    return jsonify(date=R["date"], total=R["n"], stocks=rows, alerts=al, moved=[mv[s] for s in syms if s in mv], not_covered=[s for s in syms if s not in R["stocks"]])

@app.post("/v1/holdings")
def r_holdings():
    """For signed-in members. The website sends only symbols, quantities, buy prices and an optional {symbol: last rank}; no name or email."""
    R = ranks()
    if not R: return jsonify(error="No ranking saved yet"), 503
    b = request.get_json(silent=True) or {}
    if not isinstance(b.get("holdings"), list) or not b["holdings"]: return jsonify(error="Send holdings"), 400
    lr = b.get("last_ranks") if isinstance(b.get("last_ranks"), dict) else None
    r = portfolio.insights(b["holdings"], R, {str(k).upper(): int(v) for k, v in (lr or {}).items() if isinstance(v, (int, float))})
    return (jsonify(r), 400) if r.get("error") else jsonify(r)

@app.get("/v1/track")
def trk():
    L = latest()
    return jsonify(date=L["date"] if L else None, track=(L or {}).get("track", {}),
                   note="Pure chance is 50%. Positive counts when a stock later beat the middle stock; Cautious when it trailed. Needs weeks of history.")

@app.get("/v1/analogs")
def ana():
    L = latest()
    if not L: return jsonify(error="No reading saved yet"), 503
    return jsonify(analogs=memory.analogs(memory.load_history(), compact_today(L)))

@app.post("/v1/portfolio")
def pf():
    L = latest()
    if not L: return jsonify(error="No reading saved yet"), 503
    body = request.get_json(silent=True) or {}
    h = body.get("holdings")
    if not isinstance(h, list): return jsonify(error='Send {"holdings":[{"symbol":"TCS","amount":50000}]}'), 400
    r = portfolio.check(h, compact_today(L)); return (jsonify(r), 400) if "error" in r else jsonify(date=L["date"], **r)

if __name__ == "__main__": app.run(port=int(os.environ.get("PORT", 8000)))
