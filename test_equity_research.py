"""Tests for signal timing, input integrity, execution costs and equity arithmetic."""
import math
import unittest
from decimal import Decimal, localcontext

from equity_research import Month, metric, next_month, relative_interval, replay, signals, validate


class EquityStudyTests(unittest.TestCase):
    def test_month_window_skips_most_recent_complete_month(self):
        rows=[Month(i,.01,0) for i in range(14)]
        # Positions 0..11 form the history for row 13. Rows 12 and 13 cannot affect it.
        rows[12]=Month(12,-.99,0)
        rows[13]=Month(13,-.99,0)
        self.assertEqual(signals(rows),{13:1})
        rows[11]=Month(11,-.99,0)
        self.assertEqual(signals(rows),{13:0})

    def test_missing_month_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"199802"):
            validate([Month(199801,0,0),Month(199803,0,0)])
        self.assertEqual(next_month(202512),202601)

    def test_bill_benchmark_and_timing_costs(self):
        rows=[Month(202001,.1,.002),Month(202002,-.04,.003)]
        decisions={202001:1,202002:0}
        path=replay(rows,decisions,"trend",(202001,202002),5)
        self.assertEqual([x["transitions"] for x in path],[1,2])
        with localcontext() as ctx:
            ctx.prec=32
            d=Decimal
            # Independent cash ledger pays entry and both the switch and last liquidation.
            wealth=d(100)*(1-d(".0005"))*(1+d(".1"))*(1-d(".0003"))**(d(1)/12)
            wealth=wealth*(1-d(".0005"))*d("1.003")*(1-d(".001"))**(d(1)/12)*(1-d(".0005"))
        self.assertAlmostEqual(100*metric(path)["multiple"],float(wealth))
        bills=replay(rows,decisions,"bills",(202001,202002),5)
        self.assertEqual(sum(x["transitions"] for x in bills),2)

    def test_identical_paths_have_zero_relative_interval(self):
        path=[dict(net_return=.01) for _ in range(24)]
        self.assertEqual(relative_interval(path,path),(0,0,0))

    def test_month_end_drawdown_includes_starting_cash(self):
        path=[dict(net_return=-.25,bill_return=0,transitions=1,equity_weight=1),
              dict(net_return=.2,bill_return=0,transitions=1,equity_weight=1)]
        self.assertEqual(metric(path)["max_month_end_drawdown"],-.25)
        self.assertTrue(math.isclose(metric(path)["multiple"],.9))
