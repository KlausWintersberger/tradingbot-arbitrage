# Trading strategy research

**No active strategy has earned an allocation. Real capital at risk is $0.** The [Phase 5 report](PHASE5.md) tests whether the Phase 4 academic industry result carried over to funds a small account could actually buy. Sector rotation failed its eleven-year validation against SPY. [Fund performance and dollar results](ISSUER_NAV.md) · [Broker and whole-share assumptions](FRACTIONAL.md) · [Investable quality follow-up](QUAL.md) · [Earlier Phase 4 comparison](PHASE4.md)

## Try it on Windows

Open PowerShell in the Git checkout. From a new computer, use `git clone https://github.com/KlausWintersberger/tradingbot-arbitrage.git` and `cd tradingbot-arbitrage` first. For an existing clean checkout, use `git pull --ff-only`. The research uses Python 3.13 and the standard library. The optional dependency supports the original WebSocket tests.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-stream.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe verify_phase4.py
.\.venv\Scripts\python.exe verify_phase5.py
~~~

The verifiers check the saved research offline. For Phase 5, the [SEC fund data](etf-source.zip), [Q3 supplement](etf_filings_2026q3.csv), [SEC replay](etf-results.zip), [issuer-NAV portfolio summaries](issuer-nav-results.zip), [quality portfolios](quality-results.zip), [investable quality results](qual-results.zip) and [BTC rebalancing results](rebalance-results.zip) include spreadsheet-readable data. The dated methods, original source links and additional reproduction commands are in the [Phase 5 report](PHASE5.md). To inspect the licensed historical BTC data, extract `history-results.zip` into a new folder.

| Research question | Report | Downloadable results |
|---|---|---|
| Does a weekly BTC trend or reversal rule beat cash and passive BTC? | [Spot backtest](HISTORY.md) | [Daily data and 300 scenarios](history-results.zip) |
| Does market timing beat diversified US equities? | [Equity timing](EQUITY.md) | [Aggregate CSVs](equity-results.zip) |
| Does rotating among three US industries add value after turnover? | [Industry momentum](SECTOR.md) | [Aggregate CSVs](sector-results.zip) |
| What did fully funded four-week bill auctions earn across small balances? | [Treasury benchmark](TREASURY.md) | [Original source snapshots and CSVs](treasury-results.zip) |
| Could a Bitcoin event hedge survive uncertain fills? | [Replay](BTC_REPLAY.md) and [passive-order study](MAKER.md) | [Offline fixture and regression tests](test_btc_campaign.py) |

## Test the paper simulator

These commands create an artificial order book and exercise the same replay used for real observations. Choose a fresh fixture name when repeating them. The synthetic outputs are for checking software behavior.

~~~powershell
New-Item -ItemType Directory -Force exports | Out-Null
.\.venv\Scripts\python.exe test_btc_campaign.py --fixture exports\demo.sqlite
.\.venv\Scripts\python.exe btc_replay.py --db exports\demo.sqlite --fixture --out exports\demo-replay
Get-ChildItem exports\demo-replay
~~~

## Monitor the forward campaign

The public jobs use standard GitHub-hosted runners and work while this PC is off. Check the run status and the dated artifact on each workflow page. The first public snapshots recorded no observations inside the newly opened study window. Arising gaps, revisions and delayed publication are part of the research.

- [Treasury observations](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/workflows/treasury-control.yml) check official auction publications. [Start, stop, deduplicate and reproduce](OPS.md).
- [Bitstamp spot reference](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/workflows/spot-forward.yml) checks published minute candles for the underlying. [Calendar, freshness and status definitions](SPOT_FORWARD.md).
- The private Kalshi recorder is inactive. Check local status with `.\btc_private.ps1 Status`. An eligible member can use the [private Windows instructions](OPS.md) within the [fixed protocol](CAMPAIGN_PROTOCOL.md). New private exchange data and credentials stay outside version control. Missing order books cannot be filled in from the spot reference.

## Earlier phases

The [Phase 3 report](PHASE3.md) screened event markets by settlement compatibility and executable cost. The [Phase 2 report](PHASE2.md) explains the exceptional outcomes that disqualified standard NBA cross-platform game-winner pairs. The [archived NBA engineering guide](NBA.md) and [data dictionary](DATA.md) preserve instructions for existing research. Execution development on NBA remains paused.
