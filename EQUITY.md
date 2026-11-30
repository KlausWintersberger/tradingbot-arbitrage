# US equity timing and relative-value research

**Decision. Reject active US equity timing for further development.** The later historical sample retained some drawdown protection but gave up more return than the frozen criteria permitted. An independently implemented decimal cash ledger verified every terminal wealth calculation across two periods, three strategies and three transaction-cost assumptions.

### What the test measured

| Portfolio and period | Net annualized return | Annual volatility | Sharpe | Worst month-end drawdown | Time in equities |
|---|---:|---:|---:|---:|---:|
| Trend, 2000–2014 | 7.57% | 10.57% | 0.57 | −17.67% | 70.56% |
| Passive equities, 2000–2014 | 4.68% | 15.73% | 0.25 | −50.33% | 100% |
| Trend, held-out 2015–2025 | 9.08% | 13.79% | 0.56 | −20.22% | 80.30% |
| Passive equities, held-out 2015–2025 | 13.27% | 15.54% | 0.76 | −24.86% | 100% |
| Bills, held-out 2015–2025 | 1.80% | 0.56% | — | −0.14% | 0% |

The held-out timing portfolio grew to 2.601 times starting wealth. Passive equities grew to 3.938 times and bills to 1.217 times. Annualized growth of timing wealth relative to passive wealth was **−3.70%**, with a paired 95% block-bootstrap interval of **−7.13% to −0.47%**. Even with zero switching friction the annual relative result was −3.65%. Under 25 bp per switch it fell to −3.91%. These descriptive intervals reflect this particular eleven-year sample. The initial 15-year development interval for the same base statistic spanned −3.80% to +10.42%. Neither test estimates the probability of future profitability.

Trend beat passive in 2022 (−13.56% versus −19.94%), lagged in five years and matched passive in five. It earned 7.23% during 2023 as stocks recovered 26.65%. The holdout contained 14 transition charges including opening and terminal liquidation. Lower trading costs alone cannot recover the opportunity cost of missed equity exposure. The bill-only Sharpe is omitted above because the metric subtracts the same gross bill series from its after-expense proxy, leaving a largely deterministic expense difference.

| Initial balance | Trend ending dollars | Passive equity ending dollars | Bills ending dollars | Timing minus passive |
|---:|---:|---:|---:|---:|
| $100 | $260.10 | $393.82 | $121.75 | −$133.73 |
| $500 | $1,300.48 | $1,969.12 | $608.73 | −$668.64 |
| $1,000 | $2,600.97 | $3,938.24 | $1,217.45 | −$1,337.27 |
| $5,000 | $13,004.85 | $19,691.21 | $6,087.25 | −$6,686.36 |
| $10,000 | $26,009.70 | $39,382.41 | $12,174.50 | −$13,372.71 |

All dollar values use the full eleven-year holdout. Each benchmark uses identical initial capital and its own modeled costs. The [aggregate results archive](equity-results.zip) includes the unrounded tables, every disjoint calendar-year result and both provenance hashes. The input comprises 336 monthly observations from January 1998 through December 2025, from the September 2026 CRSP vintage. The earlier two years supply warm-up history. Five software tests and source-to-export checks verified the independent ledger, date boundary, information lag, fee timing, bootstrap and drawdown arithmetic.

## Question and design

Can a long-only US equity portfolio improve on passive investment by moving to Treasury bills after a year of weak performance? A directional strategy has market risk even when it has positive expected return. Comparing its ending dollars against a passive position isolates the first practical question for someone building an active system.

The [frozen experiment](EQUITY_PROTOCOL.md) prescribes a single rule using public observations from the Kenneth French Data Library. The US market return is the published value-weighted market excess return plus the one-month Treasury bill return. The series incorporates the changing historical universe of qualifying US stocks, which avoids constructing a backtest from today's surviving index members. It still contains revisions, and the data producer changed CRSP processing and the bill-rate source. The 2015–2025 holdout is a chronologically separated historical test from one data vintage. The exact sequence of vintages available in each month was unavailable. [French factor construction](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/f-f_factors.html) · [Data Library methodology and changes](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/data_library.html)

Each portfolio allocates fully to US equities or bills, with no borrowing. At the start of January, for instance, timing uses information only through November. It compares compound stock and bill growth over the prior twelve signal months, then holds a single position for January. Annual 3 bp equity and 10 bp bill expenses are modeled prorata. The base case charges 5 bp of account equity per change of allocation including opening and liquidating. The 0 and 25 bp sensitivities change this assumed combined spread, slippage and brokerage cost. All scenarios use dividend and interest reinvestment. Tax, ETF tracking difference, withdrawal costs and investor-specific execution are unknown. Broker-neutral examples of approximate modern funds include VTI, which was launched in 2001, and SGOV, launched in 2020. Their published expenses and mandates inform the assumptions. The return series is a research index and bill proxy throughout, including dates before these ETFs existed. [Vanguard total stock market ETF](https://investor.vanguard.com/investment-products/etfs/profile/vti) · [iShares 0–3 month Treasury ETF](https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf)

## Alternative mechanisms and evidence

| Research candidate | Economic rationale and historical evidence | Implementability and failure mode |
|---|---|---|
| Monthly absolute trend in US stocks | Gradual adaptation to news can produce persistence. Moskowitz, Ooi and Pedersen found time-series momentum in a diversified liquid-futures sample. Huang et al. found much weaker evidence for predictability asset by asset. The experiment here confines itself to one unleveraged US market with a one-month information lag. | An investor with fractional ETF access could approximate either leg with little capital. A monthly decision avoids speed competition. Sideways markets induce switching losses. Fast reversals leave the system in bills while stocks recover. A persistent bull market rewards the additional average equity exposure of a passive investor. |
| Equity pairs and short-horizon reversal | Historically, spreads between similar companies sometimes converged. Gatev, Goetzmann and Rouwenhorst reported positive results over 1962–2002. Do and Faff found pair and industry reversal results largely dissipated after 2002 in their sample. | A contemporary test needs a point-in-time universe, split/dividend/delisting adjustments, locate availability, stock-loan fees, and executable quotes on both legs. Small short/long positions can be hard to divide across many independent pairs. An acquisition or permanent business change can keep a spread open. No new pair return is estimated. |
| Passive equity liquidity provision | Limit-order dealers may earn a spread for providing immediacy. Avellaneda and Stoikov model inventory exposure and asymmetric information. Cont, Kukanov and Stoikov found short-term price changes associated with order flow imbalance across 50 NYSE stocks. | The visible bid and ask provide no proof of queue priority or of both fills. A one-sided fill followed by unfavorable news can exceed many earned spreads. No independent order-level queue, fill, cancellation-latency or rebate evidence exists for this project. Defer a maker simulator based solely on periodic top-of-book snapshots. |
| Passive broad equity exposure or bills | Provides an investable risk benchmark. Equity returns compensate exposure to market declines and bills can earn short rates during time out of equities. | Requires very little strategy computation. Funds may trade above or below net asset value and execute at a spread. An observed passive gain alone cannot validate the algorithm. |

[Moskowitz, Ooi and Pedersen, 2012](https://doi.org/10.1016/j.jfineco.2011.11.003) · [Huang, Li, Wang and Zhou, 2020](https://doi.org/10.1016/j.jfineco.2019.08.004) · [Gatev, Goetzmann and Rouwenhorst, 2006](https://doi.org/10.1093/rfs/hhj020) · [Do and Faff, 2012](https://doi.org/10.1111/j.1475-6803.2012.01317.x) · [Avellaneda and Stoikov, 2008](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf) · [Cont, Kukanov and Stoikov](https://arxiv.org/abs/1011.6402).

The five capital scenarios use the same percentage returns because the model permits fractional positions with proportional costs. Broker-specific whole-share limits, order aggregation or fixed fees can change that conclusion. A hypothetical $1 per switch would consume 1.00%, 0.20%, 0.10%, 0.02% and 0.01% at the initial $100, $500, $1,000, $5,000 and $10,000 balances, respectively. This is a sensitivity illustration. Monthly indexes contain neither realized spreads nor brokerage fills. Short sales additionally require borrowing and may incur margin charges. [SEC bulletin on fractional investing](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/fractional-share-investing-buying-slice-instead-whole-share) · [SEC ETF bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-24) · [SEC short-sale bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-51)

## Reproduction and variables

Download the author's small [official US research factors ZIP](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip). Keep a copy of that version. Later monthly updates can change its checksum or historical values. From PowerShell in the repository run the following commands. The script has no external Python dependencies and never accesses a brokerage.

~~~powershell
py -3 equity_research.py "$env:USERPROFILE\Downloads\F-F_Research_Data_Factors_CSV.zip" --out exports\equity
py -3 -m unittest -v test_equity_research
~~~

All output return and risk fields use decimal fractions. Multiply by 100 for percentages. All dates are YYYYMM. US dollar figures are hypothetical.

| Output | Meaning |
|---|---|
| equity_inputs.csv and equity_source.json | Equity total return and bill return by month, source URL and SHA-256 fingerprints of the downloaded archive and input CSV. Use the input CSV in place of the downloaded ZIP for offline replay. |
| equity_metrics.csv | Period, switching cost and strategy; months, gross growth of wealth after modeled costs (ending/starting), geometric annual net return, annualized monthly sample volatility, annualized Sharpe on net returns above the published bill rate, worst month-end peak-to-trough loss, fraction of months in equities, count of transitions including opening and closing. Intra-month drawdowns can be larger. |
| equity_capital.csv | Starting and ending dollars, net dollar change and ending dollar advantage over the equally costed passive benchmark for each starting balance. No account or orders were used. |
| equity_monthly.csv and equity_years.csv | Base-case monthly fully invested equity fraction (0 or 1), transition count, portfolio net return, gross bill return, and calendar-year compounded portfolio return with positions carried across year boundaries. |
| equity_intervals.csv | Annualized geometric relative return to passive holdings and paired 95% circular moving-block bootstrap endpoints, using 12-month blocks. The independent horizons are economic regimes, and eleven held-out calendar years provide limited precision. |
