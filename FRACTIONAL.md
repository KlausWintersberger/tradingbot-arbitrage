# Small-account execution sensitivity for issuer NAVs

## Specification fixed before running the issuer-history lot study

Use the original nine ETFs, SPY and RF, the dates, signals and benchmarks in [ETF_PROTOCOL.md](ETF_PROTOCOL.md). Buy and sell only at the last observed session's nominal NAV. The issuer adapter models daily NAV returns becoming available on the next observed session. The historical availability of the complete files at each decision remains unverified. This study measures the sensitivity of dollar balances to implementability assumptions.

Run each strategy, SPY, equal sectors and bills at $100, $500, $1,000, $5,000 and $10,000, with one-way proportional charges of 5, 25 and 50 basis points on dollars actually traded.

| Policy | Voluntary order rules |
|---|---|
| Modern fractional | $1 minimum order value, increments of 0.001 shares rounded down. Apply the modern terms to all dates as a counterfactual. |
| Whole | Whole-share increments. |
| Historical access stress | Whole shares before January 29, 2020, modern fractional increments thereafter. Add $4.95 per executed order before October 7, 2019. This combines published practices from two brokers as a sensitivity. Historical exemptions for individual funds remain unknown. |

Start every contiguous evaluation period in cash. Compute an equal dollar budget per selected fund from spendable cash and held units. Exclude unsettled distribution receivables. Sell excess and deselected units first. Round buys down after deducting all assumed costs from each additional sleeve budget. Scale buy budgets proportionally to remaining cash when selling costs or an unsellable residue reduce purchasing power. Apply the minimum to the resulting order's gross value. Skip sales with nonpositive net proceeds. Compare signed quantities before rounding a trade. Preserve holdings if a rank is unavailable. Use no margin or deposits.

Interest accrues on the cash left after the opening rebalance. Cash dividends become available on the first observed session on or after payment. Ex-date holders keep the entitlement when they sell before payment. Integer splits update the held units. The September 2016 XLF share distribution creates a separate XLRE claim. Sell that claim on the payment session at XLRE NAV less costs as a proxy for cash in lieu and sale of whole units. Broker allocations, actual cash in lieu and executable prices are unobserved. An uneconomic sale leaves the asset marked and unspent.

At the end, sell transferable holdings using the same order rules. Report cash actually available, the mark of any unpaid claim or uneconomic residue, and total marked wealth separately. These include assumed NAV marks, spread/commission allowances and bill interest. The cash-only terminal figure is a conservative liquidity measure. Opening equity, orders, marked/executable terminal amounts, costs and turnover are independently checkable in synthetic tests. Keep issuer workbooks and derived private outputs outside Git.
