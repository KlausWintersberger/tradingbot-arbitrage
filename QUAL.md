# Did a purchasable US quality ETF improve on SPY?

**Decision: retain SPY as the equity control and withhold promotion of QUAL as a strategy.** A fractional $1,000 investment in QUAL grew to $2,337.30 from August 2019 through December 2025 after modeled entry and exit costs. SPY grew to $2,524.07 and bills to $1,181.87. QUAL also had the deeper month-end drawdown. Its lead of $7.21 per $1,000 during January–July 2026 came from a separately initialized seven-month evaluation. Both windows fall short of the durations required by the frozen protocol. [Protocol](QUAL_PROTOCOL.md) · [Verified observations](qual_vintages.csv) · [Research exports](qual-results.zip)

## Instrument and evidence

The iShares MSCI USA Quality Factor ETF launched July 16, 2013. Its current MSCI USA Sector Neutral Quality Index targets high return on equity, consistent earnings and low leverage. The issuer's 2025 Financial Highlights report 0.15% fund expenses for each of five fiscal years. Those expenses flow through monthly NAV returns. The fund is a practical test of an investable quality tilt. Its sector control and three selection metrics distinguish it from the project's academic operating-profitability decile. The investor holds the same fund throughout each segment. Index reconstitution occurs inside the fund. [Issuer fact sheet](https://www.ishares.com/us/literature/fact-sheet/qual-ishares-msci-usa-quality-factor-etf-fund-fact-sheet-en-us.pdf) · [Audited financial statements, p. 28](https://www.ishares.com/us/literature/annual-financial-statements/afs-c-ishares-msci-factor-etfs-07-31-en.pdf) · [Earlier profitability study](QUALITY.md)

The capture verified all 112 Parquet partition hashes in the frozen, CC0-distributed SEC N-PORT mirror and required iShares Trust CIK `1100663`, series `S000041444`, class `C000128677`. The 29 accessions yielded 87 fund-month disclosures and 84 distinct months. Three overlapping months were a later amendment with unchanged returns. August 2019 was the first month and July 2026 the last. No months were missing inside that interval. Fourteen development years have zero common observations, validation has 77 of 132 requested months and the later period has seven of ten. Each observed period starts in cash. The static decision requires no lagged return signal. NAV returns still provide no evidence of actual fills. [Immutable mirror](https://huggingface.co/datasets/trader298/sec-nport/tree/a9ace4083d364415e6e558c3514d9e6aa3519519) · [SEC bulk dataset](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets) · [SEC fund identity](https://www.sec.gov/Archives/edgar/data/1100663/000100472626008857/0001004726-26-008857-index.htm)

**Two independent checks.** The original October 2025 SEC filing gives August, September and October returns of 2.57%, 3.22% and 0.88%, matching the captured rows exactly. Separately, we compounded the 12 reported monthly returns through each July 2021–25. The results differed from the issuer's audited annual NAV returns by +2.78, +0.03, +0.36, +0.67 and −1.88 basis points respectively. Monthly returns in these disclosures and the issuer's annual percentage are rounded. We preserved the reported observations. [Original October 2025 filing, Item B.5](https://www.sec.gov/Archives/edgar/data/1100663/000100472625003167/xslFormNPORT-P_X01/primary_doc.xml) · [Issuer Financial Highlights, p. 28](https://www.ishares.com/us/literature/annual-financial-statements/afs-c-ishares-msci-factor-etfs-07-31-en.pdf)

## Returns and capacity

| Partial validation, Aug 2019–Dec 2025 | Ending value per $1,000 | CAGR | Annual volatility | Sharpe over bills | Worst month-end drawdown |
|---|---:|---:|---:|---:|---:|
| QUAL | $2,337.30 | 14.15% | 17.18% | 0.708 | 27.74% |
| SPY | $2,524.07 | 15.52% | 16.63% | 0.799 | 23.87% |
| Bills | $1,181.87 | 2.64% | 0.63% | Undefined | 0% |

The annual geometric return of QUAL relative to SPY was −1.19%, with a 95% paired block interval of −3.66% to +1.38%. This measures relative wealth growth, using 5,000 draws of circular 12-month blocks. There are only about six years of distinct history, and the project has tested other candidates. In January–July 2026, QUAL gained 10.69%, SPY 9.97% and bills 2.11%. The seven-month drawdowns were respectively 6.15%, 5.70% and zero. We do not annualize this partial period. The measured positive absolute return occurs within substantial directional US equity exposure. The full validation and later segments, a positive interval and the drawdown criterion remain unmet.

At 5 bps of friction for each ETF buy and sale, validation ending QUAL values were **$233.73, $1,168.65, $2,337.30, $11,686.51 and $23,373.02** from $100, $500, $1,000, $5,000 and $10,000. At 25 and 50 bps, $1,000 grew to $2,327.97 and $2,316.36. The model charges the fee out of entry cash using `cash/(1+cost)` then multiplies terminal value by `1−cost`. Static QUAL and SPY both pay the same proportional round trip. Their relative wealth comparison is therefore insensitive to that shared parameter. Actual fund-specific spreads, order routing and fractional-share access can differ. The bill control earns the documented US one-month bill proxy, with zero assumed trading charges. [US factor and bill construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_factors.html)

The issuer's original July fiscal year-end NAVs were $137.31, $121.95, $139.91, $171.83 and $184.17 in 2021–25. A fresh $100 account could buy zero whole shares on all five dates at NAV plus 5 bps. In July 2025, $500 could buy two shares and leave $131.48 in cash. A $1,000 balance could buy five and leave $78.69. Account dollars in the previous paragraph assume fractional holdings and reinvested distributions. Real exchange premiums/discounts, taxes, dividend cash timing and intramonth drawdowns remain unmeasured. Comparing these dated unit costs cannot establish whole-share cumulative P&L. [Audited July NAVs, p. 28](https://www.ishares.com/us/literature/annual-financial-statements/afs-c-ishares-msci-factor-etfs-07-31-en.pdf)

## Reproduction and field definitions

From PowerShell in the repository, use the project's frozen US factors download (SHA-256 `b03d39e4bb253dda0f14893db3b78e64b40b8d6549a0fc0fd4111dae84c98618`). The analysis reads the committed QUAL observations, the original SPY data plus the Q3 2026 primary filing supplement, and bills. It uses only the Python standard library. Four tests passed and a second analysis regenerated the archive byte for byte (SHA-256 `854999f86ed0259724c00e77fff40712e7893d9776ca31906a22dac0fd82eff6`). [US factor download](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip)

~~~powershell
py -3 qual_analysis.py qual_vintages.csv "$env:USERPROFILE\Downloads\F-F_Research_Data_Factors_CSV.zip" --out exports\qual-rerun.zip
py -3 -m unittest -v test_qual_fund
Get-FileHash exports\qual-rerun.zip
~~~

To repeat source acquisition, install `duckdb==1.4.3` in the project environment and execute `python qual_fund.py --source etf-source.zip --capture exports/qual-source`. It checks the exact original sector archive's linked partition hashes and returns all vintages. The pinned CSV fingerprint is `c9ed8e0dedd24056806b23408f65e765e9661563c55fdd49f52983778966df8e` for the distributed LF-format file.

| Evidence file | Fields and units |
|---|---|
| qual_vintages.csv | Return month YYYYMM, ticker, unrounded decimal representation of the reported monthly percentage divided by 100, available filing date, filing accession, end date of filing, original/amended type, share class ID and original EDGAR URL. |
| coverage.csv | Period, requested start/end, required and observed month counts, completeness and contiguous windows. |
| metrics.csv, capital.csv | Segment, cost bps per ETF side and portfolio; months, ending multiple, total and annualized return as fractions, annualized monthly volatility, excess-return Sharpe, signed monthly drawdown fraction, investor trading fees/starting assets. Capital export converts to initial and terminal USD for each account size. |
| intervals.csv | Partial validation by fee case; annualized geometric QUAL/SPY wealth-ratio growth and its paired 95% interval, in fractional units. |
| issuer_checks.csv, input_sha256.json | Fiscal year ending July, audited and monthly-compounded returns, difference in basis points, and SHA-256 hashes of the four local input files. |
