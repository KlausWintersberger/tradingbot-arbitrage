# Four-week U.S. Treasury auction benchmark

## Why measure this

An active strategy ties up cash. Its after-fee return should beat a passive alternative available at a comparable balance and holding period. A regular four-week Treasury bill can be bought in $100 face increments through an eligible, funded account. A compliant noncompetitive tender receives the same auction price as other accepted tenders. This makes the primary auction a more auditable small-balance comparison than a quoted secondary-market yield. The screen assumes holding to maturity and makes no purchase. [Treasury auction rules and participation](https://www.treasurydirect.gov/marketable-securities/buying-a-marketable-security/) · [Bill terms and minimum](https://www.treasurydirect.gov/marketable-securities/treasury-bills/)

## What the calculation means

### Historical results

From January 2021 through December 2025 the fixed rule selected 52 nonoverlapping tenders. These are simulated gains over the entire five-year period in US dollars. Real account profit and forward campaign profit remain unmeasured.

| Starting cash | Direct-channel gain | Annualized | Average share invested | With $1 cost per tender | With 24% tax on interest |
|---:|---:|---:|---:|---:|---:|
| $100 | $12.42 | 2.37% | 76.4% | $0.00 | $9.30 |
| $500 | $62.99 | 2.40% | 76.4% | −$1.67 | $47.64 |
| $1,000 | $128.78 | 2.45% | 77.5% | $71.19 | $95.71 |
| $5,000 | $666.43 | 2.53% | 79.1% | $609.52 | $498.19 |
| $10,000 | $1,339.32 | 2.55% | 79.3% | $1,282.82 | $1,002.06 |

At $100, reserving $1 for the fee left less than the $100 face minimum. No tenders qualified under that stress. At $500, fees and lot rounding turned the five-year gain slightly negative. At $1,000, January 2015–December 2020 produced $43.67 over six years (0.71% annualized); January 1–November 29, 2026 produced $25.67 over the partial year (2.82% annualized). In the eleven separate complete-year $1,000 runs the minimum, median and maximum returns were 0.014%, 1.114% and 3.984%. Idle cash earned zero in each comparison. A separate integer-cent implementation reproduced purchase counts and ending wealth across all 70 base cases.

The 2018 Treasury transition calendar independently identifies the November 20 auction as a regular four-week issue with a **25-day actual term**. The validator uses each bill's official classification and actual issue-to-maturity day count. [Contemporaneous Treasury calendar](https://home.treasury.gov/system/files/276/auctionschedule_fy18.pdf)

The [protocol](TREASURY_PROTOCOL.md) fixes each capital level and time partition before data acquisition. At each eligible tender date the hypothetical bidder reserves cash for whole units of $100 face, chooses quantity without observing the eventual clearing price, pays the award price at issue, and receives face at maturity. The model rounds purchase debit upward to the cent and waits for the first auction strictly after maturity before submitting a new bid. This conservative cash gap differs from TreasuryDirect's optional automatic reinvestment. No overnight cash interest, borrowing, trading spread or resale proceeds are assumed.

Zero reserve-account interest is the simple comparison. Actual annual rates, purchasing power and federal tax treatment vary. A $1 ticket-cost scenario changes purchase affordability and each return. A separate hypothetical 24% federal tax applies to each positive interest receipt. The base assumes a zero direct-channel fee. An investor needing immediate liquidity could face a materially different comparison as a four-week bill on TreasuryDirect cannot complete the usual 45-day initial holding period for a transfer before maturity. The equity is reported at unaccreted cost until redemption. It does not represent an observed daily liquidation value. [Selling before maturity](https://www.treasurydirect.gov/marketable-securities/selling-marketable-securities/) · [Treasury pricing and interest](https://www.treasurydirect.gov/marketable-securities/understanding-pricing/)

## Verification

On November 30, 2026, the commissioning snapshot at **00:15:52 UTC** stopped at the November 19 auction because its last date filter used the official record date. Inspection showed that this date can be the later issue date. The corrected capture at **00:19:20 UTC** filters the tender date. It returned **622 distinct auctions** from January 6, 2015 through November 25, 2026. All 622 prices agreed with the independent discount-rate check; three overlapping legacy/current records agreed. All complete months in the study were represented. The latest auction, CUSIP **912797WH6**, priced at **$99.679944 per $100** at a high discount rate of **4.115%**. Its December 1 issue and December 29 maturity are after the historical analysis cutoff, so its interest was excluded. The two captures produced byte-identical results for all 210 scenario rows. On acquisition day neither snapshot contained an auction tender dated inside the new seven-day campaign. Earlier historical auctions are not new forward observations. [Verified hosted collection](https://github.com/KlausWintersberger/tradingbot-arbitrage/actions/runs/46328174863) · [Research data and CSVs](treasury-results.zip)

Each response file has an acquisition timestamp, exact source URL, record count and SHA-256. Each normalized auction retains instrument identity, tender/issue/maturity dates and the observed price. Where a high discount rate is present, an independently implemented discount-rate identity checks the published price up to reported rounding. The updated fiscal dataset began October 1, 2026; matching issue records must agree between the overlapping versions. Four unit tests initially verified causal lot sizing, reserve cash, conservative rounding, holiday-independent calendar maturity, incomplete term exclusion, stress fees, tax, duplicate handling, discount-rate consistency and checksum failures. Data reuse is explicitly permitted for commercial and noncommercial use. [Fiscal Data licensing](https://fiscaldata.treasury.gov/about-us/) · [October 2026 schema change](https://fiscaldata.treasury.gov/featured-content/treasury-auctions-data-updates-enhancements/) · [Auction data dictionary](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)

## Statistical and operational limits

Nominal gains are contractual compensation for lending and do not identify an active trading edge. Realized rates follow common monetary regimes; multiple weeks in the same regime are correlated. Annual reset returns and the separated five-year fixed evaluation period quantify historical dispersion. They give no lower confidence bound on a future market-beating return. There is no fit, search over bill terms or capital-specific parameter tuning. Issuer payment, eligibility, no default or payment delay, and on-time tender are assumed. A TreasuryDirect account or a participating bank or broker is required for an actual investment. No such account was accessed, opened or funded. Treasury exposures are not a frictionless intraday reserve for a trading strategy. Keep a simultaneous strategy's shares of committed capital disjoint.

For test and replay commands, source schemas, scheduled dates and monitoring instructions, see [OPS.md](OPS.md). The seven-day forward collector observes publications. It cannot measure a complete four-week holding return within that span.
