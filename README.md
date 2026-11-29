# NBA cross-exchange arbitrage research

**Current project direction.** The [Phase 3 market and strategy discovery report](PHASE3.md) compares cross-exchange contracts with single-exchange threshold and outcome portfolios. The [research evidence](phase3-evidence.zip) includes the original public recordings and spreadsheet-ready comparisons. The NBA execution project is paused.

A Windows-compatible Python recorder and paper simulator for pregame, full-game NBA winners on **Polymarket US and Kalshi**. The main research question is whether buying opposite outcomes at the two exchanges can pay back more than the combined cost under *every* permitted settlement. The system records overlapping fixtures even when their terms fail this test. All cash balances and executions are simulated.

## Phase 2 result and Windows quick start

The 32-game campaign rejected all 64 listing pairs on settlement terms. Start with the [Phase 2 findings, measured timings and simulator audit](PHASE2.md) and the [variable definitions](DATA.md). The Git history retains Phase 1.

On this PC open PowerShell in the checkout. The prepared environment includes the optional stream libraries. The first three commands reproduce the campaign from the saved database without an internet connection. The last command starts a separate, unattended public-data recording for up to 50 upcoming games in the next 96 hours.

~~~powershell
.\.venv\Scripts\python.exe audit.py --db phase2-campaign.sqlite
.\.venv\Scripts\python.exe nba.py --db phase2-campaign.sqlite analyze --grid --out exports/phase2-campaign
.\.venv\Scripts\python.exe study.py --db phase2-campaign.sqlite --out exports/phase2-campaign
.\.venv\Scripts\python.exe run_research.py
~~~

Use another PowerShell in the same folder to run **py nba.py --db nba-live.sqlite status** or **Get-Content .\nba-live.sqlite.log -Tail 15 -Wait**. Ctrl+C in the collector window stops collection. Restart the same command to append to the same tape. The supervisor locks the database against a second supervisor, rotates logs and restarts exited collectors with backoff. Closing the terminal or sleeping the PC interrupts observation. With both venues' existing authorized credentials set privately, **run_research.py --stream** starts both discovery and the push feed.

## Test it in five minutes

Open PowerShell with Git and Python 3.13 or newer installed. For an existing clone, open PowerShell in that checkout and start at the test command. Public collection, the database, replay and CSV export use the Python standard library.

~~~powershell
git clone https://github.com/KlausWintersberger/tradingbot-arbitrage.git
cd tradingbot-arbitrage
py -m unittest -v
py nba.py --db trial.sqlite collect --cycles 5 --games 2 --verify
py nba.py --db trial.sqlite status
py audit.py --db trial.sqlite
py nba.py --db trial.sqlite analyze --grid --out trial-export
Import-Csv .\trial-export\matches.csv | Select-Object -First 6
Import-Csv .\trial-export\metrics.csv | Format-Table capital,latency_ms,detected,executable,attempts,realized_pnl
~~~

Use **python** in place of **py** if that is your installed launcher. A sweep log shows the book count per venue. A line containing **quote_check** compares the recorded best bid and ask against a separate exchange endpoint. A changing quote can differ between the two requests. Inspect receipt times before interpreting a mismatch. An empty export with headers can be correct when the schedule contains no overlapping open games. Add **--require-both** for a smoke test that exits with an error when either feed or a common fixture is missing.

For a repeatable offline test, download the zipped **nba-paper-sample** from a successful GitHub Actions run while its artifact is available. Extract it, then pass the full path of its **nba.sqlite** to **--db**. The same analyze and status commands work offline. Synthetic prices and settlement vectors exist only in the test suite. [Verified sample run](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46316551807)

## Collect, monitor, stop and restart

Run each long-running command in a separate PowerShell window in the project directory. Start one collector per database. Keep the PC awake and its clock synchronized. The default selects the next two distinct games within 48 hours. To cover a larger slate, increase **--games** and monitor the resulting sweep time.

~~~powershell
py nba.py --db nba.sqlite collect --games 8 --hours 48 --verify 2>&1 | Tee-Object -FilePath collector.log -Append
~~~

~~~powershell
py nba.py --db nba.sqlite watch --capital 100 --latency 500 --quantity 10
~~~

~~~powershell
py nba.py --db nba.sqlite status
py nba.py --db nba.sqlite analyze --grid --out exports
~~~

The first command continues until **Ctrl+C**. The second reconstructs paper balances from the tape, follows newly committed sweeps and prints metrics. The third and fourth return immediately after reading the database. Use a distinct output directory for each research run you intend to keep. Restart the collector with the same database to append new observations. Restart watch with the same settings to reconstruct state. A sample cannot recover ticks missed while the PC or exchange was offline. With all processes stopped, copy the SQLite file for backup. While collecting, use SQLite's online backup API so committed WAL data is included.

The collector paces requests independently at each venue, respects Retry-After, retries transient HTTP failures and logs skipped markets or outages. Each fixture publishes a durable observation group as soon as its books have arrived. Independent quote checks are stored afterward. A group interrupted before publication stays outside replay until recovery assigns its release time. Discovery runs about every 30 seconds. Orders in two venues can change between requests. **--interval** adds a pause after a sweep and does not guarantee a fixed sampling frequency.

## Optional WebSocket recording

Both venues require authentication for their order-book channels. With authorized API credentials already available through your environment, install the optional dependencies in an isolated environment. Supply **POLYMARKET_KEY_ID**, **POLYMARKET_SECRET_KEY** (base64 Ed25519 seed), **KALSHI_KEY_ID**, and **KALSHI_KEY_PATH** (path to private RSA PEM) privately to the stream process. Keep the key file outside the checkout. The process subscribes exclusively to market data. The public workflow needs none of these.

~~~powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-stream.txt
.\.venv\Scripts\python nba.py --db nba.sqlite stream
~~~

Keep **collect** running in another window for fixture discovery and status updates. To follow and export the WebSocket tape, use **watch --transport stream** and **analyze --transport stream --grid --out stream-export**. Stop stream with Ctrl+C. The recorder reconnects with backoff and writes session boundaries. A Kalshi sequence discontinuity discards local depth and requests a new snapshot. Missing source timestamps and stale quotes are ineligible for simulation. Public REST provides the independently audited exchange tape. Unstamped Kalshi REST books fail the strict decision gate. Production socket handshakes and testing limitations are documented in [PHASE2.md](PHASE2.md).

After a simultaneous recording, run **py compare_feeds.py --db nba-live.sqlite --out exports/transport**. The CSV compares each public book to the same venue's fresh, uninterrupted stream depth known just before the request. A stale stream, an in-flight update or missing coverage gets its own reason. A REST-only recording correctly yields zero comparable observations.

## How an observation becomes a paper position

1. **Discover the fixture.** Polymarket US supplies league, full-game winner type, explicit long/short team sides and scheduled start. Kalshi supplies the KXNBAGAME binary markets and a related basketball milestone. Normalize NBA team abbreviations, compare both teams and require the exact same UTC tipoff. Two distinct team tickers can represent the same Kalshi game. Ambiguous fixture identities are rejected.
2. **Check settlement.** Read both contracts, including linked product terms. A matching score or title is insufficient. Independent fair-value powers can produce different cash payouts even if normal NBA results agree. The detector rejects that language. Other pairs require a unique time-valid review keyed to both markets and term hashes. No real pair is preapproved. See the review protocol in [RESEARCH.md](RESEARCH.md).
3. **Price both directions.** For example, a Polymarket US YES on Atlanta may hedge with a Kalshi YES on New York or NO on Atlanta. Walk the full displayed asks, include taker fees and compute normal and exceptional cash outcomes. Quantities are whole contracts at decision time with fractional displayed depth supported. Each venue must have enough simulated cash. A displayed price gap is recorded separately from an eligible quote.
4. **Simulate arrival.** Reserve cash on both venues. For each leg, use the first later book requested after the configured delay and received before the order's deadline. A stale or invalid first assessment fills zero for that leg. Walk to the original limit. Price changes, insufficient size or an outage can leave one side unfilled. A second opportunity in the same game cannot reuse displayed size. The simulator allows one attempt per venue-event pair per scenario.
5. **Account for outcomes.** Keep actual simulated acquisition cost locked until both final YES payouts have been independently verified and recorded. Report unhedged quantity immediately. Replay accounts for when the settlement information became available. Fees, time, depth and scenario assumptions stay inspectable. No money moves.

After a real resolution, a human can record official YES payouts for the exact two market IDs using **settle PM_SLUG KALSHI_TICKER PM_YES_PAYOUT KALSHI_YES_PAYOUT "official evidence for both exchanges"** after the global **--db** argument. Use cash amounts in [0,1]. Supply contemporaneous source references for each venue. The command checks fixture identity and scheduled start, timestamps entry and rejects duplicate records. It cannot authenticate an operator's sources. Unverified payouts remain open. A pending order on the final observation is right-censored and appears under **pending**.

## Research outputs and limits

Start with **matches.csv** to understand exclusions, **books.csv** and **depth.csv** to verify quotes, **signals.csv** to study gaps, and **executions.csv** to study fills. **metrics.csv** contains one base row or eight scenarios with **--grid**. It varies capital, latency and fees on the same recording. A zero realized result can coexist with an open position. The data dictionary covers units, formulas, joins and missing observations. [DATA.md](DATA.md)

Public snapshots can miss short opportunities. Displayed sizes can disappear before two orders arrive. Queue competition, matching-engine acknowledgements, account-specific adjustments, realized rebate credits and the identity of individual orders at a price level are unobserved. No paper fill establishes achievable production execution. Independent fair-price settlement currently prevents the sampled contracts from qualifying. Results and proposed empirical checks are in [RESEARCH.md](RESEARCH.md).

## Implementation and official references

| File | Responsibility |
| --- | --- |
| feeds.py | Venue-specific public discovery, timestamps, prices, complete returned depth and independent quote checks |
| streamfeed.py | Authenticated subscriptions, sequence validation, connection gaps and stream replay |
| paper.py | Rule review, depth walking, fees, cash reservations, simulated fills, valuation and settlement |
| nba.py | Windows CLI, SQLite persistence, bounded and continuous recording, chronological replay and CSV exports |
| run_research.py | Supervisor, bounded retry delay, exclusive session lock and rotating logs |
| study.py, bench.py and telemetry.py | Unique fixtures and gap runs, source-age and latency distributions, resource and risk measurements |
| test_nba.py, test_phase2.py and test_stream.py | Offline mathematical, ingestion, failure, replay and transport tests |

Polymarket US discovery and subscriptions follow the US documentation. [League events](https://docs.polymarket.us/api-reference/sports/get-events-by-league-slug) · [US markets WebSocket](https://docs.polymarket.us/api-reference/websocket/markets) · [US API fees](https://docs.polymarket.us/fees)

Kalshi offers a binary bid book and an authenticated incremental stream. [Order book](https://docs.kalshi.com/api-reference/market/get-market-orderbook) · [Stream](https://docs.kalshi.com/websockets/orderbook-updates) · [Sampled series terms](https://assets.kalshi.com/contract_terms/BASKETBALLGAMEWIN.pdf) · [Fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
