"""Independent checks of the causal signal, conservation of cash and risk statistics."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile
from sector_research import industries, metrics, rank_signals, rebalance, relative, simulate


class SectorTests(unittest.TestCase):
    def test_missing_sentinel_in_source_percent_units(self):
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/"industry.zip"
            with ZipFile(src,"w") as z:
                z.writestr("industry.csv","Average Value Weighted Returns -- Monthly\n,"+
                           ",".join("abcdefghijkl")+"\n199801,-99.99"+",0"*11+"\n")
            with self.assertRaisesRegex(ValueError,"Missing/invalid"):
                industries(src)

    def test_skip_lag_month_and_current(self):
        dates=list(range(13))
        names=list("abcdefghijkl")
        monthly={d:[0.]*12 for d in dates}
        for d in range(11):
            monthly[d][3]=.01
            monthly[d][4]=.02
            monthly[d][5]=.03
        monthly[11][11]=50
        monthly[12][11]=100
        scores=rank_signals(names,dates,monthly)
        self.assertEqual([i for i,w in enumerate(scores[12]) if w], [3,4,5])
        monthly[0][3]=-.9
        self.assertEqual([i for i,w in enumerate(rank_signals(names,dates,monthly)[12]) if w], [0,4,5])

    def test_entry_substitution_and_drift(self):
        k=.005
        first,traded=rebalance([0.,0.],[1.,0.],k)
        self.assertAlmostEqual(first,1/(1+k))
        self.assertAlmostEqual(traded,first)
        rotated,traded=rebalance([1.,0.],[0.,1.],k)
        self.assertAlmostEqual(rotated,(1-k)/(1+k))
        self.assertAlmostEqual(traded,1+rotated)
        after,traded=rebalance([.6,.4],[.5,.5],k)
        self.assertAlmostEqual(traded,.2)
        self.assertAlmostEqual(after,1-.2*k)

    def test_drift_vs_static_holding_and_terminal_cost(self):
        dates=[201501,201502]
        monthly={d:[0.]*12 for d in dates}
        monthly[201501][0]=1.
        monthly[201502][0]=1.
        market={d:SimpleNamespace(market=.01,bill=.001) for d in dates}
        paths={mode:simulate(mode,monthly,market,{},(201501,201502),0)
               for mode in ["buy_hold_12","equal_weight"]}
        drag=(1-.001)**(2/12)
        bh=paths["buy_hold_12"]
        self.assertAlmostEqual(bh[0]["growth"]*bh[1]["growth"],(4+11)/12*drag)
        ew=paths["equal_weight"]
        self.assertAlmostEqual(ew[0]["growth"]*ew[1]["growth"],(13/12)**2*drag)
        broad=simulate("broad",monthly,market,{},(201501,201501),50)
        self.assertAlmostEqual(broad[0]["growth"],(1-.005)/(1+.005)*1.01*(1-.0003)**(1/12))

    def test_drawdown_and_paired_confidence(self):
        path=[dict(growth=x,rf=0.,turnover=0.,max_weight=1.) for x in [1.1,.8,1.4]*4]
        self.assertAlmostEqual(metrics(path)["max_month_end_drawdown"],-.2)
        self.assertEqual(relative(path,path),(0.,0.,0.))

    def test_fixed_tie_order(self):
        names=list("fedcbalkjihg")
        dates=list(range(13))
        scores=rank_signals(names,dates,{d:[0.]*12 for d in dates})
        self.assertEqual({n for n,w in zip(names,scores[12]) if w},{"a","b","c"})
