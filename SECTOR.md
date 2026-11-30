# US industry rotation

Can an investor improve on owning a diversified US stock portfolio by holding only the three industries with the strongest recent performance? The [fixed protocol](SECTOR_PROTOCOL.md) specifies the historical comparison. The strategy takes US equity risk every month and concentrates approximately one third in each of three industries at each rebalance.

## Method and economic rationale

French's value-weighted industries assign US stocks to twelve portfolios using industry codes available at each June reconstitution, then compute the next July–June returns. This avoids retrospectively selecting today's surviving companies. Actual historical vintages could differ from revised inputs. The passive market comparator uses the US research factor market excess return plus the one-month bill return. The data include distributions. [Industry portfolio construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_12_ind_port.html) · [Market and bill construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html)

Industry returns have historically persisted over intermediate horizons. One economic possibility is gradual adjustment to industry-wide news. Moskowitz and Grinblatt's 1999 study provides a reason to test industry relative strength, although its markets, portfolio construction and long-short implementation differ from the long-only, concentrated rule here. Momentum strategies can experience abrupt reversals; a month-end series cannot measure intramonth losses or liquidity at a turning point. [Original industry momentum research](https://www.aqr.com/insights/research/journal-article/do-industries-explain-momentum)

The rotation holds three industry portfolios and rebalances monthly. The fixed 1/12 benchmark also rebalances monthly. The static benchmark starts equally allocated to twelve industries and then lets them drift. For a starting portfolio normalized to one dollar with old weights h and new target w, solve v + c × Σ|v × wᵢ − hᵢ| = 1. The remaining invested wealth is v and the one-way commission, spread and slippage allowance is c per dollar traded. This charges both sides of a substitution. All portfolios pay for initial entry and final liquidation, with modeled ongoing annual expenses of 0.10% for industries/bills and 0.03% for the broad-market proxy. No taxes are modeled. Exposure is fully funded with fractional allocations. Bid/ask data, individual stock reconstitution costs, tax lots, market impact and queue positions were unavailable.

## Results

**The strategy failed its preregistered gate.** The retrospective 2015–2025 segment had 132 monthly observations. At the primary cost of 5 basis points per buy or sell dollar, rotating through the three leading industries grew a hypothetical $100 into **$471.69** over eleven years. Broad equity grew to **$393.82**. The rotation beat broad equity in only five of eleven calendar years. At higher costs the comparison reversed. [Download the aggregate results](sector-results.zip)

| 2015–2025 portfolio, 5 bps | Net CAGR | Annual volatility | Sharpe over bills | Worst month-end drawdown |
|---|---:|---:|---:|---:|
| Three leading industries | 15.14% | 18.56% | 0.750 | −22.32% |
| Monthly equal-weight 12 industries | 11.24% | 15.46% | 0.646 | −23.24% |
| Initial equal weight, buy and hold | 11.44% | 15.74% | 0.648 | −22.05% |
| Broad US equity | 13.27% | 15.54% | 0.762 | −24.86% |
| Bills after assumed expenses and entry/exit | 1.80% | 0.56% | — | −0.14% |

At 5 basis points the rotation's annualized relative return to the broad benchmark was **+1.65%**, with a paired 95% block interval from **−3.93% to +8.23%**. Against the rebalanced equal-industry benchmark it was **+3.51%**, interval **−1.07% to +8.72%**. Relative return here is the annualized ratio of ending wealth, accounting for the different denominators. Both intervals include losses relative to the comparator. Eleven years give roughly eleven yearly blocks. Bootstrap draws reuse the same economic history, and testing multiple strategies further limits confidence. The bill portfolio's Sharpe over gross bills is especially sensitive to small fees and near-zero excess volatility.

| One-way cost | Top-three holdout CAGR | Equal industry CAGR | Broad equity CAGR | Top-three annual relative to broad |
|---:|---:|---:|---:|---:|
| 5 bps | 15.14% | 11.24% | 13.27% | +1.65% |
| 25 bps | 13.84% | 11.13% | 13.23% | +0.54% |
| 50 bps | 12.23% | 11.00% | 13.18% | −0.84% |

The rotation bought and sold a combined **$5.69 per $1 of assets per year** in the holdout, including the entry and terminal exit. The equal-weight benchmark traded about $0.50 on that basis. Each pick carried a one-third target weight. Business equipment was selected in 81 of 132 months, so the portfolio had substantial repeated exposure to one historical segment. At the primary cost in the earlier 2000–2014 period, rotation returned 8.19% annualized, equal industries 7.00%, and broad equity 4.68%. At 25 and 50 bps in that earlier period the fixed equal-industry mix beat the rotation.

| Hypothetical initial cash | Top-three final wealth, 5 bps | Excess ending dollars over broad equity |
|---:|---:|---:|
| $100 | $471.69 | $77.86 |
| $500 | $2,358.43 | $389.31 |
| $1,000 | $4,716.86 | $778.62 |
| $5,000 | $23,584.29 | $3,893.08 |
| $10,000 | $47,168.57 | $7,786.15 |

These dollar outcomes assume uninterrupted exposure for eleven years and friction proportional to dollars. The market premium contributes to absolute profits. A retail investor's sector classification, implementation costs and after-tax result could differ substantially. An independent decimal ledger recalculated the rankings from calendar keys and solved for dollar stakes and fees by bisection. It verified all six active ending values across both periods and three costs within 1e−9 per initial dollar. Six synthetic tests cover lagging, tie handling, missing values, drift, two-sided turnover, terminal liquidation and risk statistics.

## Access and reproduction

French's historical SIC groups differ from commercial sector ETF methodologies, constituents, reclassification dates and expenses. A retail sector ETF could deliver materially different returns. Narrow indexes, brokerage fractional execution policies, fractional order aggregation and taxes further limit investability. Replicating the underlying value-weighted individual stocks would itself require many trades and may be infeasible at these balances. An industry index has no purchasable share price in this study. Under a whole-share implementation, each selected ETF must cost no more than about one third of starting cash to buy a single share without exceeding its target. The pre-fee limits are $33.33, $166.67, $333.33, $1,666.67 and $3,333.33 at the five balances. Rounding still leaves idle cash; exact ETF positions, obtainable prices and tracking error were not measured. [SEC on fractional-share availability](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/fractional-share-investing-buying-slice-instead-whole-share)

Download the [US value-weighted industries](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/12_Industry_Portfolios_CSV.zip) and [US research factors](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip). The results ZIP contains only aggregate performance, annual portfolio returns, concentration and input hashes. The reproduction script depends only on the Python standard library and equity_research.py.

~~~powershell
py -3 sector_research.py "$env:USERPROFILE\Downloads\12_Industry_Portfolios_CSV.zip" "$env:USERPROFILE\Downloads\F-F_Research_Data_Factors_CSV.zip" --out exports\sector-results.zip
py -3 -m unittest -v test_sector_research
~~~

| Export | Fields and interpretation |
|---|---|
| metrics.csv | Period, one-way cost in basis points (bps), portfolio, number of months, ending/starting wealth, annual geometric net return, annualized standard deviation, annualized Sharpe over published bills, worst month-end peak-to-trough loss, gross dollars traded per dollar per year including terminal liquidation, and maximum beginning target weight in any industry or benchmark asset. |
| capital.csv | Simulated initial and ending USD, dollar change, and ending-wealth differences from broad equity and rebalanced equal industry weight at matching costs. Fractional percentage returns scale linearly with starting cash. |
| calendar.csv | Calendar-year net returns with positions carried across years within each evaluation at 5 bps. |
| intervals.csv | Ratio-based annual geometric advantage versus the named comparator, with 2.5/97.5-percentile endpoints from 5,000 paired, 12-month circular block resamples. |
| concentration.csv | Number of evaluation months each industry was in the top three, by period. |
| sources.json | SHA-256 fingerprints of the two exact downloaded ZIP files and official URLs. Later data revisions can change historical answers. |
