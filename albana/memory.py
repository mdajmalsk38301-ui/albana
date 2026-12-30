"""History files and the things only history can give: self-scoring and look-alike days."""
import json, os, glob, math
from datetime import date as _d
from statistics import median
from .core import regime_vector

DATA = os.environ.get("ALBANA_DATA", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data"))

def hist_dir(): return os.path.join(DATA, "history")

def save_day(c):
    os.makedirs(hist_dir(), exist_ok=True)
    with open(os.path.join(hist_dir(), c["date"] + ".json"), "w") as f: json.dump(c, f, separators=(",", ":"))

def load_history(limit=400):
    out = []
    for p in sorted(glob.glob(os.path.join(hist_dir(), "*.json")))[-limit:]:
        try:
            with open(p) as f: out.append(json.load(f))
        except Exception: pass
    return out

def _age(a, b): return (_d.fromisoformat(b) - _d.fromisoformat(a)).days

def track(hist, today, horizons=(5, 20)):
    """Did past leans beat the middle stock later? Also checks that higher scores did better (calibration)."""
    res = {}
    for h in horizons:
        P = [0, 0, 0.0]; C = [0, 0, 0.0]; days = 0; buckets = {}
        for snap in hist:
            if not (h <= _age(snap["date"], today["date"]) <= h + 7): continue
            rets = {}
            for sym, v in snap["s"].items():
                cur = today["s"].get(sym)
                if cur and v[2] and v[2] > 0: rets[sym] = (cur[2] / v[2] - 1) * 100
            if len(rets) < 10: continue
            med = median(rets.values()); days += 1
            for sym, r in rets.items():
                sc, lean = snap["s"][sym][0], snap["s"][sym][1]
                b = f"{min(sc // 10 * 10, 90)}"; bk = buckets.setdefault(b, [0, 0]); bk[0] += 1; bk[1] += r > med
                if lean == "P": P[0] += 1; P[1] += r > med; P[2] += r - med
                elif lean == "C": C[0] += 1; C[1] += r < med; C[2] += r - med
        res[h] = {"days": days,
                  "positive": {"n": P[0], "hit": round(P[1] / P[0] * 100) if P[0] else None, "avg_vs_middle": round(P[2] / P[0], 2) if P[0] else None},
                  "cautious": {"n": C[0], "hit": round(C[1] / C[0] * 100) if C[0] else None, "avg_vs_middle": round(C[2] / C[0], 2) if C[0] else None},
                  "by_score": {k: {"n": v[0], "beat_middle_pct": round(v[1] / v[0] * 100)} for k, v in sorted(buckets.items()) if v[0] >= 20}}
    return res

def analogs(hist, today, k=5, horizon=5):
    """The past days whose market picture looked most like today, and how the middle stock moved over the next days."""
    tv = regime_vector(today["regime"]); cands = []
    for i, snap in enumerate(hist):
        if snap["date"] >= today["date"] or i + horizon >= len(hist): continue
        fwd = hist[i + 1:i + 1 + horizon]
        ret = 1.0
        for f in fwd: ret *= 1 + f["regime"].get("median_pct", 0) / 100
        d = math.dist(tv, regime_vector(snap["regime"]))
        cands.append((d, snap["date"], snap["regime"]["label"], round((ret - 1) * 100, 2)))
    cands.sort(); top = cands[:k]
    if not top: return {"found": 0, "note": "Not enough history yet. Needs a few weeks of daily readings."}
    avg = sum(c[3] for c in top) / len(top)
    return {"found": len(top), "horizon_days": horizon, "avg_median_move_pct": round(avg, 2), "up_share_pct": round(sum(c[3] > 0 for c in top) / len(top) * 100),
            "days": [{"date": c[1], "mood": c[2], "median_move_pct": c[3], "distance": round(c[0], 1)} for c in top],
            "note": "Look-alike days describe what happened before. They do not tell what happens next."}
