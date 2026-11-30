# Testing sector rotation with actual funds

This companion to the [academic industry study](SECTOR.md) fixes nine funds from one original family and their real tickers. The holdings, classification and performance can differ from the twelve SIC portfolios in the earlier study. The [preregistered protocol](ETF_PROTOCOL.md) separates empirical success from the ability to reproduce it with small, funded brokerage orders.

## Available data and execution model

The SEC's N-PORT datasets cover filings beginning October 2019. Fund filings report NAV returns with distributions reinvested. Publication can arrive well after the holding period. For example, the sector trust's report on September 30, 2024 was filed December 4. A return published in December cannot supply a decision taken in October. Earlier exchange prices may have contained enough information, but making that claim requires another independently dated lawful source. [SEC N-PORT catalog](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets) · [Select Sector SPDR Trust filing times](https://www.sec.gov/Archives/edgar/data/1064641/0001193125-24-270452-index.htm) · [Definition of US market factors and RF](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/f-f_factors.html)

Each portfolio starts a contiguous period with fully funded cash. Fractions model fund NAV total returns and charge proportional buy and sell friction. Cash earns the matched French one-month bill return, which presumes access to a bill-like yield with no cash-sweep fees. With missing or late signal information the causal rotation holds its existing amounts and skips the rebalance. Its final liquidation still incurs costs. A second timing diagnostic uses the same formula with the returns ultimately reported for every signal month. This comparison is explicitly ineligible to support a deployable edge. A separate dollar ledger reproduces fractional allocations, fees and each monthly valuation with decimal calculations, including price drift and final liquidation.

Actual ETF holdings have bid-ask spreads, market-price discounts or premiums to NAV, broker-specific fractional ordering rules and tax consequences. A whole-share simulation needs actual nominal market closes, cash paid to shareholders and split ratios for every instrument in each month. In December 2025, State Street split five of these funds 2-for-1. A backward-adjusted share-price graph can misstate the historical minimum stake by a factor of two. Noncash distributions and cash-in-lieu events require their own treatment. Missing prices or corporate-action reviews exclude the whole-share path. [State Street split notice](https://investors.statestreet.com/investor-news-events/press-releases/news-details/2025/State-Street-Investment-Management-Announces-Share-Splits-for-Five-Select-Sector-SPDR-ETFs/default.aspx) · [SEC on fractional trading](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/fractional-share-investing-buying-slice-instead-whole-share)

## Results from dated SEC disclosures

The [aggregate results](etf-results.zip) use 870 fund-month returns across all ten instruments. All ten have 87 consecutive observations from July 2019 to September 2026. For each ticker the median lag from the return month-end to the first identified filing date is 89 calendar days. The longest lag is 122 days. This delay is consistent with quarterly public disclosure of three monthly observations under the applicable filing schedule. [SEC quarterly publication rule](https://www.sec.gov/rules-regulations/2019/02/amendments-timing-requirements-filing-reports-form-n-port) · [SEC delay of the change to monthly publication](https://www.sec.gov/newsroom/press-releases/2025-64)

The causal rotation could rank **zero of 87 decision months**. July 2019 through June 2020 lacked a complete signal window. July 2020 through September 2026 had enough historical returns to rank once the filings arrived, but every one of those 75 decisions predated at least one required filing. The rotation kept its entire balance in the bill proxy and generated no stock trades. More timely data from a different feed could change eligibility.

| Fractional model | July 2019–December 2025, net CAGR at 5 bps | 25 bps | 50 bps | January–September 2026, net cumulative return at 5 bps |
|---|---:|---:|---:|---:|
| Causal rotation, same result as bills | 2.63% | 2.63% | 2.63% | 2.72% |
| SPY | 15.56% | 15.49% | 15.40% | 12.56% |
| Equal weight in nine sector funds | 12.84% | 12.69% | 12.52% | 10.53% |
| Retrospective rotation using eventually filed returns | 13.81% | 12.93% | 11.84% | 31.89% |

In the 78-month historical segment, $500 modeled at the base cost ended at $592.06 in the filing-aware rotation, $1,280.08 in fractional SPY, $1,096.14 in equal-weight sectors and $1,159.13 in the retrospective rotation. The first 12 months of the retrospective rotation remained in bills due to missing warm-up data. Relative geometric annual performance of this retrospective path against SPY was −1.52%, with a paired 12-month-block 95% interval from −7.75% to +7.27%. Against equal-weight sectors it was +0.86%, with a range of −3.95% to +5.51%. Both intervals include zero. In the later nine-month eventual-returns calculation all nine decisions require price information that the filings had yet to reveal.

**Eligibility decision: keep research capital at $0.** Coverage was 0/168 requested development months, 78/132 historical-validation months, and 9/10 later months. The synchronized nominal market-price and corporate-action histories required for whole-share performance were unavailable. Every formal acceptance condition remains unverified. Publicly dated sector returns permit an audit of what the funds earned, but using late filings for monthly portfolio formation produced no qualifying signals. A later study of timely inputs would need a verified historical publication clock, actual prices for each small-account rebalance and a new forward evaluation. The periods here share information with the earlier academic industry experiment.

## Reading the outputs

The separate issuer-workbook reconstruction must account for the difference between becoming entitled to a distribution and receiving cash that can be reinvested. The sector trust's audited financial highlights reinvest cash at NAV on its payment date. Its 2016 XLF holder distribution included XLRE shares, which need to be valued until delivery. SPY has its own reporting method, including special calendar-year-end treatment in its prospectus performance table. Reconstructions using the issuer's current history assume when those values would have become public. The dated SEC experiment above uses the actual filing dates. [Sector trust 2016 report](https://www.sec.gov/Archives/edgar/data/1064641/000119312516786454/d235287dncsr.htm) · [Sector trust 2026 report](https://www.sec.gov/Archives/edgar/data/1064641/000119312526256847/d128483dncsrs.htm) · [SPY 2025 prospectus](https://www.sec.gov/Archives/edgar/data/884394/000119312525014030/d912756d497.htm)

At the observed November 25, 2026 exchange closes, a $100 account with three equal target allocations could buy one whole share of **none** of the nine funds within its per-fund budget. At $500, eight were individually affordable. The September 2024 NAV cross-section gave counts of zero and seven, respectively. Fractional-share results therefore require an explicit broker and size assumption for these balances. The cross-sections are capacity diagnostics and cannot replace a historical whole-share ledger. [Nominal-price evidence and sizing details](FUND_ACCESS.md)

The offline program takes a local fund-month CSV and official French factors ZIP. The source CSV requires month (YYYYMM), ticker, total_return as a decimal fraction, and available_date (ISO filing date). For multiple disclosures it selects the earliest identified publication and rejects conflicts on the same earliest date. The holdings analysis requires all ten returns and the bill rate for each evaluated month. A missing month divides a window into separate segments. Each segment starts in cash and is clearly labeled with actual dates. This prevents connecting two observed equity curves across a blind interval.

~~~powershell
Expand-Archive -Path etf-source.zip -DestinationPath exports\etf -Force
$mirror = Get-Content exports\etf\etf_monthly.csv
$supplement = Get-Content etf_filings_2026q3.csv | Select-Object -Skip 1
$combined = (($mirror + $supplement) -join [char]10).TrimEnd([char]10) + [char]10
$destination = Join-Path $PWD 'exports\etf\combined.csv'
[IO.File]::WriteAllText($destination, $combined, [Text.UTF8Encoding]::new($false))
py -3 etf_study.py $destination "$env:USERPROFILE\Downloads\F-F_Research_Data_Factors_CSV.zip" --out exports\etf-results.zip
py -3 -m unittest -v test_etf_study
~~~

The combined input has 870 fund-months. Its SHA-256 is `2c884b9b14bdc33bcd4a8517e9812d5bec13732c714390c14467c303acd1871b`. The [phase verifier](verify_phase5.py) also performs the merge and compares the regenerated aggregate files with the committed results.

Provide an optional `--prices nominal.csv` only with verified columns month, ticker, start_close, end_close, shares_per_start_share, cash_dividend_per_start_share (USD), source, and corporate_action_review equal to cash_and_integer_splits_only. End prices are nominal after all splits in that holding month. Shares due to each beginning share and cash dividends per beginning share must be explicitly documented. The integer ledger models dividends being received and held until month end, and it rejects reverse splits, spinoffs or other unsupported noncash actions. The program never sends orders.

| File | Fields and interpretation |
|---|---|
| coverage.csv | Requested segment, number of months scheduled and actually joint-covered, exact contiguous data windows. |
| source_coverage.csv | Distinct disclosed months per fund, earliest/latest available month, median and maximum lag in calendar days from month end to earliest identified publication. |
| summary.csv | Period, dates, completeness flag, account model, sizing balance, fee assumption, strategy, number of months, ending/starting wealth, segment return, CAGR/volatility/Sharpe where sufficient, worst month-end drawdown, average cash fraction, total fees per initial dollar, cumulative turnover, and counts of usable, late or missing ranks. Fractions use a $1 normalized path then scale to the balances. |
| capital.csv | Initial/final USD, portfolio growth in USD and terminal wealth differences versus broad equity and equal sector weights at matched costs and size. |
| calendar.csv | Net return by calendar year and months present, with positions carried within each contiguous segment. |
| intervals.csv | Sampled validation interval and benchmark, annual geometric relative performance, paired circular year-block 95% bounds. A partial validation interval is descriptive only. |
| gate.csv | Each acceptance condition for the causal fractional path (shared across all balances) and $500/$1,000 whole-share paths. Blank means unavailable. Promotion requires every result to be true. |
| input_hashes.json | Byte hashes for the exact input ETF returns, bill return source and optional nominal prices. |
