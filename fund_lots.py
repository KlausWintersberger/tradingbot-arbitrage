"""Offline share-lot sensitivities on private issuer NAVs. No brokerage integration."""

import argparse
import csv
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal as D, ROUND_FLOOR
from pathlib import Path

import etf_study as study
import issuer_nav as issuer


FRACTIONAL_START = date(2020, 1, 29)
ZERO_COMMISSION_START = date(2019, 10, 7)
POLICIES = ("modern_fractional", "whole", "historical_access")
MODES = ("rotation", "broad", "equal_sectors", "bills")


@dataclass(frozen=True)
class Rules:
    step: D
    minimum: D
    ticket: D
    rate: D


def rules(policy, when, bp):
    if policy not in POLICIES or not 0 <= bp < 10000:
        raise ValueError("Invalid lot policy or fees")
    fractional = policy == "modern_fractional" or (policy == "historical_access" and when >= FRACTIONAL_START)
    ticket = D("4.95") if policy == "historical_access" and when < ZERO_COMMISSION_START else D(0)
    return Rules(D(".001") if fractional else D(1), D(1) if fractional else D(0), ticket, D(bp) / 10000)


def floor_units(units, step):
    if units < 0 or step <= 0:
        raise ValueError("Expected unsigned quantity and positive share increment")
    return (units / step).to_integral_value(rounding=ROUND_FLOOR) * step


@dataclass
class Trades:
    gross: D = D(0)
    costs: D = D(0)
    tickets: int = 0
    skipped: int = 0

    def charge(self, gross, policy):
        cost = policy.ticket + gross * policy.rate
        self.costs += cost
        self.gross += gross
        self.tickets += 1
        return cost


@dataclass
class Account:
    cash: D
    units: dict = field(default_factory=dict)
    # Unsettled entitlements are fixed on the ex date, independent of future ownership.
    claims: dict = field(default_factory=dict)
    residual_xlre: D = D(0)

    def sell(self, ticker, quantity, price, rule, trades):
        if quantity <= 0 or quantity > self.units[ticker]:
            raise ValueError("Invalid sale quantity")
        gross = quantity * price
        if gross < rule.minimum or gross * (1 - rule.rate) <= rule.ticket:
            trades.skipped += 1
            return
        self.cash += gross - trades.charge(gross, rule)
        self.units[ticker] -= quantity

    def rebalance(self, selected, prices, rule, trades):
        if selected is None:
            return
        if len(set(selected)) != len(selected) or any(t not in prices for t in selected):
            raise ValueError("Invalid target set")
        held_value = sum(self.units.get(t, D(0)) * p for t, p in prices.items())
        target = (self.cash + held_value) / len(selected) if selected else D(0)
        for t, old in list(self.units.items()):
            desired = floor_units(target / prices[t], rule.step) if t in selected else D(0)
            if old > desired:
                self.sell(t, old - desired, prices[t], rule, trades)

        budgets = {t: target - self.units.get(t, D(0)) * prices[t] for t in selected}
        budgets = {t: v for t, v in budgets.items() if v > 0}
        total = sum(budgets.values())
        scale = min(D(1), self.cash / total) if total else D(0)
        for t in sorted(budgets):
            # Cap each sleeve and the remaining bank balance, including ticket and variable costs.
            budget = min(budgets[t] * scale, self.cash)
            available = max(D(0), budget - rule.ticket)
            qty = floor_units(available / ((1 + rule.rate) * prices[t]), rule.step)
            gross = qty * prices[t]
            if not qty or gross < rule.minimum:
                trades.skipped += 1
                continue
            self.cash -= gross + trades.charge(gross, rule)
            self.units[t] = self.units.get(t, D(0)) + qty
            if self.cash < 0:
                raise ArithmeticError("Order exceeded settled cash")

    def distribution(self, ticker, paid, amount, kind):
        if amount < 0 or kind not in ("cash", "in_kind"):
            raise ValueError("Invalid distribution")
        amount *= self.units.get(ticker, D(0))
        if amount:
            key = paid, kind
            self.claims[key] = self.claims.get(key, D(0)) + amount

    def pay(self, when, xlre_nav, rule, trades):
        self.cash += self.claims.pop((when, "cash"), D(0))
        qty = self.claims.pop((when, "in_kind"), D(0))
        if qty:
            gross = qty * xlre_nav[when]
            if gross * (1 - rule.rate) > rule.ticket:
                # The compulsory distribution can include fractional XLRE even in a whole-share account.
                self.cash += gross - trades.charge(gross, rule)
            else:
                self.residual_xlre += qty
                trades.skipped += 1

    def marked_claims(self, when, xlre_nav):
        cash_due = sum(a for (_, k), a in self.claims.items() if k == "cash")
        xlre = self.residual_xlre + sum(a for (_, k), a in self.claims.items() if k == "in_kind")
        return cash_due + (xlre * xlre_nav[when] if xlre else 0)


def action_calendar(events, sessions):
    """Map ex and pay events to sessions once, outside the simulation loops."""
    days = sorted(d for part in sessions.values() for d in part)
    if not days or len(days) != len(set(days)):
        raise ValueError("Invalid session calendar")
    dates = set(days)
    schedule = defaultdict(lambda: defaultdict(list))
    if issuer.SPLIT_DAY in dates:
        schedule[issuer.time_slice(issuer.SPLIT_DAY)][issuer.SPLIT_DAY]
    for ticker, items in events.items():
        for ex, (paid, amount, kind) in items.items():
            if ex not in dates:
                continue
            if paid < ex:
                raise ValueError("Distribution paid before ex-date")
            ix = bisect_left(days, paid)
            effective = days[ix] if ix < len(days) else paid
            schedule[issuer.time_slice(ex)][ex].append((ticker, effective, amount, kind))
            if ix < len(days):
                schedule[issuer.time_slice(effective)][effective]
    return {i: sorted(items.items()) for i, items in schedule.items()}


def simulate(nav, schedule, sessions, bills, dates, mode, targets, bp, initial, policy):
    if not dates or initial <= 0 or any(b != a + 1 for a, b in zip(dates, dates[1:])):
        raise ValueError("Expected positive capital and contiguous months")
    account = Account(D(initial))
    total_fees = turnover = D(0)
    tickets = skips = 0
    rows = []
    for pos, i in enumerate(dates):
        start, end = sessions[i - 1][-1], sessions[i][-1]
        p = {t: nav[t][start] for t in study.SYMBOLS}
        initial_mark = account.cash + sum(n * p[t] for t, n in account.units.items())
        initial_mark += account.marked_claims(start, nav["XLRE"])
        trades = Trades()
        selected, reason = study.choices(mode, targets[i])
        account.rebalance(selected, p, rules(policy, start, bp), trades)
        cash_fraction = account.cash / (initial_mark - trades.costs)
        interest = account.cash * D(str(bills[i]))
        for when, events in schedule.get(i, ()):
            if when == issuer.SPLIT_DAY:
                for ticker in issuer.SPLIT_FUNDS & account.units.keys():
                    account.units[ticker] *= 2
            for event in events:
                account.distribution(*event)
            account.pay(when, nav["XLRE"], rules(policy, when, bp), trades)
        account.cash += interest
        prices = {t: nav[t][end] for t in study.SYMBOLS}
        if pos == len(dates) - 1:
            account.rebalance((), prices, rules(policy, end, bp), trades)
        marked_claims = account.marked_claims(end, nav["XLRE"])
        held = sum(n * prices[t] for t, n in account.units.items())
        terminal = account.cash + held + marked_claims
        total_fees += trades.costs
        turnover += trades.gross
        tickets += trades.tickets
        skips += trades.skipped
        rows.append((study.yyyymm(i), float(terminal / initial_mark), float(cash_fraction),
                     float(trades.costs / initial), float(trades.gross / initial_mark), reason, bills[i]))
    summary = dict(terminal_marked=terminal, available_cash=account.cash, unsold_funds_mark=held,
                   distributions_still_marked=marked_claims, net_marked_pnl=terminal - initial,
                   total_cost=total_fees, gross_traded_dollars=turnover, executed_orders=tickets,
                   skipped_size_or_economics=skips)
    return summary, rows


def analyze(folder):
    _, nav, events, returns, sessions, bills = issuer.inputs(folder)
    schedule = action_calendar(events, sessions)
    results = []
    for label, bounds in study.PERIODS.items():
        for dates in study.coverage(returns, bills, *bounds):
            targets = {i: {"rotation": study.select(returns, i, True)} for i in dates}
            for init in study.BALANCES:
                for bp in (5, 25, 50):
                    for policy in POLICIES:
                        for mode in MODES:
                            summary, rows = simulate(nav, schedule, sessions, bills, dates, mode,
                                                     targets, bp, init, policy)
                            results.append(dict(period=label, first=study.yyyymm(dates[0]),
                                last=study.yyyymm(dates[-1]), policy=policy, portfolio=mode,
                                initial=init, bps=bp, **summary, **study.metrics(rows)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbooks", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Private aggregate CSV destination")
    args = parser.parse_args()
    rows = analyze(args.workbooks)
    if not rows:
        parser.error("No jointly covered month")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} private scenario summaries")


if __name__ == "__main__":
    main()
