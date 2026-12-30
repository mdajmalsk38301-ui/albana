"""News pulse: reads free RSS headlines, matches them to covered companies, and scores the wording.
Only headlines, links and dates are kept (not article text). Tone counts finance words in the headline and is crude on purpose:
it can be wrong on any single headline, so it moves ranks only a little (10%) and the headlines themselves are always shown."""
import json, os, re, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from .memory import DATA

FEEDS = [u.strip() for u in os.environ.get("NEWS_FEEDS", ",".join([
    "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms", "https://www.moneycontrol.com/rss/marketreports.xml",
    "https://www.livemint.com/rss/markets", "https://www.business-standard.com/rss/markets-106.rss", "https://www.stockscopes.in/feed"])).split(",") if u.strip()]
POS = set("rise rises rose gain gains surge surges jumps jump record strong beats beat growth profit higher upgrade upgraded wins won approval approved boost improves improved expands order orders dividend bonus buyback".split())
NEG = set("fall falls fell drop drops slump slumps plunge plunges loss losses weak miss misses decline cut cuts downgrade downgraded probe penalty fraud default delays delay lower warning concern concerns resigns raid ban".split())
RISK = re.compile(r"\b(fraud|probe|raid|default|penalty|sebi order|show.cause|insolvency|resigns?|downgrade[sd]?|ban(ned)?|investigation|scam)\b", re.I)
EVENTS = {"Results": r"\b(q[1-4]\b|quarterly|results?|net profit|earnings)", "Dividend or bonus": r"\b(dividend|bonus|buyback|split)", "Deal": r"\b(acquir\w+|merger|takeover|stake|demerger)",
          "Order or expansion": r"\b(order|contract|capacity|expansion|launch)", "Regulatory": r"\b(sebi|rbi|penalty|ban|probe|tax)", "Fund raising": r"\b(ipo|qip|rights issue|raises?)"}
STOP = {"limited", "ltd", "india", "indian", "industries", "company", "corporation", "corp", "and", "bank", "finance", "financial", "services", "the", "of"}

def _get(url, timeout=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 albana-news/1"}), timeout=timeout) as r: return r.read()

def _date(t):
    if not t: return None
    try: d = parsedate_to_datetime(t)
    except Exception:
        try: d = datetime.fromisoformat(t.replace("Z", "+00:00"))
        except Exception: return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def fetch_items(feeds=None, max_age_h=96):
    out, seen, cutoff = [], set(), datetime.now(timezone.utc) - timedelta(hours=max_age_h)
    for u in feeds or FEEDS:
        try: root = ET.fromstring(_get(u))
        except Exception: continue
        src = re.sub(r"^www\.", "", re.sub(r"https?://", "", u).split("/")[0])
        for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
            g = lambda n: (it.findtext(n) or it.findtext("{http://www.w3.org/2005/Atom}" + n) or "").strip()
            title = re.sub(r"<[^>]+>", "", g("title")); link = g("link") or (it.find("{http://www.w3.org/2005/Atom}link").get("href", "") if it.find("{http://www.w3.org/2005/Atom}link") is not None else "")
            d = _date(g("pubDate") or g("published") or g("updated"))
            k = re.sub(r"\W+", "", title.lower())[:80]
            if len(title) < 15 or k in seen or (d and d < cutoff): continue
            seen.add(k); out.append({"title": title[:220], "link": link, "source": src, "time": d.isoformat() if d else ""})
    return out

def _names(scr):
    """symbol -> regex for the company name or symbol, built once."""
    pats = {}
    for sym, r in scr.items():
        alts = []
        if len(sym) >= 4: alts.append(re.escape(sym.lower()))
        toks = [t for t in re.findall(r"[a-z0-9&]+", str(r.get("name") or "").lower()) if t not in STOP]
        if toks:
            core = " ".join(toks[:2]) if len(toks) > 1 else toks[0]
            if len(core) >= 5: alts.append(re.escape(core))
        if alts: pats[sym] = re.compile(r"(?<![a-z0-9])(" + "|".join(alts) + r")(?![a-z0-9])")
    return pats

def match(items, scr):
    """Returns {symbol: [items]} (a headline may match several companies, up to 4)."""
    pats = _names(scr); out = {}
    for it in items:
        low = it["title"].lower(); hits = [s for s, p in pats.items() if p.search(low)][:4]
        for s in hits: out.setdefault(s, []).append(it)
    return out

def headline_tone(t):
    w = re.findall(r"[a-z]+", t.lower()); p, n = sum(x in POS for x in w), sum(x in NEG for x in w)
    return (p - n) / (p + n + 1)

def pulse(items_for_stock, now=None):
    """Summary for one stock from its headlines."""
    now = now or datetime.now(timezone.utc); its = items_for_stock
    n24 = sum(1 for i in its if i["time"] and (now - datetime.fromisoformat(i["time"])).total_seconds() <= 86400)
    tone = sum(headline_tone(i["title"]) for i in its) / len(its)
    ev = sorted({k for i in its for k, p in EVENTS.items() if re.search(p, i["title"], re.I)}); risk = [i["title"] for i in its if RISK.search(i["title"])]
    score = 50 + 30 * max(-1, min(1, tone * 2)) * min(1, len(its) / 3) - (15 if risk else 0)
    return {"score": round(max(0, min(100, score))), "n": len(its), "n24h": n24, "tone": "Mostly positive" if tone > .15 else "Mostly negative" if tone < -.15 else "Mixed or neutral",
            "events": ev, "risk_headlines": risk[:2], "items": [{"title": i["title"], "source": i["source"], "link": i["link"], "time": i["time"]} for i in sorted(its, key=lambda x: x["time"], reverse=True)[:4]]}

def build(scr_rows, feeds=None):
    scr = {str(r.get("symbol", "")).upper(): r for r in scr_rows if r.get("symbol")}
    items = fetch_items(feeds); m = match(items, scr)
    return {s: pulse(v) for s, v in m.items()}, len(items)

def save(date, pulses):
    d = os.path.join(DATA, "news"); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, date + ".json"), "w") as f: json.dump(pulses, f, separators=(",", ":"))
    for old in sorted(os.listdir(d))[:-30]: os.remove(os.path.join(d, old))
