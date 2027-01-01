import json, os, random, tempfile, unittest
os.environ["ALBANA_DATA"] = tempfile.mkdtemp()
from albana import core, memory, portfolio

def mk(seed, n=40, drift=0.0):
    random.seed(seed)
    scan = [{"symbol": f"S{i}", "price": 100 + i, "pct": random.uniform(-3, 3) + drift, "ret_1m": random.uniform(-10, 12), "ret_3m": random.uniform(-20, 25),
             "trend": random.choice(["Bullish", "Neutral", "Bearish"]), "rsi": random.uniform(20, 85), "from_high": -random.uniform(0, 40), "vol_ratio": random.uniform(.4, 2.2)} for i in range(n)]
    scr = [{"symbol": f"S{i}", "name": f"Brand{i} Holdings", "sector": ["Tech", "Bank"][i % 2], "pe": 20, "roe": 15, "profit_margin": 12, "debt_equity": .5, "rev_growth": 8} for i in range(n)]
    return scan, scr

class T(unittest.TestCase):
    def test_day_and_history(self):
        for d in range(1, 31):
            day = core.read_day(*mk(d), f"2026-11-{d:02d}") if d < 31 else None
            c = core.compact(day); memory.save_day(c)
        h = memory.load_history(); self.assertEqual(len(h), 30)
        today = h[-1]; self.assertIn(today["regime"]["label"], ["Strong", "Positive", "Mixed", "Weak", "Stressed"])
        tr = memory.track(h[:-1], today, (5,)); self.assertGreater(tr[5]["days"], 0)
        a = memory.analogs(h[:-1], today); self.assertGreater(a["found"], 0)
        p = portfolio.check([{"symbol": "S1", "amount": 1000}, {"symbol": "S2", "amount": 3000}, {"symbol": "NOPE", "amount": 5}], today)
        self.assertEqual(p["not_covered"], ["NOPE"]); self.assertAlmostEqual(sum(r["weight"] for r in p["holdings"]), 100, delta=.2)
    def test_rules_are_stable(self):
        r = {"symbol": "X", "price": 10, "pct": 1, "ret_1m": 5, "ret_3m": 20, "trend": "Bullish", "rsi": 60, "from_high": -1, "vol_ratio": 2}
        a = core.stock(r); self.assertEqual(a, core.stock(r)); self.assertEqual(a["lean"], "Positive")
    def test_conflict(self):
        r = {"symbol": "X", "price": 10, "pct": -2, "ret_1m": -8, "ret_3m": 10, "trend": "Bullish", "rsi": 80, "from_high": -4, "vol_ratio": 2}
        self.assertTrue(core.stock(r)["conflicts"])
    def test_api(self):
        import app as A
        day = core.read_day(*mk(99), "2026-12-01"); json.dump({"date": "2026-12-01", "regime": day["regime"], "stocks": day["stocks"], "track": {}}, open(os.path.join(memory.DATA, "latest.json"), "w"))
        c = A.app.test_client()
        self.assertEqual(c.get("/health").status_code, 200)
        j = c.get("/v1/today").get_json(); self.assertIn("positive", j)
        self.assertEqual(c.get("/v1/stock/S1").status_code, 200); self.assertEqual(c.get("/v1/stock/ZZZ").status_code, 404)
        self.assertEqual(c.post("/v1/portfolio", json={"holdings": [{"symbol": "S1", "amount": 5}, {"symbol": "S2", "amount": 5}]}).status_code, 200)
        self.assertEqual(c.post("/v1/portfolio", json={}).status_code, 400)
    def test_rank(self):
        from albana import rank
        for d, drift in ((1, 0), (2, 0)):
            scan, scr = mk(d, 60)
            rk = rank.build(scan, scr, f"2026-12-0{d}"); self.assertIsNotNone(rk); rank.save(rk)
        h = rank.load_all(); a, b = h[-1], h[-2]
        self.assertEqual(sorted(v["rank"] for v in a["stocks"].values())[0], 1)
        m = rank.movers(a, b); self.assertTrue(m["gainers"] and m["losers"])
        self.assertIsInstance(rank.alerts(a, b), list)
        i = rank.insight(next(iter(a["stocks"])), a, b); self.assertGreaterEqual(len(i["points"]), 3)
        json.dump({"date": a["date"], "n": a["n"], "stocks": a["stocks"], "movers": m, "alerts": [], "prev_date": b["date"]}, open(os.path.join(memory.DATA, "rank_latest.json"), "w"))
        import app as A; c = A.app.test_client()
        j = c.get("/v1/rank?sort=quality&limit=5").get_json(); self.assertEqual(len(j["stocks"]), 5); self.assertGreaterEqual(j["stocks"][0]["quality"], j["stocks"][4]["quality"])
        self.assertEqual(c.get("/v1/rank?sort=bad").status_code, 400); self.assertEqual(c.get("/v1/movers").status_code, 200)
        self.assertEqual(c.get("/v1/insight/" + next(iter(a["stocks"]))).status_code, 200)
    def test_news(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from datetime import datetime, timezone
        from email.utils import format_datetime
        now = format_datetime(datetime.now(timezone.utc))
        heads = ["Brand3 Holdings shares surge after record profit and strong order wins", "Brand3 Holdings gets large order from government client", "Brand3 Holdings announces dividend and buyback",
                 "Brand5 Holdings faces SEBI probe, shares plunge on fraud concern", "Markets end flat as investors wait for policy"]
        xml = "<rss><channel>" + "".join(f"<item><title>{h}</title><link>http://x/{i}</link><pubDate>{now}</pubDate></item>" for i, h in enumerate(heads)) + "</channel></rss>"
        class H(BaseHTTPRequestHandler):
            def do_GET(s): s.send_response(200); s.end_headers(); s.wfile.write(xml.encode())
            def log_message(*a): pass
        srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        from albana import news, rank
        scan, scr = mk(7, 60)
        p, n = news.build(scr, [f"http://127.0.0.1:{srv.server_port}/rss"])
        self.assertEqual(n, 5); self.assertEqual(p["S3"]["n"], 3); self.assertEqual(p["S3"]["tone"], "Mostly positive"); self.assertTrue(p["S5"]["risk_headlines"])
        self.assertGreater(p["S3"]["score"], 50); self.assertLess(p["S5"]["score"], 50)
        rk = rank.build(scan, scr, "2026-12-09", p); self.assertIn("news_pulse", rk["stocks"]["S3"]); self.assertIsNone(rk["stocks"]["S9"]["news"])
        al = rank.alerts(rk, None); self.assertTrue(any(a["alert"] == "Risk headline" and a["symbol"] == "S5" for a in al)); self.assertTrue(any(a["alert"] == "News spike" and a["symbol"] == "S3" for a in al))
        i = rank.insight("S3", rk, None); self.assertTrue(any("headline" in x.lower() for x in i["points"]))
    def test_extras(self):
        from albana import rank
        for d in range(1, 9):
            rk = rank.build(*mk(d, 60), f"2026-12-{d:02d}"); rank.save(rk)
        h = rank.load_all(); a, b = h[-1], h[-2]
        secs = rank.sectors(a, b); self.assertTrue(secs and secs[0]["avg_overall"] >= secs[-1]["avg_overall"])
        sym = next(iter(a["stocks"])); self.assertEqual(len(rank.similar(sym, a)), 5); self.assertEqual(len(rank.history_of(sym, h)), 8)
        self.assertIsInstance(rank.changelog(sym, h), list);
        st = rank.streaks(h, 40, 1); self.assertTrue(st["leaders"]); self.assertIn("note", rank.rank_track(h[:-1], a, (1,)))
        txt = rank.summary(a, b, rank.movers(a, b), rank.alerts(a, b), secs); self.assertIn("ranked", txt)
        json.dump({"date": a["date"], "n": a["n"], "stocks": a["stocks"], "movers": rank.movers(a, b), "alerts": rank.alerts(a, b), "prev_date": b["date"], "sectors": secs, "streaks": st, "rank_track": {}, "summary": txt}, open(os.path.join(memory.DATA, "rank_latest.json"), "w"))
        import app as A; A._rk["d"] = None; c = A.app.test_client()
        for u in ("/v1/summary", "/v1/sectors", "/v1/streaks", "/v1/rank-track", f"/v1/history/{sym}", f"/v1/similar/{sym}", f"/v1/changes/{sym}"): self.assertEqual(c.get(u).status_code, 200, u)
        w = c.post("/v1/watch", json={"symbols": [sym, "NOPE"]}).get_json(); self.assertEqual(len(w["stocks"]), 1); self.assertEqual(w["not_covered"], ["NOPE"])
    def test_holdings(self):
        from albana import rank, portfolio
        for d in range(1, 4): rank.save(rank.build(*mk(d, 80), f"2026-12-0{d}"))
        h = rank.load_all(); a, b = h[-1], h[-2]; mv = rank.movers(a, b); al = rank.alerts(a, b)
        R = {"date": a["date"], "n": a["n"], "stocks": a["stocks"], "movers": mv, "alerts": al}
        hold = [{"symbol": "S1", "quantity": 10, "buy_price": 90}, {"symbol": "S2", "quantity": 5, "buy_price": 150}, {"symbol": "S3", "quantity": 20, "buy_price": 100}, {"symbol": "NOPE", "quantity": 1, "buy_price": 1}]
        r = portfolio.insights(hold, R, {"S1": b["stocks"]["S1"]["rank"] + 40}); self.assertEqual(r["not_covered"], ["NOPE"]); self.assertEqual(r["holdings_count"], 3)
        self.assertAlmostEqual(sum(x["weight"] for x in r["holdings"]), 100, delta=.3); self.assertTrue(r["things_to_look_at"]); self.assertTrue(r["since_last_visit"])
        self.assertIn("error", portfolio.insights([{"symbol": "NOPE", "quantity": 1, "buy_price": 1}], R))
        json.dump({**R, "prev_date": b["date"], "sectors": [], "streaks": {}, "rank_track": {}, "summary": ""}, open(os.path.join(memory.DATA, "rank_latest.json"), "w"))
        import app as A; A._rk["d"] = None; c = A.app.test_client()
        j = c.post("/v1/holdings", json={"holdings": hold}).get_json(); self.assertEqual(j["holdings_count"], 3)
        self.assertEqual(c.post("/v1/holdings", json={"holdings": []}).status_code, 400)
    def test_personalities(self):
        from albana import personalities as P
        s = {"momentum": 40, "quality": 80, "value": 70, "safety": 60}; self.assertEqual(P.label(s), ["quality_on_sale"])
        self.assertEqual(P.label({"momentum": 80, "quality": 20, "value": 50, "safety": 50}), ["momentum_without_substance"])
        self.assertEqual(P.label({"momentum": 50, "quality": None, "value": 50, "safety": 50}), [])
        R = {"date": "d", "stocks": {"A": {"rank": 1, "overall": 70, **s, "sector": "X"}}}
        b = P.build(R); self.assertEqual(sum(t["count"] for t in b["types"]), 1); self.assertEqual(P.of(R, "A")["labels"][0]["name"], "Quality on sale"); self.assertIsNone(P.of(R, "Z"))
    def test_drafts(self):
        from albana import rank, drafts
        for d in range(1, 4): rank.save(rank.build(*mk(d, 80), f"2026-12-0{d}"))
        h = rank.load_all(); a, b = h[-1], h[-2]; secs = rank.sectors(a, b)
        R = {"date": a["date"], "n": a["n"], "stocks": a["stocks"], "movers": rank.movers(a, b), "alerts": rank.alerts(a, b), "sectors": secs, "summary": rank.summary(a, b, rank.movers(a, b), rank.alerts(a, b), secs)}
        w = drafts.market_wrap(R); self.assertIn("[ad]", w["body"]); self.assertIn("not a SEBI", w["body"]); self.assertTrue(w["to_add_yourself"])
        for bad in ("buy ", "sell ", "target price", "will rise"): self.assertNotIn(bad, w["body"].lower())
        self.assertTrue(drafts.stock_explainer(R, next(iter(a["stocks"])))); self.assertIsNone(drafts.stock_explainer(R, "NOPE"))
        if secs: self.assertTrue(drafts.sector_focus(R, secs[0]["sector"]))
        for d in range(4, 12): rank.save(rank.build(*mk(d, 80), f"2026-12-{d:02d}"))
        h = rank.load_all(); wk = drafts.weekly(h[:-1], {"date": h[-1]["date"], "stocks": h[-1]["stocks"]}); self.assertTrue(wk and "[ad]" in wk["body"] and wk["to_add_yourself"])
        os.makedirs(os.path.join(memory.DATA, "drafts"), exist_ok=True); json.dump(wk, open(os.path.join(memory.DATA, "drafts", "weekly-x.json"), "w"))
        json.dump({"date": "x", "n": 1, "stocks": {}}, open(os.path.join(memory.DATA, "rank_latest.json"), "w"))
        import app as A; A._rk["d"] = None; self.assertEqual(A.app.test_client().get("/v1/draft?type=weekly").status_code, 200)
        for d in range(4, 12): os.remove(os.path.join(rank.rdir(), f"2026-12-{d:02d}.json"))
if __name__ == "__main__": unittest.main()
