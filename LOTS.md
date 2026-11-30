# What a whole share cost at eleven historical sector rebalances

At all eleven September fiscal year-ends from 2015 through 2025, **$100 could buy none of the 84 possible three-fund baskets under equal one-third spending caps**. At $1,000 every basket could be represented at each annual observation, though integer sizing left cash uninvested. At $500 capacity depended on the signals. Four of the six retrospectively identifiable October baskets fit all three legs. In every one of those six cases, the complete ranking inputs in the SEC dataset became public after the September decision cutoff. No qualifying trade follows from these observations. [Monthly study](ETF.md) · [Annual nominal NAVs](sector_annual_nav.csv) · [55 account-date results](sector_lot_capacity.csv)

## A cross section in the units an investor then held

The trust's Financial Highlights give a dollar NAV per share at each fiscal period end. The 2019 and 2024 original annual filings each cover five years, and the 2025 original supplies the final year. We used the same fiscal end for SPY from its own N-30D reports. The fund cross sections comprise 99 sector fund NAVs and 11 SPY NAVs. Each CSV row identifies both source accessions. For 2015–24 the nine sector observations were also matched to overlapping 2017, 2021 and 2023 filings or the comparative columns in the original 2025 report. All matched to the cent. A fiscal end on a weekend uses the fund's reported valuation for that fiscal end. These are accounting NAVs. Actual exchange bid/ask and closing prints can differ.

| September columns used | Select Sector SPDR Trust | SPDR S&P 500 ETF Trust |
|---|---|---|
| 2015–19 | [2019 N-CSR](https://www.sec.gov/Archives/edgar/data/1064641/000119312519307136/d818899dncsr.htm) | [2019 N-30D](https://www.sec.gov/Archives/edgar/data/884394/000119312519302203/d818891dn30d.htm) |
| 2020–24 | [2024 N-CSR](https://www.sec.gov/Archives/edgar/data/1064641/000119312524270452/d870399dncsr.htm) | [2024 N-30D](https://www.sec.gov/Archives/edgar/data/884394/000119312524266771/d814670dn30d.htm) |
| 2025 | [2025 original N-CSR](https://www.sec.gov/Archives/edgar/data/1064641/000119312525308890/d66357dncsr.htm) | [2025 N-30D](https://www.sec.gov/Archives/edgar/data/884394/000119312525297563/d18808dn30d.htm) |

That original 2025 table matters. The trust later amended the financial highlights for XLY, XLE, XLB, XLK and XLU after a 2-for-1 split after the close on December 4, 2025. The original audited financials were posted by the issuer on November 26. September 2025 XLK is $282.03 in the original and $141.01 in the amended table. Using the restated September figure would incorrectly admit a share of XLK to a $166.67 sleeve in the $500 account. XLF's 2016 distribution of XLRE represents a different event. A dollar NAV snapshot does not need a synthetic share conversion across dates. A return ledger through that distribution would have to track the additional security or cash in lieu. [Trust amendment, explanatory note](https://www.sec.gov/Archives/edgar/data/1064641/000119312526031265/d81465dncsra.htm) · [2017 corroboration](https://www.sec.gov/Archives/edgar/data/1064641/000119312517361289/d410381dncsr.htm) · [2021 corroboration](https://www.sec.gov/Archives/edgar/data/1064641/000119312521347707/d250003dncsr.htm) · [2023 corroboration](https://www.sec.gov/Archives/edgar/data/1064641/000119312524016779/d89797d485bpos.htm) · [Broker access and corporate actions](FUND_ACCESS.md)

## Which research signals could a small account represent?

For each year and cash balance we enumerate all 84 combinations of three of the nine original funds. Each sleeve can buy `floor((capital / 3) / (NAV × 1.0005))` shares. The 5 bps per dollar bought is the study's assumed one-way cost. Each date starts with new cash. The minimum balance for at least one share of each selected name under the equal-budget rule is `3 × max(selected NAVs) × 1.0005`, rounded up to a cent. Buying one of each for the sum of their three prices can require less money and would violate some target budgets. The count of fitting baskets measures coverage of possible selections. The combinations need not be equally likely.

| Fiscal end | Eventual October rank, highest first | Minimum capital | $500 shares in rank order | $500 residual | $1,000 shares | $1,000 residual | Latest filing date required |
|---|---|---:|---|---:|---|---:|---|
| Sep 2020 | XLK, XLY, XLV | $441.20 | 1, 1, 1 | $130.51 | 2, 2, 3 | $155.40 | Nov 19, 2020 |
| Sep 2021 | XLE, XLF, XLI | $293.46 | 3, 4, 1 | $95.55 | 6, 8, 3 | $93.28 | Nov 26, 2021 |
| Sep 2022 | XLE, XLU, XLP | $216.05 | 2, 2, 2 | $91.48 | 4, 5, 4 | $117.46 | Nov 28, 2022 |
| Sep 2023 | XLK, XLI, XLE | $491.92 | 1, 1, 1 | $144.19 | 2, 3, 3 | $96.55 | Nov 28, 2023 |
| Sep 2024 | XLF, XLK, XLU | $677.74 | 3, 0, 2 | $202.40 | 7, 1, 4 | $133.56 | Nov 25, 2024 |
| Sep 2025 | XLF, XLK, XLY | $846.52 | 3, 0, 0 | $338.28 | 6, 1, 1 | $154.60 | Nov 26, 2025 |

Ranks use the frozen monthly implementation. Each October holding month needs 11 distribution-reinvested monthly returns per sector from the preceding October through August inclusive. The fiscal NAVs supply conditional historical sizing only. The earliest filing dates in the captured public N-PORT records determine eligibility. For 2015–2018 all 99 return inputs per rank were missing. In 2019, 81 were missing. For 2020–25 all were eventually reported, and in each year at least one arrived in November. Even if a later comparison finds an independently timestamped price feed available in September, a complete monthly corporate-action and trading-price history would still be necessary to simulate portfolio wealth. [Frozen rule](ETF_PROTOCOL.md) · [840 reported fund-months and source provenance](etf-source.zip) · [Example XLK September 2024 N-PORT and acceptance](https://www.sec.gov/Archives/edgar/data/1064641/0001752724-24-264596-index.htm)

At $100, every eventually identifiable basket received zero shares in every selected fund. At $500, across **all** baskets 84/84 fit in eight annual observations, 56/84 in 2021, and 35/84 in 2024 and 2025. The SPY control also becomes size constrained. A $500 account could afford one or more SPY shares at nine of the eleven NAVs, losing access in 2024 and 2025. At $100 it could buy zero on all eleven dates. At $1,000 it could buy at least one SPY on all eleven dates, though idle cash and exposure varied. The $5,000 and $10,000 cases fit every sector basket in every snapshot. Dividend timing, tax, brokerage commission schedules, share aggregation, actual closing prices, retained positions and between-date cash flows are outside this entry calculation. It supplies neither a monthly backtest nor a profit estimate.

## Reproduction

The source monthly CSV SHA-256 is `013125b5c6e7b1bf92b25474287c3e9f7974039ec5d671a9bf3c0d23afd2edf8`. The 55-row UTF-8/LF result has SHA-256 `6704ad539f118048165cc16b97d824aff8ba0298ee6143782cb295c3ef1062e4`. Three tests check integer boundaries including fees, coverage by independent combinatorial counting, and full reproduction directly from the frozen source archive.

~~~powershell
Expand-Archive .\etf-source.zip .\exports\lots-source
py -3 lot_capacity.py .\exports\lots-source\etf_monthly.csv --out .\exports\lots-recomputed.csv
py -3 -m unittest -v test_lot_capacity
~~~

The output columns give fiscal end and decision proxy dates, cash in USD and cost in bps, whole SPY shares obtainable with the whole balance, count of individual funds and baskets fitting one-third caps, and total baskets. `missing_rank_inputs` counts absent fund-months among the 99 required. `latest_required_disclosure` is the latest first filing date among those inputs when all are present. `causal_rank_status` and `causal_rank` describe the decision using timely records. `eventual_rank` and `eventual_shares` are aligned, slash-separated tickers and whole-share quantities using all eventual filings. `eventual_cash_usd` includes unspent dollars after the modeled purchase costs and `min_equal_budget_usd` gives the minimum capital to represent every selected leg. Blank fields mean the necessary evidence was unavailable.
