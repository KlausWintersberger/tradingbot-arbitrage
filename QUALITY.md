# US operating profitability portfolios

**Decision. The high-profitability portfolio delivered better historical returns than the market, but missed the prespecified statistical threshold.** Over the eleven held-out years it grew 15.92% per year after modeled costs, exceeding 13.27% for broad equities and 5.69% for the low-profitability decile. This is evidence in favor of the hypothesis. The uncertainty interval still permits underperformance. There were no actual trades or live fund observations. [Preregistration](https://github.com/KlausWintersberger/tradingbot-arbitrage/commit/012548c)

| Portfolio and evaluation | Net annual growth | Annual volatility | Worst month-end loss from peak | Sharpe above bills |
|---|---:|---:|---:|---:|
| High profitability, development 2000–14 | 6.33% | 14.26% | −41.78% | 0.37 |
| Broad market, development 2000–14 | 4.68% | 15.73% | −50.33% | 0.25 |
| High profitability, holdout 2015–25 | 15.92% | 15.96% | −19.73% | 0.89 |
| Low profitability, holdout 2015–25 | 5.69% | 24.40% | −50.07% | 0.27 |
| Broad market, holdout 2015–25 | 13.27% | 15.54% | −24.86% | 0.76 |
| Bills, holdout 2015–25 | 1.80% | 0.56% | −0.14% | — |

High profitability outperformed broad equities in 8 of 11 calendar years. The primary annualized geometric wealth advantage was **+2.34%**, with a 95% paired 12-month block-bootstrap interval of **−0.56% to +5.44%**. The development estimate was +1.58% per year (−1.78% to +5.97%). Raising annual style drag from 50 to 150 bp reduced held-out relative performance to +1.31% (−1.56% to +4.38%). Even the zero-incremental-drag case yielded a lower endpoint of −0.06%. Relative to the low decile, the holdout advantage was +9.68% per year with an interval of −0.81% to +22.52%. Negative lower bounds matter for a precommitted rule intended to select sustainable edges. Multiple exploratory candidates were also studied on the same US stock history.

| Simulated starting USD | High ending USD | Broad ending USD | Low ending USD | Bills ending USD |
|---:|---:|---:|---:|---:|
| 100 | 508.05 | 393.82 | 183.88 | 121.75 |
| 500 | 2,540.25 | 1,969.12 | 919.42 | 608.73 |
| 1,000 | 5,080.49 | 3,938.24 | 1,838.83 | 1,217.45 |
| 5,000 | 25,402.47 | 19,691.21 | 9,194.17 | 6,087.25 |
| 10,000 | 50,804.93 | 39,382.41 | 18,388.35 | 12,174.50 |

The model invests all cash and measures terminal liquidation after eleven years. Proportional costs allow model results to scale linearly. Taxes, minimum position sizes and tracking error could change actual investor results. Three unit tests passed. A separate Decimal calculation starting with gross raw returns reconciled all 24 combinations of period, portfolio and modeled cost. The source supplied 312 continuous monthly observations from 2000 through 2025. Only derived aggregates and source hashes are in the public evidence archive.

## Implementation and interpretation

This test asks whether a long-only allocation to profitable US companies beats owning the broad market. It freezes the published tenth and first operating-profitability deciles, continuous stock ownership, and the testing dates before retrieving the portfolio series. The earlier project already knew the broad-market benchmark path. The 2015–2025 window provides a retrospective chronological comparison and shares the same market regimes as the other equity experiments. Selecting a successful rule from many backtests increases false-discovery risk. [Prespecified experiment](QUALITY_PROTOCOL.md)

Each June, French sorts eligible NYSE, AMEX and Nasdaq firms with positive book equity using NYSE breakpoints. The ratio uses last fiscal year's revenues less cost of goods sold, interest expense and selling, general and administrative expenses, divided by book equity. These prior-year inputs reduce immediate reporting look-ahead. The archive is one revised vintage, so it cannot reconstruct the exact information available to a broker at each rebalance. Individual companies with extreme ratios can influence the outer deciles. Novy-Marx documented a related gross-profits-to-assets premium, which motivates examining operating profitability but does not establish a directly replicable strategy under this definition. [Official portfolio construction](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_port_form_op.html) · [Novy-Marx profitability research](https://www.nber.org/papers/w15940)

Growth compounds every month. The primary test deducts 25 bp annual expenses and 50 bp annual implementation drag from each style portfolio, 3 bp annual expenses for broad-market exposure, 10 bp annual expenses for bills, and 5 bp on entry and on final liquidation for every portfolio. The implementation drag is an assumed allowance for turnover, trading frictions and tracking differences. Underlying spreads, historical position sizes, taxes and actual fund-level fees are unobserved. Financial-statement sorting can overweight specific sectors, sizes or companies. Excess return relative to one broad index is insufficient to establish factor-adjusted alpha.

An individual with $100 would need a suitable fractional fund whose holdings match this precise decile. The series supplies historical pretax research portfolio returns. It does not identify such a fund. At $10,000, direct replication would still require historical point-in-time fundamentals and corporate actions, fractional allocations, and affordable index reconstitutions. A commercial quality ETF can use return on equity, leverage, earnings stability or sector constraints in addition to profitability. Such a product requires a separate rule-to-holdings validation, independent live or historical fund returns, spreads/fees, and prospective observations. [SEC fractional shares bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/fractional-share-investing-buying-slice-instead-whole-share)

## Reproduce on Windows

Download the original [portfolio ZIP](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Portfolios_Formed_on_OP_CSV.zip) and [market factors ZIP](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip). The official files update. Verify both input hashes against the [aggregate results](quality-results.zip) for an exact replay. In the project directory run:

~~~powershell
$d = Join-Path $env:USERPROFILE Downloads
py -3 quality_research.py "$d\Portfolios_Formed_on_OP_CSV.zip" "$d\F-F_Research_Data_Factors_CSV.zip" --out exports/quality
py -3 -m unittest -v test_quality_research
~~~

The aggregate archive contains metrics (compounded wealth, CAGR, monthly-close drawdown, annualized volatility and Sharpe), primary capital and year-by-year tables, paired annual geometric relative-performance bootstrap intervals and the data-source fingerprints. Returns are decimal fractions and capital is in USD. Time in equities is 100% for all stock portfolios and zero for bills; reported transition counts capture only entry and terminal exit. Underlying constituent turnover remains unknown. Drawdowns between month ends may exceed those shown.
