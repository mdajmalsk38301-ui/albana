"""Albana 40 Chor: fixed-rule market reader. Pure Python, no outside AI, no price promises.
Every function takes plain dicts (rows from the StockScopes scanner and screener) and returns plain dicts."""
from statistics import median

def num(v):
    try:
        if v is None or v == "": return None
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None

def clamp(x, lo=0, hi=100): return max(lo, min(hi, x))

# ---------- market mood ----------
def regime(rows):
    """rows: list of scanner rows. Returns mood label, 0-100 score and the vector used to find look-alike days."""
    n = len(rows)
    if n < 10: return None
    up = bull = near = ob = os_ = 0; rs = []; pcts = []
    for r in rows:
        p = num(r.get("pct"))
        if p is not None:
            pcts.append(p); up += p > 0
        bull += r.get("trend") == "Bullish"
        f = num(r.get("from_high")); near += (f is not None and f > -5)
        i = num(r.get("rsi"))
        if i is not None: rs.append(i); ob += i > 70; os_ += i < 30
    b, t, h = up / n * 100, bull / n * 100, near / n * 100
    avg = sum(rs) / len(rs) if rs else 50
    score = round(0.3 * b + 0.35 * t + 0.2 * h + 0.15 * clamp((avg - 30) * 2.5))
    label = ("Strong" if score >= 70 else "Positive" if score >= 55 else "Mixed" if score >= 42 else "Weak" if score >= 28 else "Stressed")
    pts = [f"{round(b)}% of stocks rose today", f"{round(t)}% trade above both their 50 and 200 day averages",
           f"{round(h)}% are within 5% of their 52-week high",
           f"Average RSI is {round(avg)}" + (f" and {ob} stocks look overheated" if ob else "") + (f"; {os_} look oversold" if os_ else "")]
    return {"score": score, "label": label, "n": n, "breadth": round(b), "trend": round(t), "near": round(h), "rsi": round(avg, 1),
            "overheated": round(ob / n * 100), "oversold": round(os_ / n * 100), "median_pct": round(median(pcts), 3) if pcts else 0.0, "points": pts}

def regime_vector(g):
    return [g["breadth"], g["trend"], g["near"], g["rsi"], g["overheated"] * 2, g["oversold"] * 2]

# ---------- one stock ----------
def stock(r, scr=None):
    """Lean with reasons, how many signals agree, and any conflicts. scr is the screener row (optional)."""
    why, warn, parts, votes = [], [], [], []
    tr = {"Bullish": 100, "Neutral": 50, "Bearish": 0}.get(r.get("trend"))
    if tr is not None:
        parts.append((30, tr)); votes.append(1 if tr == 100 else -1 if tr == 0 else 0)
        if tr == 100: why.append("Price is above its 50 and 200 day averages")
        if tr == 0: warn.append("Price is below its 50 and 200 day averages")
    m1, m3 = num(r.get("ret_1m")), num(r.get("ret_3m"))
    mo = [x for x in (None if m1 is None else clamp(50 + m1 * 4), None if m3 is None else clamp(50 + m3 * 2)) if x is not None]
    if mo:
        parts.append((25, sum(mo) / len(mo))); votes.append(1 if sum(mo) / len(mo) > 60 else -1 if sum(mo) / len(mo) < 40 else 0)
        if m3 is not None and m3 > 8: why.append(f"Up {m3:.1f}% in 3 months")
        if m3 is not None and m3 < -8: warn.append(f"Down {abs(m3):.1f}% in 3 months")
    rsi = num(r.get("rsi"))
    if rsi is not None:
        parts.append((15, 25 if rsi > 75 else 30 if rsi < 25 else 90 if 45 <= rsi <= 65 else 65))
        votes.append(-1 if rsi > 75 or rsi < 25 else 1 if 50 <= rsi <= 65 else 0)
        if rsi > 75: warn.append(f"RSI {rsi:.0f} is overheated")
        if rsi < 25: warn.append(f"RSI {rsi:.0f} is deeply oversold")
        if 50 <= rsi <= 65: why.append(f"RSI {rsi:.0f} shows strength that is not stretched")
    fh = num(r.get("from_high"))
    if fh is not None:
        parts.append((10, clamp(100 + fh * 3.3))); votes.append(1 if fh > -5 else -1 if fh < -30 else 0)
        if fh > -3: why.append("Within 3% of its 52-week high")
        if fh < -30: warn.append(f"{abs(fh):.0f}% below its 52-week high")
    vr, p = num(r.get("vol_ratio")), num(r.get("pct"))
    conflicts = []
    if vr is not None:
        v = (20 if (p is not None and p < 0) else 90) if vr >= 1.3 else 40 if vr < 0.6 else 60
        parts.append((10, v)); votes.append(1 if v == 90 else -1 if v == 20 else 0)
        if vr >= 1.5 and p is not None and p > 0: why.append(f"Rising on heavy volume ({vr:.1f}x usual)")
        if vr >= 1.5 and p is not None and p < 0:
            warn.append(f"Falling on heavy volume ({vr:.1f}x usual)")
            if tr == 100: conflicts.append("Uptrend, but today's fall came on heavy volume")
    if tr == 100 and rsi is not None and rsi > 75: conflicts.append("Strong trend, but RSI says stretched")
    if tr == 0 and rsi is not None and rsi < 30: conflicts.append("Weak trend, but RSI says oversold: could bounce or keep falling")
    if m3 is not None and tr == 100 and m1 is not None and m1 < -5: conflicts.append("Long-term uptrend, but the last month fell")
    sector = ""
    if scr:
        sector = str(scr.get("sector") or "")
        o = quality(scr)
        if o is not None:
            parts.append((10, o)); votes.append(1 if o >= 70 else -1 if o < 35 else 0)
            if o >= 70: why.append("Healthy valuation, profit and debt numbers")
            if o < 35: warn.append("Weak valuation, profit or debt numbers")
    w = sum(a for a, _ in parts)
    if w < 45: return None
    s = round(sum(a * b for a, b in parts) / w)
    agree = sum(1 for v in votes if v == (1 if s >= 55 else -1 if s < 45 else 0)) if votes else 0
    return {"score": s, "lean": "Positive" if s >= 65 else "Neutral" if s >= 45 else "Cautious",
            "agree": agree, "signals": len(votes), "why": why[:3], "warn": warn[:3], "conflicts": conflicts[:2],
            "price": num(r.get("price")), "sector": sector, "rsi": rsi}

def quality(scr):
    """0-100 from valuation (P/E), profit (ROE, margin), safety (debt) and growth. Debt is skipped for banks."""
    pe, roe, pm, de, rg = (num(scr.get(k)) for k in ("pe", "roe", "profit_margin", "debt_equity", "rev_growth"))
    fin = any(w in str(scr.get("sector", "")).lower() for w in ("financ", "bank"))
    a = []
    if pe is not None and pe > 0: a.append(clamp(100 - (pe - 10) * 2.2))
    if roe is not None: a.append(clamp(roe * 4))
    if pm is not None: a.append(clamp(pm * 4))
    if de is not None and not fin: a.append(clamp(100 - de * 45))
    if rg is not None: a.append(clamp(40 + rg * 3))
    return round(sum(a) / len(a)) if len(a) >= 2 else None

def read_day(scan_rows, screen_rows, date):
    """One full daily reading: market mood plus every stock. This is what gets saved."""
    scan = {str(r.get("symbol", "")).upper(): r for r in scan_rows if r.get("symbol")}
    scr = {str(r.get("symbol", "")).upper(): r for r in screen_rows if r.get("symbol")}
    g = regime(list(scan.values()))
    if not g: return None
    stocks = {}
    for sym, r in scan.items():
        x = stock(r, scr.get(sym))
        if x and x["price"]: stocks[sym] = x
    return {"date": date, "regime": g, "stocks": stocks}

def compact(day):
    """Small form for the history files."""
    return {"date": day["date"], "regime": {k: v for k, v in day["regime"].items() if k != "points"},
            "s": {k: [v["score"], v["lean"][0], v["price"], v["sector"], v["agree"], v["rsi"]] for k, v in day["stocks"].items()}}
