"""Run once a day after the market closes: fetch the numbers, read the day, save it. Used by the GitHub Action."""
import json, os, sys, urllib.request
from datetime import datetime, timezone, timedelta
from .core import read_day, compact
from . import rank, news as newsmod
from .memory import save_day, load_history, track, hist_dir, DATA

SOURCE = os.environ.get("SOURCE_API", "https://stockscopes-api.onrender.com").rstrip("/")

def fetch(path, tries=4):
    last = None
    for i in range(tries):            # the free Render API may need a minute to wake up
        try:
            with urllib.request.urlopen(urllib.request.Request(SOURCE + path, headers={"User-Agent": "albana/1"}), timeout=90) as r:
                d = json.loads(r.read().decode())
            for k in ("data", "rows", "items", "results", "stocks"):
                if isinstance(d, dict) and isinstance(d.get(k), list): return d[k]
            if isinstance(d, list): return d
            if isinstance(d, dict) and d.get("building"): last = "API is still building its data"
        except Exception as e: last = e
    raise RuntimeError(f"Could not fetch {path}: {last}")

def main():
    ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    if ist.weekday() >= 5 and not os.environ.get("ALBANA_FORCE"):
        print("Weekend: markets closed, nothing to save."); return
    scan, scr = fetch("/api/scanner"), fetch("/api/screener"); date = ist.strftime("%Y-%m-%d")
    pulses, n_items = {}, 0
    try: pulses, n_items = newsmod.build(scr); newsmod.save(date, pulses)
    except Exception as e: print('News skipped:', e)
    print('News:', n_items, 'headlines,', len(pulses), 'companies matched')
    rk = rank.build(scan, scr, date, pulses)
    if rk:
        hist = rank.load_all(); prev = rank.previous(rk, hist); rank.save(rk)
        mv = rank.movers(rk, prev); al = rank.alerts(rk, prev); secs = rank.sectors(rk, prev); hist_all = hist + [rk]
        with open(os.path.join(DATA, "rank_latest.json"), "w") as f:
            json.dump({"date": date, "n": rk["n"], "stocks": rk["stocks"], "movers": mv, "alerts": al, "prev_date": prev["date"] if prev else None, "sectors": secs,
                       "streaks": rank.streaks(hist_all), "rank_track": rank.rank_track(hist, rk), "summary": rank.summary(rk, prev, mv, al, secs)}, f, separators=(",", ":"))
        for old in sorted(os.listdir(rank.rdir()))[:-120]: os.remove(os.path.join(rank.rdir(), old))
        print("Ranked", rk["n"], "stocks")
        if ist.weekday() == 4 or os.environ.get("ALBANA_WEEKLY"):          # Friday: leave a week-in-review draft for the editor
            try:
                from . import drafts
                wd = drafts.weekly(hist, {"date": date, "stocks": rk["stocks"]})
                if wd:
                    dd = os.path.join(DATA, "drafts"); os.makedirs(dd, exist_ok=True)
                    json.dump(wd, open(os.path.join(dd, f"weekly-{date}.json"), "w"))
                    for old in sorted(os.listdir(dd))[:-12]: os.remove(os.path.join(dd, old))
                    print("Weekly draft saved")
            except Exception as e: print("Weekly draft skipped:", e)
    day = read_day(scan, scr, date)
    if not day: print("Not enough rows to read the day."); sys.exit(1)
    c = compact(day); save_day(c)
    hist = [h for h in load_history() if h["date"] != c["date"]]
    with open(os.path.join(DATA, "latest.json"), "w") as f:
        json.dump({"date": c["date"], "regime": day["regime"], "stocks": day["stocks"], "track": track(hist, c)}, f, separators=(",", ":"))
    for old in sorted(os.listdir(hist_dir()))[:-400]: os.remove(os.path.join(hist_dir(), old))   # keep about 400 trading days
    print("Saved", c["date"], day["regime"]["label"], len(day["stocks"]), "stocks")

if __name__ == "__main__": main()
