import unittest
from datetime import date
from decimal import Decimal as D

import etf_study as study
from fund_lots import Account, Trades, action_calendar, floor_units, rules, simulate


class FundLotTests(unittest.TestCase):
    def test_three_equal_sleeves_include_cost_and_never_borrow(self):
        a, ledger = Account(D(100)), Trades()
        p = dict(A=D(60), B=D(70), C=D(500))
        a.rebalance(tuple(p), p, rules("modern_fractional", date(2022, 1, 3), 5), ledger)
        self.assertEqual(a.units, {"A": D(".555"), "B": D(".475"), "C": D(".066")})
        self.assertEqual(ledger.gross, D("99.550"))
        self.assertEqual(a.cash, D("0.400225"))
        self.assertEqual(ledger.tickets, 3)
        self.assertEqual(a.cash + ledger.gross + ledger.costs, D(100))
        self.assertEqual(floor_units(D(".5555"), D(".001")), D(".555"))
        with self.assertRaises(ValueError):
            floor_units(D("-.001"), D(".001"))

    def test_signed_rebalance_uses_sales_before_purchases(self):
        a, ledger = Account(D(0), {"Z": D(10)}), Trades()
        a.rebalance(("A",), dict(A=D(3), Z=D(10)), rules("whole", date(2022, 1, 3), 50), ledger)
        self.assertEqual(a.units, {"A": D(33), "Z": D(0)})
        self.assertEqual(a.cash, D(".005"))
        self.assertEqual(ledger.costs, D(".995"))

    def test_fractional_minimum_checked_after_rounding(self):
        rule = rules("modern_fractional", date(2021, 1, 1), 0)
        a, ledger = Account(D("1.01")), Trades()
        a.rebalance(("A",), {"A": D(1001)}, rule, ledger)
        self.assertEqual(a.units, {"A": D(".001")})
        a.rebalance((), {"A": D(800)}, rule, ledger)
        self.assertEqual(a.units["A"], D(".001"))
        self.assertEqual(ledger.skipped, 1)
        a.rebalance((), {"A": D(1000)}, rule, ledger)
        self.assertEqual(a.units["A"], 0)
        a, ledger = Account(D("1.01")), Trades()
        a.rebalance(("A",), {"A": D(750)}, rule, ledger)
        self.assertEqual(a.cash, D("1.01"))
        self.assertFalse(a.units)

    def test_historical_ticket_and_fractional_boundaries(self):
        a, ledger = Account(D(15)), Trades()
        pre = rules("historical_access", date(2019, 10, 4), 0)
        a.rebalance(("A",), {"A": D(10)}, pre, ledger)
        self.assertEqual(a.cash, D(".05"))
        a.rebalance((), {"A": D(3)}, pre, ledger)
        self.assertEqual(a.units["A"], 1)
        self.assertEqual(ledger.tickets, 1)
        self.assertEqual(rules("historical_access", date(2019, 10, 7), 0).ticket, 0)
        self.assertEqual(rules("historical_access", date(2020, 1, 28), 0).step, 1)
        self.assertEqual(rules("historical_access", date(2020, 1, 29), 0).step, D(".001"))

    def test_nontraded_entitlement_survives_sale(self):
        a, ledger = Account(D(0), {"XLF": D(10)}), Trades()
        paid = date(2016, 9, 22)
        rule = rules("modern_fractional", paid, 50)
        a.distribution("XLF", paid, D(".139146"), "in_kind")
        a.rebalance((), {"XLF": D(19)}, rule, ledger)
        self.assertEqual(a.marked_claims(paid, {paid: D(32)}), D("44.526720"))
        pre = a.cash
        a.pay(paid, {paid: D(32)}, rule, ledger)
        self.assertEqual(a.cash - pre, D("44.3040864"))
        self.assertEqual(a.marked_claims(paid, {}), 0)
        self.assertEqual(ledger.tickets, 2)

    def test_unsettled_cash_and_end_liquidation_remain_separate(self):
        i = study.serial(202503)
        start, ex, end, paid = date(2025, 2, 28), date(2025, 3, 20), date(2025, 3, 31), date(2025, 4, 30)
        nav = {t: {start: D(10), ex: D(10), end: D(10), paid: D(10)} for t in (*study.SYMBOLS, "XLRE")}
        sessions = {i - 1: [start], i: [ex, end], i + 1: [paid]}
        schedule = action_calendar({"SPY": {ex: (paid, D(1), "cash")}}, sessions)
        result, rows = simulate(nav, schedule, sessions, {i: 0.01}, [i], "broad",
                                {i: {}}, 0, 101, "whole")
        self.assertEqual(result["available_cash"], D("101.01"))
        self.assertEqual(result["distributions_still_marked"], D(10))
        self.assertEqual(result["terminal_marked"], D("111.01"))
        self.assertEqual(result["executed_orders"], 2)
        self.assertAlmostEqual(rows[0][1], 111.01 / 101)

    def test_split_and_no_lookahead_on_pay_date(self):
        i = study.serial(202512)
        start, split, end = date(2025, 11, 28), date(2025, 12, 5), date(2025, 12, 31)
        sessions = {i - 1: [start], i: [split, end]}
        nav = {t: {start: D(80), split: D(41), end: D(41)} for t in (*study.SYMBOLS, "XLRE")}
        schedule = action_calendar({"XLK": {split: (end, D(2), "cash")}}, sessions)
        targets = {i: {"rotation": (("XLK",), "ranked")}}
        result, _ = simulate(nav, schedule, sessions, {i: .01}, [i], "rotation", targets, 0, 100, "whole")
        self.assertEqual(result["terminal_marked"], D("106.20"))  # Cash 20 + interest .2 + units 2×41 + 2×2 dividend.

    def test_minimum_unliquidated_not_reported_as_cash(self):
        i = study.serial(202503)
        start, end = date(2025, 2, 28), date(2025, 3, 31)
        nav = {t: {start: D(1000), end: D(600)} for t in (*study.SYMBOLS, "XLRE")}
        result, _ = simulate(nav, {}, {i - 1: [start], i: [end]}, {i: 0}, [i], "broad", {i: {}},
                             0, 1, "modern_fractional")
        self.assertEqual(result["available_cash"], 0)
        self.assertEqual(result["unsold_funds_mark"], D(".6"))
        self.assertEqual(result["terminal_marked"], D(".6"))
