# BTC spot research | Weekly trend and reversal

## Research question

Can a small, unleveraged BTC/USD account earn more than both passive BTC and cash after fees and adverse execution? The trend rule attempts to ride slow shifts in demand. The reversal rule tests whether buying short-run weakness rewards a patient provider of risk capital. Long-only strategies remain exposed to BTC crashes while invested. Both can miss rapid rebounds while holding cash.

Liu and Tsyvinski reported historical time-series momentum and return predictability in crypto. Their predictors, dates, assets and execution assumptions differ from this study. A moving average is a preselected testable proxy. No previous paper establishes an actionable margin for this particular rule in late 2026. Network speed is unlikely to be the main advantage in a weekly strategy. Crowding, market regime, fees, dissemination delay and the location of the first post-decision price matter. [Risks and Returns of Cryptocurrency](https://doi.org/10.3386/w24877)

## Design and interpretation

Zaremba and coauthors found short-term cross-sectional reversal particularly among illiquid cryptocurrencies. The largest, most tradable assets in their sample displayed short-term momentum. That is a reason to challenge a reversal hypothesis on BTC specifically. The study examined daily cross-sectional rankings, so its estimates cannot be assigned to a weekly single-asset signal. [International Review of Financial Analysis, 2021](https://doi.org/10.1016/j.irfa.2021.101908)

The [protocol](HISTORY_PROTOCOL.md) fixes one 90-day trend signal and an opposing 7-day mean-reversion signal. Each Monday they may rebalance, using data only through the preceding Saturday. All models use the same calendar, gross asset, opening-price proxies, cash constraint, rounding and cost treatment. A buy-and-hold portfolio pays acquisition and terminal sale costs. A cash portfolio stays flat. The earliest evaluation begins in 2018, with one year of lookback history. Annual forward folds in 2022, 2023 and 2024 restart in cash; the primary untouched 2025–October 2026 holdout is continuous. The simulation does not select parameters using these results.

The public Bitstamp BTC/USD minute archive explicitly licenses combined data CC BY-SA 4.0. We preserve the input version and SHA-256 for each downloaded file and aggregate only traded minutes. The historical result would change with another exchange, missing records, blockchain or custody disruptions, or a different fill price. The archive fills inactive minutes with zero volume. Excluding these from opening/closing prices avoids using such rows as executable prints. A first nonzero minute can still contain only a tiny fill. USD cash earns zero, which can favor active rules relative to a yielding cash benchmark during long flat spells. Tax lots, funding transfers, custodial risk and actual fees specific to an account remain outside the simulation. A fixed fee over an entire decade represents the economics of trading today on historical prices; actual historical fee schedules varied. The Bitstamp official schedule and account-specific pricing require separate validation before operational use. [Exchange API](https://www.bitstamp.net/api/) · [Fee schedule](https://www.bitstamp.net/fee-schedule/) · [Source archive](https://github.com/ff137/bitstamp-btcusd-minute-data) · [Source data license](https://github.com/ff137/bitstamp-btcusd-minute-data/blob/main/DATA_LICENSE)

The confidence bands use paired daily log-return differences with 30-day circular blocks. The familywise 95% bands adjust for four comparisons. They depend on approximate stability of the return-generating process and the chosen block length. Calendar holdouts cannot isolate the effects of a single market regime or remove the hindsight implicit in studying a prominent asset that survived. Drawdowns measure declines between daily marks. Intraday losses could be larger. Fill probability, queue priority, top-of-book spread and impact at each timestamp cannot be identified from candles. The largest order fraction of its day's BTC volume is a scale diagnostic, and uses that completed day's data only after simulation. No account was opened and no order was sent.

## Reproduce on Windows

The seven-file [historical results archive](history-results.zip) includes the licensed input, its provenance, the full exports and DATA_LICENSE.md. Its SHA-256 is `8b6a6772dcf1be74bf75f8918b41eb918816c28ba96f44d4c89512afdaca448e`. Download the ZIP or use the copy already in the checkout. In PowerShell from the project root, extract to a new directory and replay the saved history offline:

~~~powershell
Get-FileHash .\history-results.zip -Algorithm SHA256
Expand-Archive -LiteralPath .\history-results.zip -DestinationPath .\exports\history-offline
py -3 -m unittest -v test_history_research
py -3 history_research.py analyze --out .\exports\history-offline
~~~

For a fresh independent download, supply the full revision from the saved provenance and a new directory. Temporary minute inputs are deleted after aggregation, and the final reduced dataset is retained. Each run checks the source revision, exact daily hash, complete minute calendar, valid price ranges and positive trades on each included day. Revisions made upstream after data collection cannot be inferred. Distribute adapted data with the credits and share-alike license in DATA_LICENSE.md inside the ZIP.

~~~powershell
$revision = (Get-Content .\exports\history-offline\provenance.json -Raw | ConvertFrom-Json).revision
py -3 history_research.py download --out exports/history-repeat --revision $revision
py -3 history_research.py analyze --out exports/history-repeat
~~~

You can package an extracted evidence directory with `py -3 history_research.py pack --out .\exports\history-offline --archive .\exports\history-copy.zip`. Packing the original seven files, before regenerating any of them, produces the exact release hash. Different platforms can round the final digit of floating-point statistics differently. The package command refuses to overwrite an existing archive.

## Export definitions

| File | Definition |
|---|---|
| btc_usd_daily.csv.gz | UTC day, first traded minute open, maximum high, minimum low and last traded minute close (USD per BTC); sum of traded BTC volumes, Unix seconds for the first and last traded minute opening, and positive-volume minute count. |
| provenance.json | Source Git revision, input URLs, byte counts and SHA-256 hashes, acquisition time, daily date coverage and SHA-256 of the plain UTF-8 daily CSV. |
| backtest_summary.csv | Each row identifies fold, dates, 1-sided expense assumptions in bps, initial capital and rule. Terminal wealth and P&L are estimated liquidation USD. Net return, annualized compounded growth and annualized return volatility are fractions. Sharpe divides annualized daily arithmetic return by annualized volatility at zero risk-free rate. Drawdown is peak-to-trough fractional loss. Mean fraction invested averages post-trade daily BTC weight. Holding duration in days averages completed positions. Turnover divides total one-way traded USD by starting USD, and daily volume fraction is the largest simulated order BTC divided by its entire day's traded BTC. Unsold BTC is valued at zero on final liquidation when below minimum size. The continuous-size delta compares the complete ledger with an independent multiplicative simulator without satoshi rounding. |
| holdout_intervals.csv | Model minus comparator mean log return per year, marginal 95% and simultaneous familywise bounds, day count, block size and bootstrap repetitions. These are differences of log returns, not annual compound return percentages. |
| holdout_equity.csv | Opening-time mark in USD for the $1,000 baseline holdout. The first row is starting cash and the terminal row includes forced sale fees. |
| holdout_trades.csv | Simulated historical fill date, side, quantity in BTC, observed open proxy, assumed adverse execution price, gross execution notional, modeled fee in USD and order BTC as a fraction of day volume. No private or live orders. |

## Observed findings

**Both active rules failed the preregistered promotion criteria.** The 3,592-day BTC/USD dataset spans January 1, 2017 through November 1, 2026. The 300 independently reset model/fold/cost/capital simulations reuse that one history. The final holdout comprised 669 open-to-open daily intervals. Active models were backtested only; live paper fills and real-money P&L are unmeasured.

| Starting with $1,000 in holdout | Baseline net P&L | Total return | Max daily drawdown | Annualized Sharpe | Time invested | Buys + sells | Gross modeled fees | Average holding days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Trend, 90 days | −$145.54 | −14.55% | 33.54% | −0.25 | 44.84% | 14 | $81.35 | 42.86 |
| Reversal, 7 days | −$460.82 | −46.08% | 61.05% | −0.86 | 52.17% | 50 | $207.78 | 13.96 |
| Buy-and-hold BTC | −$182.10 | −18.21% | 53.08% | −0.04 | 100.00% | 2 | $10.90 | 669.00 |
| Cash | $0.00 | 0.00% | 0.00% | Undefined | 0.00% | 0 | $0.00 | — |

| BTC rule | 2018–2021 development | 2022 forward | 2023 forward | 2024 forward | Final favorable costs | Final adverse costs |
|---|---:|---:|---:|---:|---:|---:|
| Trend | +343.89% | −43.56% | +16.58% | +52.18% | −11.51% | −23.07% |
| Reversal | −54.68% | −57.04% | +42.16% | +30.75% | −38.90% | −62.94% |
| Passive | +228.44% | −64.74% | +152.09% | +117.83% | −17.80% | −19.43% |

The trend model's development success did not persist. It lost less than passive in 2022 but also lost cash. Passive captured far more of the 2023 and 2024 advances. Neither active rule beat both benchmarks in a single forward fold. Trend again lost less than passive on the final holdout and reduced drawdown at the cost of spending approximately 55% of days in cash. The reversal model lost more than passive and had a deeper drawdown, with roughly 2.6 times the trend model's fees. All three BTC-holding portfolios suffered losses even under favorable modeled costs.

| Hypothetical starting USD | Trend net USD | Reversal net USD | Passive BTC net USD |
|---:|---:|---:|---:|
| $100 | −$14.55 | −$46.08 | −$18.21 |
| $500 | −$72.77 | −$230.41 | −$91.05 |
| $1,000 | −$145.54 | −$460.82 | −$182.10 |
| $5,000 | −$727.72 | −$2,304.11 | −$910.50 |
| $10,000 | −$1,455.44 | −$4,608.23 | −$1,820.99 |

These amounts scale nearly linearly because the simulated accounts could buy fractional BTC and face the same bps costs, with no credited volume benefits. Historical tape depth at larger sizes is unknown. Across all scenarios, the largest order equalled 0.1272% of its day's traded BTC, which supplies no guarantee about orders available at midnight.

| Annualized mean excess log-return in log percentage points | Estimate | Marginal 95% block interval | Simultaneous 95% interval |
|---|---:|---:|---:|
| Trend vs cash | −8.59 | [−37.63, +20.83] | [−46.38, +27.25] |
| Trend vs passive BTC | +2.39 | [−43.98, +54.94] | [−55.05, +72.28] |
| Reversal vs cash | −33.72 | [−84.42, +15.58] | [−101.38, +28.33] |
| Reversal vs passive BTC | −22.75 | [−57.67, +11.96] | [−67.57, +17.90] |

The primary holdout spans only about 22 nonoverlapping 30-day blocks. The uncertainty includes economically meaningful gains and losses. The positive trend estimate against passive does not establish a reliable edge. All four familywise lower bounds are negative, and both adverse-cost holdout results are negative. Stop development of these two fixed BTC spot strategies pending new, independent evidence.

**Reconciliation.** The two pinned source files supplied 5,172,480 calendar minutes in the analysis date range, of which 5,021,555 had positive BTC volume. All first prints on baseline holdout trading dates occurred in the opening UTC minute. The latest first positive-volume minute on any day of the broader archive started 45 minutes into the day. Data validation discarded no whole day. All 300 cash ledgers reconcile. A second implementation using multiplicative returns and continuously divisible BTC differed from the satoshi-rounded final balances by at most $0.000504. Six automated tests passed on Windows, including independent passive round-trip arithmetic, Sunday/Monday look-ahead mutations and missing-minute failure. Published CSVs regenerate using the saved input with no network access. [Original capture and Linux analysis](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46327277170) · [Exact source revision](https://github.com/ff137/bitstamp-btcusd-minute-data/tree/e6e7ddb17b09985a85e2d6570cecc6c89efd7c88)
