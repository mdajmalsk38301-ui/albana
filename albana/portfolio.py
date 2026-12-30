"""Describe a portfolio against today's reading. Facts only: no buy, sell or hold instructions."""

def check(holdings, today):
    """holdings: [{"symbol": "TCS", "amount": 50000}, ...]; today: compact day."""
    rows, miss, total = [], [], 0.0
    for h in holdings[:25]:
        sym = str(h.get("symbol", "")).upper().strip(); amt = h.get("amount")
        try: amt = float(amt)
        except (TypeError, ValueError): continue
        if not sym or amt <= 0: continue
        v = today["s"].get(sym)
        if not v: miss.append(sym); continue
        rows.append({"symbol": sym, "amount": amt, "score": v[0], "lean": {"P": "Positive", "N": "Neutral", "C": "Cautious"}[v[1]], "sector": v[3] or "Other", "agree": v[4], "rsi": v[5]})
        total += amt
    if len(rows) < 2: return {"error": "Add at least two stocks that Albana covers."}
    for r in rows: r["weight"] = round(r["amount"] / total * 100, 1)
    ws = round(sum(r["score"] * r["amount"] for r in rows) / total)
    mix = {k: round(sum(r["weight"] for r in rows if r["lean"] == k), 1) for k in ("Positive", "Neutral", "Cautious")}
    sec = {}
    for r in rows: sec[r["sector"]] = sec.get(r["sector"], 0) + r["weight"]
    sec = {k: round(v, 1) for k, v in sorted(sec.items(), key=lambda x: -x[1])}
    hot = round(sum(r["weight"] for r in rows if r["rsi"] is not None and r["rsi"] > 70), 1)
    top = max(rows, key=lambda r: r["weight"]); topsec = next(iter(sec.items()))
    notes = []
    if top["weight"] > 25: notes.append(f"{top['symbol']} is {top['weight']}% of the money, so one company drives a large part of the result.")
    if topsec[1] > 40: notes.append(f"{topsec[0]} is {topsec[1]}% of the money, so one sector's mood matters a lot.")
    if mix["Cautious"] >= 30: notes.append(f"{mix['Cautious']}% sits in stocks whose numbers lean Cautious today.")
    if hot >= 25: notes.append(f"{hot}% sits in stocks that look overheated (RSI above 70).")
    if len(rows) < 5: notes.append("Fewer than 5 stocks means each one has a big effect.")
    reg = today["regime"]
    notes.append(f"The market mood today is {reg['label']} ({reg['score']}/100).")
    return {"stocks": len(rows), "weighted_score": ws, "weighted_lean": "Positive" if ws >= 65 else "Neutral" if ws >= 45 else "Cautious", "lean_mix_pct": mix,
            "sector_pct": sec, "overheated_pct": hot, "holdings": sorted(rows, key=lambda r: -r["weight"]), "not_covered": miss, "notes": notes,
            "disclaimer": "Description of past numbers, not investment advice and not a prediction."}


# ---------- insights for a signed-in member's holdings (uses today's ranking file) ----------
FACT = ["momentum", "quality", "value", "safety"]
FNAME = {"momentum": "price momentum", "quality": "business quality", "value": "valuation against peers", "safety": "safety"}

def insights(holdings, R, last_ranks=None):
    """holdings: [{symbol, quantity, buy_price}]; R: the latest ranking file; last_ranks: {symbol: rank} from the member's last visit.
    Nothing personal is needed: no name, no email. Returns facts and plain 'things to look at', never buy/sell instructions."""
    st = R["stocks"]; n = R["n"]; rows, miss = [], []
    for h in (holdings or [])[:60]:
        sym = str(h.get("symbol", "")).upper().strip()
        try: q = float(h.get("quantity")); bp = float(h.get("buy_price"))
        except (TypeError, ValueError): continue
        if not sym or q <= 0 or bp <= 0: continue
        s = st.get(sym)
        if not s or not s.get("price"): miss.append(sym); continue
        rows.append({"symbol": sym, "quantity": q, "buy_price": bp, "price": float(s["price"]), "sector": s["sector"] or "Other", "rank": s["rank"], "overall": s["overall"], "rsi": s["rsi"], "trend": s["trend"],
                     **{f: s.get(f) for f in FACT}, "news": s.get("news_pulse")})
    if not rows: return {"error": "None of your holdings are covered by the ranking yet.", "not_covered": miss}
    tot_i = sum(r["quantity"] * r["buy_price"] for r in rows); tot_v = sum(r["quantity"] * r["price"] for r in rows)
    for r in rows:
        r["invested"] = round(r["quantity"] * r["buy_price"], 2); r["value"] = round(r["quantity"] * r["price"], 2); r["weight"] = round(r["value"] / tot_v * 100, 1)
        r["pnl_pct"] = round((r["price"] / r["buy_price"] - 1) * 100, 1); r["band"] = "Top third" if r["rank"] <= n / 3 else "Middle third" if r["rank"] <= 2 * n / 3 else "Bottom third"
        weak = [(f, r[f]) for f in FACT if r.get(f) is not None]; r["weakest"] = FNAME[min(weak, key=lambda x: x[1])[0]] if weak else None; r["strongest"] = FNAME[max(weak, key=lambda x: x[1])[0]] if weak else None
    wsum = sum(r["value"] for r in rows)
    wavg = lambda k: round(sum(r[k] * r["value"] for r in rows if r.get(k) is not None) / max(1e-9, sum(r["value"] for r in rows if r.get(k) is not None)), 0) if any(r.get(k) is not None for r in rows) else None
    fac = {f: wavg(f) for f in FACT}; overall = round(sum(r["overall"] * r["value"] for r in rows) / wsum, 1)
    mix = {b: round(sum(r["weight"] for r in rows if r["band"] == b), 1) for b in ("Top third", "Middle third", "Bottom third")}
    sec = {}
    for r in rows: sec[r["sector"]] = round(sec.get(r["sector"], 0) + r["weight"], 1)
    sec = dict(sorted(sec.items(), key=lambda x: -x[1])); hhi = sum((r["weight"] / 100) ** 2 for r in rows); eff = round(1 / hhi, 1)
    hot = round(sum(r["weight"] for r in rows if r["rsi"] is not None and r["rsi"] > 70), 1)
    al = [a for a in R.get("alerts", []) if a["symbol"] in {r["symbol"] for r in rows}]
    mv = {m["symbol"]: m for m in R.get("movers", {}).get("gainers", []) + R.get("movers", {}).get("losers", [])}
    since = []
    for r in rows:
        if last_ranks and r["symbol"] in last_ranks:
            d = last_ranks[r["symbol"]] - r["rank"]
            if abs(d) >= 20: since.append({"symbol": r["symbol"], "from": last_ranks[r["symbol"]], "to": r["rank"], "change": d})
    top = max(rows, key=lambda r: r["weight"]); look = []
    if top["weight"] > 25: look.append(f"{top['symbol']} is {top['weight']}% of the portfolio, so one company drives a large part of the result.")
    if next(iter(sec.values())) > 40: look.append(f"{next(iter(sec))} is {next(iter(sec.values()))}% of the portfolio, so one sector's mood matters a lot.")
    if mix["Bottom third"] >= 30: look.append(f"{mix['Bottom third']}% of the money sits in stocks ranked in the bottom third today: " + ", ".join(r["symbol"] for r in rows if r["band"] == "Bottom third")[:80] + ".")
    if hot >= 25: look.append(f"{hot}% is in stocks with RSI above 70 (a sharp recent rise).")
    if len(rows) < 5: look.append("With fewer than 5 holdings, each one has a large effect on the result.")
    weak_f = [f for f in FACT if fac[f] is not None and fac[f] < 40]
    if weak_f: look.append("On average the portfolio is weak on " + " and ".join(FNAME[f] for f in weak_f) + " (below 40/100).")
    strong_f = [f for f in FACT if fac[f] is not None and fac[f] >= 60]
    good = ["On average the portfolio is strong on " + " and ".join(FNAME[f] for f in strong_f) + " (60/100 or more)."] if strong_f else []
    for a in al[:6]: look.append(f"{a['symbol']}: {a['alert']}. {a['detail']}")
    if sum(1 for r in rows if r["pnl_pct"] < -20): look.append("Down more than 20% from your buy price: " + ", ".join(r["symbol"] for r in rows if r["pnl_pct"] < -20) + ". The ranking cannot say if this is a normal dip or a problem; re-read their latest results.")
    heads = [{"symbol": r["symbol"], **i} for r in rows if r["news"] for i in r["news"]["items"][:1]][:6]
    return {"date": R["date"], "total_stocks_ranked": n, "totals": {"invested": round(tot_i, 2), "value": round(tot_v, 2), "pnl": round(tot_v - tot_i, 2), "pnl_pct": round((tot_v / tot_i - 1) * 100, 2)},
            "portfolio_score": overall, "factor_scores": fac, "rank_band_mix_pct": mix, "sector_pct": sec, "effective_number_of_stocks": eff, "holdings_count": len(rows), "overheated_pct": hot,
            "holdings": sorted(rows, key=lambda r: -r["weight"]), "things_to_look_at": look, "looks_healthy": good, "alerts": al, "since_last_visit": since, "headlines": heads, "not_covered": miss,
            "how_to_read": "Portfolio score is your holdings' overall scores weighted by value. Rank bands split all ranked stocks into thirds. These describe past numbers; they are not advice, not a prediction, and not a tip to buy or sell.",
            "disclaimer": "Education from past data. StockScopes is not a SEBI-registered investment adviser."}
