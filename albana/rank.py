"""Ranking monitor: every stock gets a rank on four factors and overall, today's changes are compared with the last saved day,
and plain-language insights and alerts are written from fixed rules. It describes numbers, it does not predict prices."""
import json, os
import numpy as np, pandas as pd
from .core import num, quality, clamp
from .memory import DATA

FACT = ["momentum", "quality", "value", "safety", "news"]
W = {"momentum": .27, "quality": .27, "value": .18, "safety": .18, "news": .10}          # overall = weighted average of the four factor percentiles
def rdir(): return os.path.join(DATA, "ranks")

def _pct(s, higher=True):
    """Percentile 0-100 among all stocks; missing stays missing."""
    r = s.rank(pct=True) * 100
    return r if higher else 100 - r

def build(scan_rows, screen_rows, date, news=None):
    news = news or {}
    scan = {str(r.get("symbol", "")).upper(): r for r in scan_rows if r.get("symbol")}
    scr = {str(r.get("symbol", "")).upper(): r for r in screen_rows if r.get("symbol")}
    recs = []
    for sym, r in scan.items():
        s = scr.get(sym, {}); price = num(r.get("price"))
        if not price: continue
        tr = {"Bullish": 100, "Neutral": 50, "Bearish": 0}.get(r.get("trend"))
        recs.append({"symbol": sym, "price": price, "sector": str(s.get("sector") or ""), "trend": r.get("trend") or "", "tr": tr, "m1": num(r.get("ret_1m")), "m3": num(r.get("ret_3m")),
                     "fh": num(r.get("from_high")), "rsi": num(r.get("rsi")), "vr": num(r.get("vol_ratio")), "pct": num(r.get("pct")), "pe": num(s.get("pe")), "pb": num(s.get("pb")),
                     "de": num(s.get("debt_equity")), "beta": num(s.get("beta")), "q": quality(s) if s else None,
                     "fin": any(w in str(s.get("sector", "")).lower() for w in ("financ", "bank"))})
    if len(recs) < 20: return None
    df = pd.DataFrame(recs).set_index("symbol")
    # momentum: trend, 1m, 3m, nearness to high, with a penalty for stretched RSI
    mom = pd.concat([df.tr, _pct(df.m1), _pct(df.m3), _pct(df.fh)], axis=1).mean(axis=1, skipna=True)
    mom = mom - np.where(df.rsi > 80, 15, np.where(df.rsi > 75, 8, 0))
    # quality: the same 0-100 profit/growth/safety blend used by the screener scores
    qual = _pct(df.q)
    # value: cheaper than other stocks of the same sector (P/E and P/B); negative P/E counts as missing
    pe = df.pe.where(df.pe > 0); pb = df.pb.where(df.pb > 0)
    val = pd.concat([100 - pe.groupby(df.sector).rank(pct=True) * 100,
                     100 - pb.groupby(df.sector).rank(pct=True) * 100], axis=1).mean(axis=1, skipna=True)
    # safety: low debt (not for banks), low beta, RSI not stretched
    sa = pd.concat([_pct(df.de.where(~df.fin), False), _pct(df.beta, False), (100 - (df.rsi - 60).clip(lower=0) * 3).clip(0, 100)], axis=1).mean(axis=1, skipna=True)
    nw = pd.Series({k: v["score"] for k, v in news.items()}, dtype=float).reindex(df.index)
    F = pd.DataFrame({"momentum": mom.clip(0, 100), "quality": qual, "value": val, "safety": sa.clip(0, 100), "news": nw})
    have = F.notna().sum(axis=1); w = pd.Series(W)
    F["overall"] = (F[FACT].fillna(0) * w).sum(axis=1) / (F[FACT].notna() * w).sum(axis=1).replace(0, np.nan)
    F = F[F[["momentum", "quality", "value", "safety"]].notna().sum(axis=1) >= 3]; F["rank"] = F.overall.rank(ascending=False, method="min").astype(int)
    out = {}
    for sym, r in F.iterrows():
        d = df.loc[sym]
        out[sym] = {"rank": int(r["rank"]), "overall": round(float(r.overall), 1), **{f: (None if pd.isna(r[f]) else round(float(r[f]), 0)) for f in FACT},
                    "price": d.price, "sector": d.sector, "trend": d.trend, "rsi": None if pd.isna(d.rsi) else round(float(d.rsi), 0), "pct": None if pd.isna(d.pct) else round(float(d.pct), 2),
                    "vr": None if pd.isna(d.vr) else round(float(d.vr), 2), "fh": None if pd.isna(d.fh) else round(float(d.fh), 1)}
        if sym in news: out[sym]["news"] = news[sym]["score"]; out[sym]["news_pulse"] = {k: news[sym][k] for k in ("n", "n24h", "tone", "events", "risk_headlines", "items")}
    return {"date": date, "n": len(out), "stocks": out}

def save(day):
    os.makedirs(rdir(), exist_ok=True)
    with open(os.path.join(rdir(), day["date"] + ".json"), "w") as f: json.dump(day, f, separators=(",", ":"))

def load_all(limit=60):
    out = []
    if not os.path.isdir(rdir()): return out
    for n in sorted(os.listdir(rdir()))[-limit:]:
        try: out.append(json.load(open(os.path.join(rdir(), n))))
        except Exception: pass
    return out

def previous(day, hist):
    older = [h for h in hist if h["date"] < day["date"]]; return older[-1] if older else None

def movers(day, prev, k=10):
    """Biggest rank gains and losses since the last saved day."""
    if not prev: return {"gainers": [], "losers": [], "since": None}
    ch = [(s, prev["stocks"][s]["rank"] - v["rank"], v["rank"]) for s, v in day["stocks"].items() if s in prev["stocks"]]
    ch.sort(key=lambda x: -x[1])
    def f(t):
        v = day["stocks"][t[0]]; r = why_moved(v, prev["stocks"][t[0]]); n = v.get("news_pulse")
        return {"symbol": t[0], "rank_change": t[1], "rank_now": t[2], "reason": r, "news": ({"headlines": n["n"], "tone": n["tone"], "latest": n["items"][0]["title"] if n["items"] else None} if n else None)}
    return {"since": prev["date"], "gainers": [f(t) for t in ch[:k] if t[1] > 0], "losers": [f(t) for t in ch[::-1][:k] if t[1] < 0]}

def why_moved(a, b):
    """Which factor changed most between two days."""
    ds = [(f, (a[f] or 0) - (b[f] or 0)) for f in FACT if a.get(f) is not None and b.get(f) is not None]
    if not ds: return "Not enough data to say"
    f, d = max(ds, key=lambda x: abs(x[1])); name = {"momentum": "price momentum", "quality": "business quality", "value": "valuation", "safety": "safety", "news": "news tone"}[f]
    return f"Biggest change was {name} ({'up' if d > 0 else 'down'} {abs(d):.0f} points)"

def alerts(day, prev):
    """Things worth a look today, from fixed rules."""
    out = []
    for s, v in day["stocks"].items():
        p = (prev or {}).get("stocks", {}).get(s)
        if p and p["trend"] == "Bearish" and v["trend"] == "Bullish": out.append((s, "Trend turned up", "Moved from below to above its long averages since the last reading."))
        if p and p["trend"] == "Bullish" and v["trend"] == "Bearish": out.append((s, "Trend turned down", "Moved from above to below its long averages since the last reading."))
        if v["rsi"] is not None and p and p["rsi"] is not None:
            if v["rsi"] > 70 >= p["rsi"]: out.append((s, "Became overheated", f"RSI crossed above 70 (now {v['rsi']:.0f}). Fast rises often cool off, though strong trends can continue."))
            if v["rsi"] < 30 <= p["rsi"]: out.append((s, "Became oversold", f"RSI fell below 30 (now {v['rsi']:.0f}). It means a sharp fall, not that a bounce is due."))
        if v["fh"] is not None and v["fh"] > -1 and (not p or (p["fh"] is not None and p["fh"] <= -1)): out.append((s, "Near 52-week high", "Within 1% of its 52-week high."))
        if v["vr"] and v["vr"] >= 2.5 and v["pct"] is not None and abs(v["pct"]) >= 2: out.append((s, "Unusual volume move", f"{v['pct']:+.1f}% on {v['vr']:.1f}x usual volume."))
        npz = v.get("news_pulse")
        if npz and npz["n24h"] >= 3: out.append((s, "News spike", f"{npz['n24h']} headlines in 24 hours, wording {npz['tone'].lower()}. " + (npz["items"][0]["title"] if npz["items"] else "")))
        if npz and npz["risk_headlines"]: out.append((s, "Risk headline", npz["risk_headlines"][0]))
        if p and p["rank"] - v["rank"] >= 100: out.append((s, "Big rank jump", f"Rank rose from {p['rank']} to {v['rank']}. {why_moved(v, p)}."))
    return [{"symbol": s, "alert": a, "detail": d} for s, a, d in out][:200]

def insight(sym, day, prev):
    v = day["stocks"].get(sym)
    if not v: return None
    peers = [(k, x["overall"]) for k, x in day["stocks"].items() if v["sector"] and x["sector"] == v["sector"]]
    sr = 1 + sum(1 for _, o in peers if o > v["overall"]) if peers else None
    pts = [f"Ranks {v['rank']} of {day['n']} stocks overall (score {v['overall']}/100)."]
    if sr: pts.append(f"Ranks {sr} of {len(peers)} in its sector.")
    names = {"momentum": "price momentum", "quality": "business quality", "value": "valuation (cheapness against sector peers)", "safety": "safety", "news": "news tone"}
    sc = {f: v[f] for f in FACT if v[f] is not None}
    if sc:
        best = max(sc, key=sc.get); worst = min(sc, key=sc.get)
        pts.append(f"Strongest area: {names[best]} ({sc[best]:.0f}/100). Weakest area: {names[worst]} ({sc[worst]:.0f}/100).")
    p = (prev or {}).get("stocks", {}).get(sym)
    if p: pts.append(f"Since {prev['date']}: rank {p['rank']} to {v['rank']} ({'+' if p['rank'] >= v['rank'] else ''}{p['rank'] - v['rank']} places). {why_moved(v, p)}.")
    npz = v.get("news_pulse")
    if npz:
        pts.append(f"News: {npz['n']} headline(s) in the last few days ({npz['n24h']} in the last 24 hours), wording {npz['tone'].lower()}" + (f", about {', '.join(e.lower() for e in npz['events'])}" if npz["events"] else "") + ".")
        if npz["risk_headlines"]: pts.append("Headline with risk words: " + npz["risk_headlines"][0])
    else: pts.append("No matching headlines in the last few days, so news is not part of this rank.")
    if v["rsi"] is not None and v["rsi"] > 70: pts.append(f"RSI {v['rsi']:.0f} shows a sharp recent rise.")
    if v["fh"] is not None and v["fh"] < -30: pts.append(f"Trades {abs(v['fh']):.0f}% below its 52-week high.")
    return {"symbol": sym, "date": day["date"], **v, "sector_rank": sr, "sector_size": len(peers), "points": pts,
            "how_ranked": "Overall = 27% momentum + 27% quality + 18% value + 18% safety + 10% news tone (only when headlines exist), each as a percentile or 0-100 score.",
            "disclaimer": "A ranking of past numbers by fixed rules. Not a recommendation and not a prediction."}


# ---------- extra views ----------
def history_of(sym, hist, days=30):
    return [{"date": h["date"], "rank": h["stocks"][sym]["rank"], "overall": h["stocks"][sym]["overall"]} for h in hist[-days:] if sym in h["stocks"]]

def sectors(day, prev):
    """Sector table: average scores, share of stocks in an uptrend, and how the sector average moved since the last day."""
    df = pd.DataFrame([{"symbol": k, **{x: v.get(x) for x in ["overall"] + FACT}, "sector": v["sector"], "bull": v["trend"] == "Bullish", "rsi": v["rsi"]} for k, v in day["stocks"].items() if v["sector"]])
    if df.empty: return []
    g = df.groupby("sector"); out = []
    pavg = {}
    if prev:
        pd_ = pd.DataFrame([{"sector": v["sector"], "overall": v["overall"]} for v in prev["stocks"].values() if v["sector"]]); pavg = pd_.groupby("sector").overall.mean().to_dict()
    for sec, d in g:
        if len(d) < 3: continue
        top = d.sort_values("overall", ascending=False).head(3).symbol.tolist()
        out.append({"sector": sec, "stocks": int(len(d)), "avg_overall": round(float(d.overall.mean()), 1), "avg_momentum": round(float(d.momentum.mean()), 1), "avg_quality": round(float(d.quality.mean()), 1),
                    "uptrend_pct": round(float(d.bull.mean() * 100)), "avg_rsi": round(float(d.rsi.mean()), 0) if d.rsi.notna().any() else None,
                    "change_vs_last": round(float(d.overall.mean() - pavg[sec]), 1) if sec in pavg else None, "top": top})
    return sorted(out, key=lambda x: -x["avg_overall"])

def similar(sym, day, k=5):
    v = day["stocks"].get(sym)
    if not v: return None
    fs = [f for f in FACT if v.get(f) is not None]
    cand = []
    for s, x in day["stocks"].items():
        if s == sym or any(x.get(f) is None for f in fs) or not fs: continue
        d = float(np.sqrt(sum((v[f] - x[f]) ** 2 for f in fs) / len(fs))) + (0 if x["sector"] == v["sector"] else 15)
        cand.append((d, s, x))
    cand.sort(key=lambda t: t[0])
    return [{"symbol": s, "rank": x["rank"], "sector": x["sector"], "overall": x["overall"], "difference": round(d, 1)} for d, s, x in cand[:k]]

def streaks(hist, n=40, minimum=3):
    """Stocks that stayed in the top (or bottom) n for several readings in a row."""
    if not hist: return {"leaders": [], "laggards": []}
    out = {"leaders": [], "laggards": []}
    for sym in hist[-1]["stocks"]:
        for name, test in (("leaders", lambda h, s: s in h["stocks"] and h["stocks"][s]["rank"] <= n), ("laggards", lambda h, s: s in h["stocks"] and h["stocks"][s]["rank"] > h["n"] - n)):
            c = 0
            for h in reversed(hist):
                if test(h, sym): c += 1
                else: break
            if c >= minimum: out[name].append({"symbol": sym, "readings_in_row": c, "rank": hist[-1]["stocks"][sym]["rank"]})
    for k in out: out[k] = sorted(out[k], key=lambda x: (-x["readings_in_row"], x["rank"]))[:25]
    return out

def rank_track(hist, today, horizons=(5, 20)):
    """Did the top tenth of the ranking later beat the middle stock, and the bottom tenth trail it? Checked against real later prices."""
    from datetime import date as D
    res = {}
    for h in horizons:
        top = bot = None; tr = []; br = []; days = 0
        for snap in hist:
            age = (D.fromisoformat(today["date"]) - D.fromisoformat(snap["date"])).days
            if not (h <= age <= h + 7) or snap["date"] >= today["date"]: continue
            rets = {s: (today["stocks"][s]["price"] / v["price"] - 1) * 100 for s, v in snap["stocks"].items() if s in today["stocks"] and v["price"]}
            if len(rets) < 30: continue
            med = float(np.median(list(rets.values()))); cut = max(3, snap["n"] // 10); days += 1
            tr += [rets[s] - med for s, v in snap["stocks"].items() if s in rets and v["rank"] <= cut]
            br += [rets[s] - med for s, v in snap["stocks"].items() if s in rets and v["rank"] > snap["n"] - cut]
        res[h] = {"readings_checked": days, "top_tenth_avg_vs_middle": round(float(np.mean(tr)), 2) if tr else None, "top_tenth_beat_middle_pct": round(float(np.mean([x > 0 for x in tr]) * 100)) if tr else None,
                  "bottom_tenth_avg_vs_middle": round(float(np.mean(br)), 2) if br else None, "bottom_tenth_trailed_middle_pct": round(float(np.mean([x < 0 for x in br]) * 100)) if br else None}
    res["note"] = "Chance is 50%. Needs weeks of readings. If the top tenth does not clearly beat the bottom tenth, the ranking is not adding value."
    return res

def summary(day, prev, mv, al, secs):
    """A short plain-language paragraph for the page, written by rules."""
    s = [f"{day['n']} stocks were ranked on {day['date']}."]
    if secs: s.append(f"The strongest sector by average score is {secs[0]['sector']} ({secs[0]['avg_overall']}/100) and the weakest is {secs[-1]['sector']} ({secs[-1]['avg_overall']}/100).")
    if mv["gainers"]: g = mv["gainers"][0]; s.append(f"The biggest rank gain since {mv['since']} was {g['symbol']} (up {g['rank_change']} places). {g['reason']}.")
    if mv["losers"]: l = mv["losers"][0]; s.append(f"The biggest fall was {l['symbol']} (down {abs(l['rank_change'])} places). {l['reason']}.")
    kinds = {}
    for a in al: kinds[a["alert"]] = kinds.get(a["alert"], 0) + 1
    if kinds: s.append("Alerts today: " + ", ".join(f"{n} {k.lower()}" for k, n in sorted(kinds.items(), key=lambda x: -x[1])[:4]) + ".")
    s.append("This describes past numbers by fixed rules. It is not advice and not a prediction.")
    return " ".join(s)

def changelog(sym, hist, days=60, limit=12):
    """Dated notes on what changed for one stock between saved readings, from fixed rules. Newest first."""
    hs = [h for h in hist[-days:] if sym in h["stocks"]]; out = []
    names = {"momentum": "price momentum", "quality": "business quality", "value": "valuation", "safety": "safety", "news": "news tone"}
    for a, b in zip(hs, hs[1:]):
        x, y = a["stocks"][sym], b["stocks"][sym]; notes = []
        dr = x["rank"] - y["rank"]
        if abs(dr) >= max(25, round(b["n"] * .05)): notes.append(f"Rank {'rose' if dr > 0 else 'fell'} {abs(dr)} places, from {x['rank']} to {y['rank']}. {why_moved(y, x)}.")
        for f in FACT:
            if x.get(f) is not None and y.get(f) is not None and abs(y[f] - x[f]) >= 20 and f != "momentum": notes.append(f"{names[f].capitalize()} score {'improved' if y[f] > x[f] else 'dropped'} from {x[f]:.0f} to {y[f]:.0f}.")
        if x["trend"] and y["trend"] and x["trend"] != y["trend"]: notes.append(f"Trend changed from {x['trend'].lower()} to {y['trend'].lower()}.")
        if y["rsi"] is not None and x["rsi"] is not None:
            if y["rsi"] > 70 >= x["rsi"]: notes.append(f"RSI rose above 70 (now {y['rsi']:.0f}), a sharp recent rise.")
            if y["rsi"] < 30 <= x["rsi"]: notes.append(f"RSI fell below 30 (now {y['rsi']:.0f}), a sharp recent fall.")
        if y["fh"] is not None and y["fh"] > -1 and (x["fh"] is None or x["fh"] <= -1): notes.append("Moved within 1% of its 52-week high.")
        if notes: out.append({"date": b["date"], "notes": notes})
    return out[::-1][:limit]
