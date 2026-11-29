"""Independent payoff and sizing checks for the offline market screen."""
from decimal import Decimal as D
from itertools import combinations
import unittest

from discovery_analysis import best_no_subset, bitcoin_ranges, cost_of, diagnostic_pairs, pm_routes, portfolios


class DiscoveryTests(unittest.TestCase):
    def test_bitcoin_cross_event_boundary_and_outage(self):
        prefix="If the simple average of the sixty seconds of CF Benchmarks' Bitcoin Real-Time Index (BRTI) before 7 PM EST"
        family={s:{"contract_terms_url":"https://assets.kalshi.com/contract_terms/BTC.pdf"} for s in ("KXBTC","KXBTCD")}
        mk={}
        for t,clause,kind,low,high in (("KXBTC-D-B","between 10-19.99","between",10,"19.99"),
                                      ("KXBTCD-D-L","above 9.99","greater","9.99",None),
                                      ("KXBTCD-D-H","above 19.99","greater","19.99",None)):
            mk[t]=dict(event_ticker=t.rsplit("-",1)[0],close_time="instant",rules_secondary="same",
                       rules_primary=f"{prefix} is {clause} at 7 PM EST",strike_type=kind,floor_strike=low,cap_strike=high)
        cases=list(bitcoin_ranges(mk,mk,family))
        self.assertEqual(len(cases),3)
        for v in (None,D("9.99"),D("9.995"),D(10),D("19.99"),D("19.995")):
            truth=dict(zip(mk,(v is not None and 10<=v<=D("19.99"),v is not None and v>D("9.99"),
                               v is not None and v>D("19.99"))))
            for _,legs,floor in cases:
                self.assertGreaterEqual(sum(truth[t]==(side=="yes") for t,side in legs),floor)
        mk["KXBTC-D-B"]["rules_secondary"]="different fallback"
        self.assertFalse(list(bitcoin_ranges(mk,mk,family)))

    def test_nested_direction_and_strike_boundaries(self):
        members = {t: {"strike_type": "greater", "floor_strike": v}
                   for t, v in (("a", -1), ("b", 0), ("c", 1))}
        routes = list(portfolios("KXCPI", members, {"collateral_return_type":"DIRECNET"}))
        self.assertEqual(len(routes), 3)
        for _, ((a, side1), (b, side2)), floor in routes:
            self.assertEqual((side1, side2), ("yes", "no"))
            values = [int(i > members[a]["floor_strike"]) + int(i <= members[b]["floor_strike"])
                      for i in (-2, -1, 0, 1, 2)]
            self.assertEqual(min(values), floor)
        self.assertFalse(list(portfolios("KXCPI",members,{})))

    def test_exclusive_is_not_exhaustive(self):
        members = {t: {"ticker":t, "status":"active"} for t in "abc"}
        event = {"mutually_exclusive":True, "markets":list(members.values())}
        for kind, legs, floor in portfolios("KXBTC", members, event):
            payouts=[sum((t==winner) == (side=="yes") for t, side in legs) for winner in "abc-"]
            if kind == "yes_basket_conditional":
                self.assertEqual(min(payouts),0)
            else:
                self.assertEqual(min(payouts),floor)
        self.assertFalse(any(k=="yes_basket_conditional" for k, *_ in portfolios("KXBTC",dict(list(members.items())[:2]),event)))

    def test_optimal_no_subset_matches_brute_force(self):
        books = {t: {"venue":"K","no":[(D(p),D(q))]} for t,p,q in
                 (("a",".2","10"),("b",".3","10"),("c",".4","0.1"),("d",".99","10"))}
        rates=dict.fromkeys(books,".07")
        selected=best_no_subset(books,rates,10)
        feasible=[]
        for n in range(2,len(books)+1):
            for members in combinations(books,n):
                legs=[(t,"no") for t in members]
                cost=cost_of(legs,books,rates,10)
                if cost:
                    feasible.append((10*(n-1)-sum(cost),tuple(legs)))
        self.assertEqual(selected,max(feasible)[1])

    def test_depth_fee_and_failed_stress(self):
        b={"a":{"venue":"K","yes":[(".49","1"),(".51","1")]}}
        legs=[("a","yes")]
        self.assertEqual(cost_of(legs,b,{"a":".07"},2), (D("1"),D(".0350")))
        self.assertEqual(cost_of(legs,b,{"a":".07"},2,cent_precision=True), (D("1"),D(".04")))
        self.assertIsNone(cost_of(legs,b,{"a":".07"},2,True))
        self.assertIsNone(cost_of(legs,b,{"a":None},2))

    def test_pm_threshold_requires_identical_fallback(self):
        def market(strike, fallback):
            return {"description":f"Measure is above {strike}%. {fallback}", "contractTermsUrl":"https://example.org/CPIC.pdf",
                    "marketSides":[{"long":True,"description":"Yes"},{"long":False,"description":"No"}]}
        markets={"a":market(1,"prior month"),"b":market(2,"prior month"),"c":market(3,"void")}
        self.assertEqual([legs for kind,legs,_ in pm_routes(markets,markets) if kind=="nested"],
                         [(("a","yes"),("b","no"))])

    def test_rejected_fed_comparison_can_lose_both(self):
        p="rdc-usfed-fomc-2026-12-09-cut25"
        k="KXFEDDECISION-26DEC-C25"
        routes=list(diagnostic_pairs({p: {},k:{}},{}))
        self.assertEqual(len(routes),2)
        truth={p:True,k:False}  # 30 bp cut
        pay=[sum(truth[t]==(s=="yes") for t,s in legs) for _,legs,_ in routes]
        self.assertEqual(sorted(pay),[0,2])
        self.assertTrue(all(name=="cross_terms_rejected" for name,_,_ in routes))
