"""Article drafts written from the saved numbers by fixed rules. They give a writer the facts, a structure and the questions to answer;
they are starting points to be edited, never to be published as they are. Past numbers only: no buy/sell, targets or predictions."""
from html import escape as h
from .rank import insight, FACT

DISC = "StockScopes is not a SEBI-registered investment adviser. This article describes past data for education. It is not a recommendation, a target or a prediction."
NAMES = {"momentum": "price momentum", "quality": "business quality", "value": "valuation", "safety": "safety", "news": "news tone"}

def _wrap(title, excerpt, kw, cat, tags, blocks, todo, date):
    body = []
    for i, (head, paras) in enumerate(blocks):
        body.append(f"<h2>{h(head)}</h2>")
        body += [p if p.startswith("<") else f"<p>{h(p)}</p>" for p in paras]
        if i == 1: body.append("[ad]")
    body.append(f"<p><em>Data as of {h(date)}. {h(DISC)}</em></p>")
    return {"title": title, "slug": "-".join("".join(c if c.isalnum() else " " for c in title.lower()).split())[:70], "excerpt": excerpt[:300], "meta_title": title[:60],
            "keywords": kw, "category": cat, "tags": tags, "body": "\n".join(body), "status": "draft",
            "to_add_yourself": todo, "note": "A starting draft built from numbers. Add your own explanation, examples and sources before publishing, and publish only what you could defend."}

def market_wrap(R):
    d = R["date"]; secs = R.get("sectors") or []; mv = R.get("movers") or {}; al = R.get("alerts") or []
    kinds = {}
    for a in al: kinds[a["alert"]] = kinds.get(a["alert"], 0) + 1
    blocks = [("What the numbers show", [R.get("summary") or f"{R['n']} stocks were ranked on {d}."])]
    if secs:
        rows = "".join(f"<tr><td>{h(s['sector'])}</td><td>{s['avg_overall']}</td><td>{s['uptrend_pct']}%</td><td>{'' if s['change_vs_last'] is None else format(s['change_vs_last'], '+')}</td></tr>" for s in secs[:8])
        blocks.append(("Sectors at a glance", ["<table><thead><tr><th>Sector</th><th>Average score</th><th>Stocks in uptrend</th><th>Change since last reading</th></tr></thead><tbody>" + rows + "</tbody></table>",
                       f"{secs[0]['sector']} had the highest average score and {secs[-1]['sector']} the lowest."]))
    mvl = [f"{g['symbol']} moved up {g['rank_change']} places: {g['reason']}." for g in (mv.get("gainers") or [])[:4]] + [f"{l['symbol']} slipped {abs(l['rank_change'])} places: {l['reason']}." for l in (mv.get("losers") or [])[:3]]
    blocks.append(("Biggest rank changes", mvl or ["No earlier reading is saved yet to compare with."]))
    if kinds: blocks.append(("Signals worth reading about", ["Counts today: " + ", ".join(f"{n} {k.lower()}" for k, n in sorted(kinds.items(), key=lambda x: -x[1])[:6]) + "."]))
    todo = ["Explain in your own words why the strongest and weakest sectors may look this way (results season, rates, commodity prices). Cite the source.",
            "Pick one stock from the movers list and add what its company said or reported (link the exchange filing).",
            "Add one chart or example a reader can check themselves."]
    return _wrap(f"Indian stock market wrap: sector scores and rank changes on {d}", f"A data-based look at sector scores, rank movers and signals for {d}.", "market wrap, sector scores, Indian stocks", "markets", ["market-wrap", "sectors"], blocks, todo, d)

def sector_focus(R, name):
    secs = {s["sector"].lower(): s for s in R.get("sectors") or []}; s = secs.get((name or "").lower())
    if not s: return None
    st = [(k, v) for k, v in R["stocks"].items() if v["sector"].lower() == name.lower()]; st.sort(key=lambda t: t[1]["rank"])
    rows = "".join(f"<tr><td>{h(k)}</td><td>{v['rank']}</td><td>{v['overall']}</td><td>{v['trend']}</td></tr>" for k, v in st[:10])
    blocks = [("Where the sector stands", [f"Across {s['stocks']} {s['sector']} stocks the average score is {s['avg_overall']}/100, with {s['uptrend_pct']}% in an uptrend. Average momentum is {s['avg_momentum']} and average quality {s['avg_quality']}."]),
              ("Highest-scoring stocks in the sector", ["<table><thead><tr><th>Stock</th><th>Overall rank</th><th>Score</th><th>Trend</th></tr></thead><tbody>" + rows + "</tbody></table>"]),
              ("How the scores are built", ["Each stock gets a score from price momentum, business quality, valuation against sector peers, safety and news tone. It describes past numbers and does not predict prices."])]
    todo = [f"Explain what drives {s['sector']} in India: demand, regulation, input costs. Name your sources.", "Compare two companies from the table on something the table does not show, such as business model or recent results.", "Add a short list of risks specific to the sector."]
    return _wrap(f"{s['sector']} stocks in India: how the sector scores today", f"Scores, trend share and top-ranked {s['sector']} stocks from StockScopes data.", f"{s['sector']} stocks, sector analysis", "markets", [s["sector"].lower().replace(" ", "-")], blocks, todo, R["date"])

def stock_explainer(R, sym):
    i = insight(sym.upper(), R, None)
    if not i: return None
    sc = {f: i[f] for f in FACT if i.get(f) is not None}
    rows = "".join(f"<tr><td>{NAMES[f]}</td><td>{int(v)}/100</td></tr>" for f, v in sc.items())
    blocks = [("The numbers in brief", i["points"][:2]),
              ("Score by area", ["<table><thead><tr><th>Area</th><th>Score</th></tr></thead><tbody>" + rows + "</tbody></table>", i["how_ranked"]]),
              ("Trend and recent moves", [x for x in i["points"][2:]] or ["No further notes from the saved data."])]
    todo = [f"Describe what {sym.upper()} actually does and how it earns money, in your own words.", "Add the latest quarterly result from the company's filing, with a link.", "Say plainly what the score does not capture. Do not suggest what readers should do with the stock."]
    return _wrap(f"{sym.upper()} share: scores, trend and sector rank explained", f"What StockScopes data shows for {sym.upper()}: overall rank, strengths, weak areas and recent changes.", f"{sym.lower()} share, {sym.lower()} analysis", "markets", [sym.lower()], blocks, todo, R["date"])

def weekly(hist, R):
    """Week-in-review draft: compares the latest reading with the one about a week earlier."""
    d = R["date"]
    from datetime import date as D
    old = [x for x in hist if x["date"] < d and (D.fromisoformat(d) - D.fromisoformat(x["date"])).days >= 5]
    if not old: return None
    o = old[-1]; now = R["stocks"]
    ch = sorted(((o["stocks"][s]["rank"] - v["rank"], s) for s, v in now.items() if s in o["stocks"]), reverse=True)
    up, down = [c for c in ch if c[0] > 0][:5], [c for c in ch[::-1] if c[0] < 0][:5]
    import pandas as pd
    def secavg(day):
        df = pd.DataFrame([{"sector": v["sector"], "o": v["overall"]} for v in day["stocks"].values() if v["sector"]])
        g = df.groupby("sector").o.agg(["mean", "count"]); return g[g["count"] >= 3]["mean"].to_dict()
    a, b = secavg(R), secavg(o); sc = sorted(((a[k] - b[k], k) for k in a if k in b), reverse=True)
    blocks = [("The week in one paragraph", [f"Between {o['date']} and {d}, {len(ch)} stocks could be compared. " + (f"{sc[0][1]} improved the most in average score ({sc[0][0]:+.1f} points) and {sc[-1][1]} slipped the most ({sc[-1][0]:+.1f}). " if sc else "") + "Scores describe past numbers by fixed rules."])]
    if sc:
        rows = "".join(f"<tr><td>{h(k)}</td><td>{b[k]:.1f}</td><td>{a[k]:.1f}</td><td>{v:+.1f}</td></tr>" for v, k in sc[:6] + ([] if len(sc) <= 6 else sc[-3:]))
        blocks.append(("Sector scores: this week against last", ["<table><thead><tr><th>Sector</th><th>" + h(o["date"]) + "</th><th>" + h(d) + "</th><th>Change</th></tr></thead><tbody>" + rows + "</tbody></table>"]))
    blocks.append(("Stocks that moved most in the ranking", [f"{s} rose {c} places, to rank {now[s]['rank']}." for c, s in up] + [f"{s} fell {abs(c)} places, to rank {now[s]['rank']}." for c, s in down] or ["No comparable moves."]))
    todo = ["Pick the sector that improved most and explain, with a source, what happened in that industry this week.", "Pick one stock from the movers and add its latest filing or announcement with a link.", "Write two sentences on what you are watching next week. Describe events (results dates, policy meetings), not price calls."]
    return _wrap(f"Week in review: sector scores and rank changes, {o['date']} to {d}", f"How sector scores and stock ranks changed over the week to {d}, from StockScopes data.", "weekly market review, sector scores, rank changes", "markets", ["weekly-review", "sectors"], blocks, todo, d)
