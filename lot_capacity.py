"""Measure whole-share entry capacity at official September fund NAV cross sections."""
import argparse
import csv
from datetime import date
from decimal import Decimal, ROUND_CEILING
from itertools import combinations
from pathlib import Path

from etf_study import BALANCES, SECTORS, SYMBOLS, decision_cutoff, load_returns, select, serial


def read_navs(path):
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as src:
        for row in csv.DictReader(src):
            end = date.fromisoformat(row["fiscal_end"])
            prices = {symbol: Decimal(row[symbol]) for symbol in SYMBOLS}
            if end in seen or (end.month, end.day) != (9, 30):
                raise ValueError(f"Invalid fiscal cross section {end}")
            if any(not p.is_finite() or p <= 0 for p in prices.values()):
                raise ValueError(f"Invalid NAV at {end}")
            seen.add(end)
            yield end, prices


def allocate(capital, legs, navs, multiplier):
    """An independent cash entry. Whole-share counts maximize each equal budget separately."""
    cash = Decimal(capital)
    budget = cash / len(legs)
    shares = [int(budget / (navs[t] * multiplier)) for t in legs]
    total = sum(q * navs[t] * multiplier for q, t in zip(shares, legs))
    return shares, cash - total


def screen(annual_path, returns_path, fee_bps):
    if not fee_bps.is_finite() or fee_bps < 0:
        raise ValueError("Expected finite nonnegative fee")
    multiplier = Decimal(1) + fee_bps / 10000
    returns = load_returns(returns_path)
    for end, navs in read_navs(annual_path):
        month = serial(end.year * 100 + 10)
        rank, _ = select(returns, month, False)
        available_rank, status = select(returns, month, True)
        # select can return on the first missing/late fund. A full-input check gives
        # the explicit missing count and latest first disclosure across the 99 inputs.
        inputs = [returns.get((i, t)) for i in range(month - 12, month - 1) for t in SECTORS]
        latest = max(x.available for x in inputs) if all(inputs) else None
        for capital in BALANCES:
            all_baskets = [allocate(capital, legs, navs, multiplier)
                           for legs in combinations(SECTORS, 3)]
            shares, residual = allocate(capital, rank, navs, multiplier) if rank else ([], None)
            minimum = max(navs[t] for t in rank) * multiplier * 3 if rank else None
            spy_shares, _ = allocate(capital, ("SPY",), navs, multiplier)
            yield dict(fiscal_end=end, decision_cutoff=decision_cutoff(month), usd=capital,
                       one_way_bps=fee_bps, spy_shares=spy_shares[0],
                       funds_fitting_third=sum(navs[t] * multiplier * 3 <= capital for t in SECTORS),
                       complete_baskets=sum(all(counts) for counts, _ in all_baskets),
                       possible_baskets=len(all_baskets), missing_rank_inputs=inputs.count(None),
                       latest_required_disclosure=latest, causal_rank_status=status,
                       causal_rank="/".join(available_rank or ()), eventual_rank="/".join(rank or ()),
                       eventual_shares="/".join(map(str, shares)),
                       eventual_cash_usd=round(residual, 2) if residual is not None else None,
                       min_equal_budget_usd=minimum.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
                       if minimum is not None else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("returns", type=Path, help="SEC monthly fund returns with first publication dates")
    parser.add_argument("--navs", type=Path, default=Path(__file__).with_name("sector_annual_nav.csv"))
    parser.add_argument("--bps", type=Decimal, default=Decimal(5))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = list(screen(args.navs, args.returns, args.bps))
    if not rows:
        raise ValueError("Empty annual NAV input")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
