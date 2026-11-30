from datetime import date
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from etf_study import (SECTORS,SYMBOLS,Return,audit_fractional,coverage,decision_cutoff,decisions,fractional,load_prices,
                       load_returns,metrics,paired_interval,select,serial,whole,yyyymm)


class ETFTests(unittest.TestCase):
    def setUp(self):
        self.i=serial(201501)
        self.returns={(h,t):Return(.005+(j%4)/100,date(2012,1,1))
                     for h in range(self.i-12,self.i+4) for j,t in enumerate(SYMBOLS)}
        self.bills={h:.001 for h in range(self.i-12,self.i+4)}

    def test_month_arithmetic_and_cutoff(self):
        self.assertEqual(yyyymm(serial(201512)+1),201601)
        self.assertEqual(decision_cutoff(serial(202205)),date(2022,4,29))

    def test_signal_timestamps_stale_and_skip(self):
        leaders=select(self.returns,self.i,True)[0]
        self.assertEqual(leaders,("XLI","XLV","XLF"))
        self.returns[self.i-1,"XLB"]=Return(999.,date(2030,1,1))
        self.assertEqual(select(self.returns,self.i,True)[0],leaders)
        self.returns[self.i-2,"XLU"]=Return(.01,decision_cutoff(self.i))
        self.assertEqual(select(self.returns,self.i,True),(None,"late_disclosure"))
        self.assertIsNotNone(select(self.returns,self.i,False)[0])

    def test_vintage_earliest_and_conflicting(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/"input.csv"
            f.write_text("month,ticker,total_return,available_date\n201501,XLB,.04,2015-05-01\n201501,XLB,.03,2015-03-02\n",
                         encoding="utf-8")
            self.assertEqual(load_returns(f)[self.i,"XLB"].value,.03)
            with f.open("a") as out:
                out.write("201501,XLB,.05,2015-03-02\n")
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                load_returns(f)

    def test_coverage_and_missing_inputs(self):
        del self.returns[self.i+1,"SPY"]
        self.assertEqual(coverage(self.returns,self.bills,201501,201503),[[self.i],[self.i+2]])

    def test_fractional_no_signal_stays_in_bills(self):
        ranks={self.i:{"rotation":(None,"late_disclosure")}}
        rows=fractional(self.returns,self.bills,[self.i],"rotation",ranks,.005)
        self.assertAlmostEqual(rows[0][1],1.001)
        self.assertEqual(rows[0][3],0)
        self.assertEqual(metrics(rows)["decisions_late"],1)

    def test_fractional_buy_hold_and_terminal_fees(self):
        ranks={self.i:{}}
        result=fractional(self.returns,self.bills,[self.i],"broad",ranks,.005)
        self.assertAlmostEqual(result[0][1],(1+self.returns[self.i,"SPY"].value)*.995/1.005)
        self.assertGreater(result[0][3],0)

    def test_whole_shares_splits_dividends_residual(self):
        i=self.i
        prices={(i,t):(D(60),D(32),D(2),D(1)) for t in SYMBOLS}
        rows=whole(self.returns,self.bills,prices,[i],"broad",{i:{}},0,100)
        self.assertAlmostEqual(rows[0][1],(40*1.001+64+1)/100)
        self.assertEqual(rows[0][2],.4)
        rows=whole(self.returns,self.bills,prices,[i],"equal_sectors",{i:{}},5,100)
        self.assertAlmostEqual(rows[0][1],1.001)
        self.assertEqual(rows[0][2],1)

    def test_nominal_price_reconciliation(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/"prices.csv"
            f.write_text("month,ticker,start_close,end_close,shares_per_start_share,cash_dividend_per_start_share,source,corporate_action_review\n"
                         "201501,SPY,10,11,1,0,vendor,cash_and_integer_splits_only\n201502,SPY,12,14,1,0,vendor,cash_and_integer_splits_only\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"closes disagree"):
                load_prices(f)

    def test_ci_limits(self):
        row=[(201501,1.1)]
        self.assertIsNone(paired_interval(row,row))
        self.assertEqual(paired_interval(row*13,row*13),(0.,0.,0.))

    def test_partial_retrospective_paths_cannot_pass_gate(self):
        base=dict(period="validation",account="fractional",sizing_balance=1,bps=5,
                  complete_required_period=False,max_month_end_drawdown=0)
        records=[{**base,"portfolio":mode,"multiple":x} for mode,x in
                 (("rotation",2),("eventual_returns_diagnostic",4),("broad",1),("equal_sectors",1))]
        self.assertTrue(all(row["result"] is None for row in decisions(records,[])))
        eventually_known=[{**row,"complete_required_period":True} for row in records if row["portfolio"]!="rotation"]
        self.assertTrue(all(row["result"] is None for row in decisions(eventually_known,[])))

    def test_independent_calculation_and_multi_month_hold(self):
        i=self.i
        dates=list(range(i,i+4))
        self.returns[i-1,"XLB"]=Return(.2,date(2026,1,1))
        targets={j:{"rotation":select(self.returns,j,True)} for j in dates}
        rows=fractional(self.returns,self.bills,dates,"rotation",targets,.0025)
        self.assertEqual(rows[0][5],"ranked")
        self.assertEqual(rows[1][5],"late_disclosure")
        self.assertEqual(rows[1][3],0.)
        audit_fractional(self.returns,self.bills,dates,"rotation",25,rows)
