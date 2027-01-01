"""Stock personalities: plain-English labels from how a stock's five scores combine. Fixed rules, past numbers only, no advice."""
TYPES = [
 ("quality_on_sale", "Quality on sale", "Strong business scores and a cheap valuation, while the price has been weak.",
  "A weak price can reflect a real problem that the scores do not see.",
  lambda s: s["quality"] >= 70 and s["value"] >= 65 and s["momentum"] < 50),
 ("steady_compounder", "Steady compounder", "Strong business and safety scores with a price that has been holding up.",
  "Good past numbers do not stop a future slowdown, and the price may already reflect them.",
  lambda s: s["quality"] >= 70 and s["safety"] >= 55 and s["momentum"] >= 50 and s["value"] >= 30),
 ("priced_for_perfection", "Priced for perfection", "Strong business and rising price, but an expensive valuation against peers.",
  "An expensive stock has less room for disappointment in results.",
  lambda s: s["quality"] >= 60 and s["momentum"] >= 60 and s["value"] < 30),
 ("momentum_without_substance", "Momentum without substance", "The price is running, but the business scores are weak.",
  "Fast rises on weak fundamentals have often reversed. The scores only describe the past.",
  lambda s: s["momentum"] >= 75 and s["quality"] < 40),
 ("cheap_for_a_reason", "Cheap for a reason", "A low valuation, but weak business and safety scores.",
  "Cheap can stay cheap. A low price is not a margin of safety by itself.",
  lambda s: s["value"] >= 70 and s["quality"] < 40 and s["safety"] < 40),
 ("calm_and_safe", "Calm and safe", "Very high safety score with ordinary price movement. Low debt, low swings.",
  "Safe does not mean it grows. These can be slow movers.",
  lambda s: s["safety"] >= 75 and s["quality"] >= 55 and 35 <= s["momentum"] <= 65),
 ("under_pressure", "Under pressure", "Weak price trend, weak business scores and little safety cushion.",
  "A falling stock can keep falling. Look for the reason before the price.",
  lambda s: s["momentum"] < 30 and s["quality"] < 45 and s["safety"] < 45),
]

def label(s):
    if any(s.get(f) is None for f in ("momentum", "quality", "value", "safety")): return []
    return [k for k, *_ in TYPES if next(t for t in TYPES if t[0] == k)[4](s)]

def build(R, per=15):
    groups = {k: [] for k, *_ in TYPES}
    for sym, s in R["stocks"].items():
        for k in label(s): groups[k].append((s["rank"], sym, s))
    out = []
    for k, name, meaning, caution, _ in TYPES:
        g = sorted(groups[k], key=lambda x: x[0])
        out.append({"key": k, "name": name, "meaning": meaning, "watch_out": caution, "count": len(g),
                    "stocks": [{"symbol": sym, "rank": r, "overall": s["overall"], "sector": s["sector"], "momentum": s["momentum"], "quality": s["quality"], "value": s["value"], "safety": s["safety"]} for r, sym, s in g[:per]]})
    return {"date": R["date"], "types": out,
            "how": "Each label comes from fixed score thresholds on momentum, quality, value and safety. A stock can have no label, or more than one. Labels describe the past and are not advice."}

def of(R, sym):
    s = R["stocks"].get(sym)
    if not s: return None
    keys = label(s); info = {t[0]: t for t in TYPES}
    return {"symbol": sym, "date": R["date"], "labels": [{"key": k, "name": info[k][1], "meaning": info[k][2], "watch_out": info[k][3]} for k in keys]}
