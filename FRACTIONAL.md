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

At the end, sell transferable holdings using the same order rules. Report cash after assumed trade settlement, the mark of any unpaid claim or uneconomic residue, and total marked wealth separately. These include assumed NAV marks, spread/commission allowances and bill interest. The cash-only terminal figure is a conservative liquidity measure. Opening equity, orders, marked/executable terminal amounts, costs and turnover are independently checkable in synthetic tests. Keep issuer workbooks and derived private outputs outside Git.

## Reproduce on Windows

Place the eleven original issuer daily NAV workbooks (the nine sector funds, SPY and XLRE), the issuer distribution workbook, and the US monthly Fama–French ZIP in the same private folder. Use the unchanged issuer file names described in `issuer_nav.py`. The adapter ranks the sectors using pay-date reinvestment and uses ex-date reinvestment for the SPY return reference. The simulated accounts carry cash entitlements to actual payment. The study starts fresh on each continuous block of jointly covered months.

```powershell
.\.venv\Scripts\python.exe -m unittest test_fund_lots -v
.\.venv\Scripts\python.exe fund_lots.py "$env:USERPROFILE\Downloads" --out "$env:LOCALAPPDATA\tradingbot-research\fund-lots.csv"
```

The private CSV identifies the date range, portfolio, initial dollars, one-way basis points and order policy in each row. `terminal_marked` is cash plus the end NAV of unsold units and claims. `available_cash` is the cash balance after assumed settlement of terminal sales. Monthly NAV bookkeeping credits sale proceeds for reinvestment at the same rebalance and omits any withdrawal delay or interest timing during broker settlement. `net_marked_pnl` is marked wealth less starting dollars. `total_cost` sums modeled tickets and proportional charges in dollars. `executed_orders` counts each modeled purchase or sale. `skipped_size_or_economics` counts order attempts failing the lot size, $1 floor or minimum viable sale proceeds. `gross_traded_dollars` sums the purchase and sale notionals. `mean_cash_weight` is the mean post-rebalance opening cash fraction. Mark-to-market metrics include outstanding claims. Bills are a return-series proxy with no fund restrictions or minimums. Taxes and realized brokerage fills are outside the model.

See [FUND_ACCESS.md](FUND_ACCESS.md) for the broker rules, fees and corporate actions, and [LOTS.md](LOTS.md) for independent fiscal-end price-unit checks.
