# Fixed investable US sector-fund experiment

The academic rotation motivated this distinct test. The 2015–2025 market regime and the earlier industry's outcome are already known. Future forward evaluation uses untouched months after the algorithm and data adapter are frozen. No new ETF price or return observations were reviewed before this protocol.

## Instruments and dates

Fix the nine original US Select Sector SPDR ETFs: XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV and XLY. Benchmarks are SPY (broad US equity), monthly equal weights across the same nine, and US one-month Treasury bills (French RF). Exclude later entrants XLRE and XLC. A fixed surviving fund family creates survivorship and selection exposure. Use historical ETF total-return factors from an identified issuer or a permitted equivalent source, including distributions. Use separate genuine nominal share prices with verified corporate actions for whole shares. Fund expenses are embedded in fund returns.

The segments are January 2001–December 2014 development, January 2015–December 2025 historical validation in a known regime, and January–October 2026 later evaluation. Each starts in cash and includes opening and final liquidation costs. Use synchronized complete months for all ten funds and bills. Partial data must be labeled by dates. No forward-filled missing returns or substitute assets.

## Active rule

For return month t, compound each sector ETF's monthly returns from t−12 to t−2 inclusive. Skip t−1. Rank in descending order, break ties by ticker and target equal weights in the top three. Rebalance at the preceding month-end valuation, a full monthly reporting interval after the last signal close. No same-close signal. A month-end NAV/close is a pricing proxy. Disclose the price source, reinvestment method and actual available dates.

Where returns come from disclosures with a known publication date, require disclosure by the day before the decision cutoff. Use the prior month's final calendar weekday as the monthly decision proxy, recognizing that a source lacking exchange-holiday data cannot certify the exact last-session date. If the required signals are absent or arrived late, keep the current holdings and place no rebalance. An initially empty portfolio stays in bills. Report the fraction of decisions actually eligible. Also show the same rule with all eventual returns assumed timely as an explicitly retrospective data diagnostic, excluded from all acceptance gates. No alternative signal window will be chosen after observing which dates were available.

## Simulations

Use $100, $500, $1,000, $5,000 and $10,000. Compare fractional exposure and integer-share implementation when valid nominal prices with corporate actions are available. For the latter, buy whole shares without exceeding each target budget or total cash including fees. Leave residual cash in bills. Retain held units when target permits. Charge 5, 25 or 50 bps per dollar bought or sold including first entry and final exit. All portfolios are unleveraged and long only. Separate assumed fees, slippage and spread allowances from observed returns. Explicitly disclose dividend, split, cash-interest, and reinvestment conventions. No fill, spread or price is inferred from an unavailable observation.

## Evidence and gate

Report wealth, annual geometric returns, month-end drawdowns, annualized volatility and excess-return Sharpe, turnover, cash exposure, costs, dollars by starting capital and disjoint segments. Use 5,000 paired circular bootstrap draws of twelve-month blocks (seed 4125) for 2015–2025 relative to SPY and equal-weight sectors. January–October 2026 has fewer than twelve months and supplies descriptive compounding only. Historical paths and related experiments share information.

Advance to prospective paper validation only if, at 5 and 25 bps, the strategy beats SPY and equal sectors in both 2015–2025 and January–October 2026 for $500 and $1,000, base validation lower 95% bounds exceed zero versus both, and base validation drawdown is no greater than SPY. These conditions apply in both fractional and whole-share implementations. Missing genuine prices or a missing required period precludes promotion. Freeze changes after seeing data and label any technical deviation.
