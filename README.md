Albana 40 Chor (backend)

A small market reader for StockScopes. It reads the daily numbers (price, trend, RSI, volume, ratios), describes the market mood, gives each stock a lean (Positive, Neutral, Cautious) with plain reasons, and then checks its own leans against what happened later. It uses fixed rules and statistics, no outside AI, and it does not promise prices.

What it has that a normal screener does not

• Market mood with a 0 to 100 score from breadth, trend, strength and nearness to highs.
• Agreement: how many of its signals point the same way for each stock.
• Conflict flags: for example "uptrend, but today's fall came on heavy volume".
• Self-scoring track record: after 5 and 20 days, did Positive stocks beat the middle stock? Higher scores should do better; the check by score band shows whether they really do.
• Look-alike days: the past days that looked most like today and how the market moved after them.
• Portfolio check: send holdings, get weight, lean mix, sector and overheated share, and plain notes. No buy or sell instructions.

Ranking monitor (new)

Every day the job ranks all covered stocks on four factors and overall: momentum (trend, 1 and 3 month moves, nearness to high), quality (profit, returns, growth, debt), value (cheaper than sector peers) and safety (low debt, low beta, RSI not stretched). Overall = 27% momentum + 27% quality + 18% value + 18% safety + 10% news tone, each as a percentile or 0-100 score.

News in the ranking: each day the job reads free RSS headlines (Economic Times, Moneycontrol, Mint, Business Standard and your own stockscopes.in/feed; change them with the NEWS_FEEDS setting), matches them to company names, and scores the wording of the headlines. Only headlines, links and dates are kept, never article text. News carries just 10% because wording is crude; it is left out entirely when no headline matches, so a stock is never ranked down for being unreported. Headlines with risk words (fraud, probe, penalty, resignation, downgrade) raise a "Risk headline" alert, and 3 or more headlines in a day raise a "News spike" alert. Insights and movers quote the actual headlines so you can judge them yourself.
It compares with the last saved day to find rank gainers and losers (with the factor that changed most) and raises alerts: trend turned up or down, RSI crossed 70 or 30, near 52-week high, unusual volume move, big rank jump.

Path 	What
GET /v1/rank?sort=overall|momentum|quality|value|safety|news&sector=Technology&limit=25&offset=0 	The ranking table
GET /v1/movers 	Biggest rank gains and losses since the last reading
GET /v1/alerts 	Today's alerts
GET /v1/news 	Companies with the most headlines, with the headlines and links
GET /v1/insight/TCS 	Rank, sector rank, strongest and weakest area, change since last reading

Ranks describe past numbers by fixed rules. They are not recommendations and not predictions. Movers and alerts appear from the second saved day onward.

More views

GET /v1/summary (daily paragraph) · /v1/sectors (sector strength) · /v1/streaks (steady leaders and laggards) · /v1/rank-track (did the top tenth beat the bottom tenth later?) · /v1/history/TCS (rank over time) · /v1/similar/TCS (stocks with a similar profile) · POST /v1/watch {"symbols":[...]} (ranks, moves and alerts for a watchlist).

Member portfolio insights

POST /v1/holdings {"holdings":[{"symbol","quantity","buy_price"}],"last_ranks":{"TCS":120}} reads a signed-in member's holdings against today's ranking: value and return, portfolio score, average strength on momentum, quality, value and safety, share of money by rank band and sector, effective number of stocks, things to look at (concentration, weak or overheated holdings, alerts, big falls), what looks healthy, rank moves since the last visit and headlines. The website sends only symbols, quantities and buy prices, never a name or email, and nothing is stored on the Albana side.

Connecting the website

In the StockScopes admin open Rankings link, enter the Render address and the same ALBANA_KEY, tick "Show rankings", and save. The site then shows a Rankings page, a "Where it ranks today" box on stock pages and a menu link. The site calls Albana from the server, caches answers, and hides everything if the service has no data.

How it runs (all free, all from your phone)

1. A GitHub Action runs every weekday at 16:35 IST, reads the StockScopes API, and saves data/history/DATE.json and data/latest.json to this repo.
2. Render sees the new commit, redeploys, and the API serves the new files. No database.

Set up

1. GitHub: create a new repository albana, upload everything in this folder (GitHub app or website: Add file, Upload files). Keep the .github folder.
2. GitHub: Settings, Actions, General, Workflow permissions: choose "Read and write permissions".
3. GitHub: Actions tab, "Albana daily reading", Run workflow. After about a minute data/latest.json appears. (If it fails with "Could not fetch", open https://stockscopes-api.onrender.com/api/scanner in your browser to wake it, then run again.)
4. Render: New, Blueprint, choose this repo. Set ALBANA_KEY to a long random password. Free plan sleeps when unused, so the first call after a rest takes about a minute.
5. Test: open https://YOUR-SERVICE.onrender.com/health. Calls to /v1/... need the header X-Albana-Key: your password.

Endpoints

Path 	What
GET /health 	Date of the last reading
GET /v1/today 	Mood, top Positive and Cautious stocks, conflicts
GET /v1/stock/TCS 	One stock: lean, reasons, agreement, rank in its sector
GET /v1/track 	Self-scoring results
GET /v1/analogs 	Look-alike days
POST /v1/portfolio 	Body {"holdings":[{"symbol":"TCS","amount":50000}]}

Be careful

• Do not call the leans "predictions" or "tips". Telling people which stocks will rise needs SEBI registration. Show mood, reasons and the track record.
• Wait for 60+ days of history and a hit rate clearly above 50% before showing leans to visitors.
• Keep ALBANA_KEY secret. The website's PHP should call Albana from the server so the key never reaches a browser.

Test

python3 -m unittest tests.test_albana

Weekly draft

Every Friday the daily job also saves a week-in-review article draft in data/drafts/. It appears in the website under Admin > Draft from Albana > Week in review. Run it by hand with ALBANA_WEEKLY=1.

Stock personalities

GET /v1/personalities groups stocks into plain-English types (Quality on sale, Steady compounder, Priced for perfection, Momentum without substance, Cheap for a reason, Calm and safe, Under pressure) from fixed score thresholds. GET /v1/personality/<symbol> gives one stock labels. Past numbers only; not advice.
