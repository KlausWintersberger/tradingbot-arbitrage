# BTC and cash | Did volatility pay for rebalancing?

**Decision: reject the fixed 45–55% band for active strategy development.** A $1,000 portfolio lost $65.47 in the final 669-day retrospective simulation. An identically initialized portfolio left to drift lost $91.37, while a simple monthly reset lost $62.40. The band beat drift in this period, but the improvement was statistically uncertain and monthly rebalancing did better. All three portfolios lost money even with zero trading costs. [Frozen protocol](REBALANCE_PROTOCOL.md) · [Research exports](rebalance-results.zip)

## What the experiment tests

A 50/50 portfolio sells some BTC after a sufficiently large increase in its portfolio weight and buys some after a decline. Repeated oscillations can make earlier sales and later repurchases favorable. A persistent upward trend instead rewards a drifting portfolio that lets its BTC weight grow. A persistent decline can make each repurchase costly. BTC volatility alone determines neither the sequence of prices nor a positive absolute or relative return.

The primary rule resets toward 50% BTC when its weight at a daily close falls outside 45–55%. We fixed a second 25–75% band as a sensitivity before computing these rule returns. Monthly rebalancing separates an advantage from maintaining roughly constant exposure from a special advantage of the band. The passive drifting portfolio uses the same initial 50/50 allocation, carrying precisely the same acquisition costs. Fully invested BTC and cash are additional controls. Earlier crypto experiments had already exposed the research team to this price history. The evaluation is retrospective and overlaps other project tests. [Prior BTC experiment and data rights](HISTORY.md)

Each daily decision fixes the signed BTC quantity at the close and executes at the opening print two days later, leaving one entire day in between. Opening and closing allocations occur at predefined fold boundaries. Positive-quantity buys fit within cash after fees, and sales are capped at the BTC balance. Quantities round down to a satoshi. Notional below $1 is skipped. Each fold begins with independent cash, includes acquisition and liquidation costs, uses zero cash interest, and follows buy and sell prices displaced adversely from the observed opening print. This represents a historical fill proxy. The available trade candles omit executable depth and queue, and give no guarantee that each price was available for the intended size.

## Results

| $1,000 baseline, Jan. 1, 2025 to Nov. 1, 2026 | Net USD | Return | Max daily drawdown | Annual volatility | Mean BTC weight | Rule-driven resets |
|---|---:|---:|---:|---:|---:|---:|
| 5-point band | −$65.47 | −6.55% | 30.53% | 21.29% | 49.98% | 7 |
| 25-point band | −$91.37 | −9.14% | 30.36% | 20.48% | 48.37% | 0 |
| Monthly 50/50 | −$62.40 | −6.24% | 30.18% | 21.35% | 50.09% | 21 |
| Initial 50/50 held | −$91.37 | −9.14% | 30.36% | 20.48% | 48.37% | 0 |
| All BTC held | −$182.10 | −18.21% | 53.08% | 43.17% | 100% | 0 |
| Cash | $0.00 | 0% | 0% | 0% | 0% | 0 |

The primary band paid $8.01 in modeled fees plus $1.33 adverse pricing, including initial purchase and terminal liquidation. Monthly resets paid $8.71 and $1.45 respectively. The primary band used seven resets and kept BTC exposure similar to the monthly portfolio. Over this sample, cutting the number of resets saved less than the difference in timing performance. The wide band never triggered and exactly tracked the drift portfolio. The Sharpe ratios above zero-yield cash were −0.067 (primary), −0.058 (monthly), and −0.153 (drift). Daily close-to-open shifts or intraday drawdowns can be larger than these daily portfolio marks show.

| Regime, total base-cost return at $1,000 | 5-point band | Monthly 50/50 | Initial 50/50 held |
|---|---:|---:|---:|
| 2018–2021 | +135.23% | +142.61% | +114.62% |
| 2022 | −38.13% | −37.42% | −32.48% |
| 2023 | +63.27% | +63.70% | +76.31% |
| 2024 | +52.63% | +52.41% | +59.12% |
| 2025–Oct. 2026 | −6.55% | −6.24% | −9.14% |

The band failed to beat both matched portfolios in any of the three individually restarted annual folds. Under zero friction the band lost $56.41 in the final period, versus $52.50 lost by the monthly reset. At favorable, baseline and adverse costs the primary lost $62.24, $65.47 and $75.09. Adverse fees and execution assumptions also left the monthly comparison ahead at −$72.91. The low-cost counterfactual shows that engineering a faster or cheaper order entry alone would not make this instance competitive.

| Initial USD | 5-point band P&L | Monthly 50/50 P&L | Static 50/50 P&L |
|---:|---:|---:|---:|
| $100 | −$6.55 | −$6.06 | −$9.14 |
| $500 | −$32.74 | −$31.20 | −$45.68 |
| $1,000 | −$65.47 | −$62.40 | −$91.37 |
| $5,000 | −$327.36 | −$312.02 | −$456.84 |
| $10,000 | −$654.72 | −$624.05 | −$913.68 |

Most of the capital sensitivity is proportional because fractional BTC is available in the model. The $1 minimum trade affects more small monthly adjustments in the $100 portfolio. All accounts are fully funded. Gains on this mix can arise from directional BTC exposure, with losses occurring on any substantial decline. A yield on accessible cash would affect comparator results and depends on the holding arrangements. Taxes on realized gains, fees specific to an account, operational downtime and partial fills could alter the outcome.

### Statistical uncertainty

The primary band's annualized mean daily log-return advantage over drift was **+1.53 percentage points**, with simultaneous 95% interval **−1.78 to +5.38**. Against monthly 50/50 it was **−0.18 points**, interval **−1.55 to +1.12**. The second band has identically zero differences from drift on every observed day. Its zero-width resampling interval only describes the path on which no trade occurred. The four intervals use 2,000 paired 30-day circular block samples and a Bonferroni simultaneous adjustment. That accounts for the two preselected bands and two comparators in this experiment. It cannot remove selection across the whole project or the known BTC price path. With roughly 22 nonoverlapping 30-day blocks, important regime uncertainty remains.

## Reproduction and export definitions

The release contains 600 cash-ledger scenarios, four confidence comparisons, baseline final-period daily equity marks and all actual simulated transactions for the $1,000 case. A second run reproduced the entire ZIP byte for byte. Every ledger independently reconciles starting cash plus sales minus purchases and fees, and the purchase/sale quantities to ending BTC. Seven unit tests cover the exact target-weight calculation, no-cost matched holdings, one-full-day decision lag on moving prices, minimum-size skips, fee arithmetic and cash limits, exact band boundaries and calendar dates, plus independent marking on oscillating and trending paths.

From PowerShell in the repository run:

~~~powershell
py -3 -m unittest -v test_rebalance
py -3 rebalance.py --source history-results.zip --out exports\rebalance-rerun.zip
Get-FileHash .\exports\rebalance-rerun.zip -Algorithm SHA256
~~~

The script uses the existing licensed archive locally and refuses to overwrite an output archive. Expected result SHA-256 is `d99134ce6300e5b0048f5a3b86a4f9759c55a9e424429ddc5001611433387eac`. The input's license, authors and original sources are recorded in the result ZIP. This study is an adaptation of the licensed historical daily series. [Source archive](history-results.zip) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

| File | Variables and units |
|---|---|
| metrics.csv | Fold boundaries (start inclusive, end is terminal opening), cost case, fee and adverse price assumptions in bps per side, starting USD, model, net and terminal USD, total and annualized return fractions, annualized daily volatility, Sharpe over zero cash, max daily drawdown fraction, mean BTC account weight, fills and rebalance count, buy/sell notional divided by starting USD, largest trade as a fraction of entire day volume, aggregate fee/slippage USD, orders clipped for available cash/BTC, skipped minimum-size orders and unliquidated BTC. |
| paired_intervals.csv | Model and comparator, annualized mean log-return difference, marginal and simultaneous bounds as fractions, daily sample size, block size and bootstrap draws. |
| baseline_holdout_trades.csv | Model, initial/rebalance/terminal event, decision and fill dates, side, BTC quantity, execution and reference opening USD per BTC, gross notional, fee and adverse cost in dollars, size-clipping flag, fraction of that day's volume. Volume is an after-the-fact diagnostic and never selects trades. |
| baseline_holdout_curves.csv | Model, UTC date, net liquidation cash on the terminal date or portfolio mark at the opening traded-price proxy in USD on intervening dates. The initial row is pre-acquisition cash. |
| input.json and DATA_LICENSE.md | Daily data and frozen-protocol SHA-256 hashes, upstream Git version, original attribution and permitted reuse conditions. |
