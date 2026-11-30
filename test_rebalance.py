"""Independent ledger and causality checks for the BTC weight-band study."""
from datetime import date,timedelta
from decimal import Decimal as D
import unittest

from history_models import Bar
from rebalance import execute, should_reset, simulate, target_order


def bars(opens,close=None):
    close=close or opens
    return [Bar(date(2024,1,1)+timedelta(days=i),D(str(p)),D(str(c)),D(1000))
            for i,(p,c) in enumerate(zip(opens,close))]


class RebalancingTests(unittest.TestCase):
    def test_no_cost_half_allocation_and_matched_drift(self):
        b=bars([100,200,300,400])
        m,_,fill=simulate(b,0,3,1000,"drift50",0,0)
        self.assertEqual(m["final_usd"],2500)
        self.assertEqual([t["units"] for t in fill],[5,5])
        self.assertEqual(m["resets"],0)

    def test_lagged_size_ignores_future_fill_day_while_trade_can_move(self):
        # 5 BTC + $500, BTC closes at $200 on day 1; the specified sale is 1.25 units.
        b=bars([100,100,100,40,110,110],[100,200,100,100,100,110])
        _,_,fill=simulate(b,0,5,1000,"band5",0,0)
        reset=[t for t in fill if t["kind"]=="rebalance"][0]
        self.assertEqual((reset["units"],reset["price_usd"]),(D("1.25"),40))
        self.assertEqual(reset["fill"]-reset["decision"],timedelta(days=2))

    def test_round_trip_costs_match_direct_cash_formula(self):
        b=bars([100,100,100])
        m,_,fill=simulate(b,0,2,1000,"drift50",60,10)
        units=fill[0]["units"]
        buy_cash=units*D("100.1")*D("1.006")
        sale_cash=units*D("99.9")*D(".994")
        self.assertLess(abs(m["final_usd"]-(1000-buy_cash+sale_cash)),D(".00000001"))
        self.assertGreater(m["fee_usd"],0)
        self.assertGreater(m["slip_usd"],0)

    def test_exact_band_edges_and_month_turn(self):
        first=date(2025,2,1)
        prior=first-timedelta(days=1)
        for cash,unit in [(45,55),(55,45)]:
            self.assertFalse(should_reset("band5",D(1),D(cash),D(unit),first,prior))
        self.assertTrue(should_reset("band5",D(1),D(44),D(56),first,prior))
        self.assertTrue(should_reset("monthly50",D(1),D(50),D(50),first,prior))
        self.assertFalse(should_reset("monthly50",D(1),D(50),D(50),first,first))

    def test_target_and_quantity_clipping(self):
        buy=D("1.105"); sell=D(".91")
        for units in (D(1),D(12)):
            signed=target_order(D(500),units,D(100),buy,sell)
            cash=D(500)-signed*100*(buy if signed>0 else sell)
            self.assertLess(abs(cash-100*(units+signed)),D(".00001"))
        cash,units,t=execute(D(100),D(0),D(99),bars([100])[0],D(".01"),D(".01"))
        self.assertTrue(t["clipped"])
        self.assertGreaterEqual(cash,0)
        self.assertLess(units,1)

    def test_no_carryover_and_small_minimum(self):
        b=bars([100,300,100])
        result,marks,fills=simulate(b,0,2,D("1"),"drift50",0,0)
        self.assertEqual(fills,[])
        self.assertEqual(marks,[1.,1.,1.])
        self.assertEqual(result["final_usd"],1)
        zero,_,_=simulate(b,0,2,1000,"cash",60,10)
        self.assertEqual(zero["net_usd"],0)

    def test_oscillating_and_trending_paths(self):
        errors=[]
        for prices in ([100,200,200,200,200,50,50,50,50,200,200,200,200,100],
                       [100,110,120,130,140,150,160,170,180,190,200,210]):
            tape=bars(prices)
            m,marks,trades=simulate(tape,0,len(tape)-1,1000,"band5",0,0)
            self.assertTrue(len(trades)>2)
            # Independent valuation from trade dates and accumulated signed BTC.
            cash=D(1000); qty=D(0); byday={t["fill"]:t for t in trades}
            for i,bar in enumerate(tape):
                if i>0:
                    errors.append(abs(float(cash+qty*bar.op)-marks[i]))
                t=byday.get(bar.day)
                if t:
                    signed=t["units"]*(1 if t["side"]=="buy" else -1)
                    qty+=signed
                    cash-=signed*bar.op
            self.assertEqual(cash,m["final_usd"])
        self.assertLess(max(errors),1e-9)


if __name__=="__main__":
    unittest.main()
