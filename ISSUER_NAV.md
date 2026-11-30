# Historical US sector ETF test using sponsor valuations

The frozen three-sector rule lost to SPY over the full 2015–2025 validation period. Reinvesting at sponsor valuations and charging 5 basis points on each dollar transacted produced **11.24% annual growth** for rotation, **11.31%** for monthly equal-weight sectors and **13.42%** for SPY. The active portfolio fell less from its month-end peak. Its annual relative return versus SPY was −1.92%, with a paired 95% interval of −5.38% to +3.26%. A strong ten-month finish in 2026 did not satisfy the historical promotion criteria. All figures are simulated, before taxes. [Frozen protocol](ETF_PROTOCOL.md) · [Aggregate results](issuer-nav-results.zip)

## Historical validation, January 2015 through December 2025

| Fractional portfolio | CAGR, 5 bp | Peak-to-trough decline, 5 bp | CAGR, 25 bp |
|---|---:|---:|---:|
| Rotate among the top three original sector ETFs | 11.24% | 15.90% | 10.09% |
| Rebalance equally across nine | 11.31% | 23.68% | 11.20% |
| Hold SPY | 13.42% | 23.87% | 13.38% |
| Hold the French monthly bill series | 1.92% | 0.00% | 1.92% |

For 132 monthly decisions, the score used eleven months ending two months before the return month. Under the modeled publication dates, all 132 decisions had the required inputs. The 5 bp annual relative return against equal-sector exposure was −0.06%, with an interval of −2.96% to +3.09%. Intervals resample paired twelve-month blocks 5,000 times. The validation regime was already known when the protocol was written.

Whole-share ending values below use the published NAV in the share units in force on each rebalance date. Beginning balances are independent. An aggregate 5 bp charge applies to each dollar bought or sold, including opening purchases and final liquidation.

| Initial | Rotation | Equal sectors | SPY | Average rotation cash at rebalance |
|---:|---:|---:|---:|---:|
| $100 | $125.21 | $123.22 | $123.22 | 96.98% |
| $500 | $1,395.16 | $1,026.32 | $1,616.90 | 16.40% |
| $1,000 | $2,976.07 | $2,769.38 | $3,743.41 | 8.11% |
| $5,000 | $15,904.16 | $15,559.52 | $19,304.45 | 1.54% |
| $10,000 | $32,089.11 | $31,861.81 | $39,275.28 | 0.78% |

For $100, the model could buy a selected sector only occasionally, and could never afford one SPY share over this simulated path. The two equal $123.22 outcomes came from bills. At $500, 25 bp lowered rotation to $1,234.27 and SPY to $1,613.16. At $1,000 the corresponding values were $2,725.94 and $3,655.73. Fractional and whole-share paths both missed the SPY validation criterion.

## Subsequent and earlier periods

January–October 2026 supports a fully invested fractional comparison because all ten sets of equity factors are present and the portfolios carry zero cash between rebalances. At 5 bp, cumulative returns were **+38.71% rotation, +17.56% equal sectors and +11.58% SPY**. At 25 bp they were +37.31%, +17.00% and +11.13%. These ten months are descriptive. The obtained French one-month bill series ends in September 2026, so integer-account, risk-adjusted and bill-benchmark outputs stop in September. [French data library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html)

The ten NAV histories start on December 1, 2003. Reconstructible full-month returns begin in January 2004. The dividend file has no XLK row for the first quarter of 2006, so the adapter withholds those three months across the common panel. The development samples reset to cash at January 2004 and April 2006. The result archive includes each contiguous segment separately.

## Price history, distributions and verification

* **Observed inputs.** Each of the ten funds has the same 5,787 daily NAV dates through November 25, 2026. The official NAV spreadsheet fields include date, NAV, shares outstanding and net assets. Nine sector distributions start in the 1999 calendar year, and SPY distributions start in 1993. The most recent distributions for these funds in the downloaded file were in September 2026. All ten have the expected quarterly rows throughout the validation period. The incomplete current quarter is usable through October because its complete month precedes the usual December distribution and the workbook extends past October. [SPY issuer data page](https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy) · [Issuer distribution page](https://www.ssga.com/us/en/intermediary/resources/documents/etf-dividend-distributions)
* **Historical shares.** All nine September 2024 sponsor NAVs agree with the original SEC annual report to within a cent. XLB, XLE, XLK, XLU and XLY doubled their shares on December 5, 2025. Daily NAV movements and those SEC anchors confirm the downloaded NAVs retain the historical per-share units. The simulation doubles held shares before valuing them at post-split NAV. [SEC financial highlights](https://www.sec.gov/Archives/edgar/data/1064641/000119312524270452/d870399dncsr.htm) · [Issuer split notice](https://investors.statestreet.com/investor-news-events/press-releases/news-details/2025/State-Street-Investment-Management-Announces-Share-Splits-for-Five-Select-Sector-SPDR-ETFs/default.aspx)
* **2016 noncash distribution.** The spreadsheet's dollar-labeled dividend field contains 0.139146 on September 19 for XLF. SEC filings identify these as **XLRE shares per XLF share**. The ordinary XLF cash distribution on September 16 remains separate. The model marks the XLRE entitlement at daily XLRE NAV until September 22. The sector return index reinvests the marked proceeds in XLF. The integer account models selling the entitlement inclusive of its fractional portion at that day's NAV, charges the assumed cost and retains the cash. The actual broker price for whole shares and cash-in-lieu payment for any fractional share could differ. [Trust annual report](https://www.sec.gov/Archives/edgar/data/1064641/000119312516786454/d235287dncsr.htm) · [OCC adjustment notice](https://www.miaxglobal.com/sites/default/files/alert-files/XLF_Distribution_39575.pdf)
* **Return reconstruction.** Sector financial highlights expressly assume distribution reinvestment on the payable date. Until then, the sector index recognizes a receivable from the ex-date. For SPY, ex-date fractional compounding replicates the monthly N-PORT series to within 0.53 bp. SPY's separate prospectus performance table describes payment-date reinvestment with a period-end convention. The output preserves both alternate timing reconciliations. Whole-share portfolios always track actual cash payment dates, including across month-end, and cannot spend a receivable. The model applies the published monthly bill rate to cash on hand immediately after rebalancing. Cash arriving during the month earns no modeled interest until the next rebalance. [Sector annual report](https://www.sec.gov/Archives/edgar/data/1064641/000119312516786454/d235287dncsr.htm) · [SPY performance convention](https://www.sec.gov/Archives/edgar/data/884394/000119312525014030/d912756d497.htm)
* **Independent reconciliation.** Against 870 original regulator-reported monthly returns over July 2019–September 2026, the median absolute difference is 0.244 bp and the largest is 1.828 bp for XLE in December 2019. The earlier all-ex-date convention produced a maximum 34.909 bp difference in March 2020. Using pay-date for every fund yielded a maximum 7.381 bp difference for SPY. We corrected the sector timing using the Trust's stated convention, kept the rule and costs fixed, and reran the study. An independent implementation reproduced the full validation and later fully-invested terminal multiples, and the small-account validation amounts. [SEC evidence and audit](ETF.md)
* **Historical availability and fills.** The code assigns a modeled availability date of the next NAV session. Fund filings document daily calculation at the exchange close, but the downloaded XLSX is one later vintage with no observation-by-observation original publication timestamps or revision history. The primary filing-date replay separately enforces observed SEC disclosure dates. For this experiment purchases and sales use indicative NAV. Exchange closing prices, actual spreads, commissions, partial fills, taxes, broker eligibility, settlement liquidity and historically available fractional precision are unverified. The published estimates support a research comparison and cannot certify achievable execution. [Sector valuation policy](https://www.sec.gov/Archives/edgar/data/1064641/000095013508000333/b67903a1e485bpos.htm) · [SEC filing replay](ETF.md) · [Account restrictions and tradability](FUND_ACCESS.md)

## Reproduce privately on Windows

Download the original NAV workbooks for XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY, SPY and XLRE. Each fund's official product page offers **Most Recent NAV / NAV History**. The filename is `navhist-us-en-TICKER.xlsx` with a lowercase ticker. Save the sponsor's `spdr-etf-historical-distributions.xlsx` and Dartmouth's `F-F_Research_Data_Factors_CSV.zip` alongside those files. Prepare the first-public regulator monthly files following ETF.md. The source terms allow reasonable internal copies. The published archive contains original aggregate research calculations and input fingerprints. [Direct SPY workbook](https://www.ssga.com/library-content/products/fund-data/etfs/us/navhist-us-en-spy.xlsx) · [Direct distributions workbook](https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx) · [Sponsor terms](https://www.ssga.com/us/en/footer/terms-and-conditions)

```powershell
py -m unittest test_issuer_nav -v
py issuer_nav.py --inputs "$env:USERPROFILE\Downloads" --sec C:\research\etf_monthly.csv --out C:\research\issuer-results --zip C:\research\issuer-nav-results.zip
```

The aggregates file contains cost, gross turnover, share of cash, monthly drawdown, annual volatility, risk-adjusted returns and cumulative wealth. The paired file contains 95% validation intervals. The three reconciliation files summarize residuals by fund and calculation convention. The equity-only file contains the ten-month fractional results. The manifest fingerprints the precise source files. New source vintages can revise inputs, coverage and numerical results.
