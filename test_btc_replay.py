"""No-network regression checks of BTC screening, sealed splits and causal fill proxies."""
import csv
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from btc_replay import (BTC_TERMS, END, HOLDOUT, RULE_HASH, START, Ledger, Scenario,
                        cash_change, cluster_ci, replay, screen)


def observation(when, expiry=None, mode="synthetic", changed=None, size="100"):
    from datetime import datetime, timezone
    expiry=expiry or START+3600000
    close=datetime.fromtimestamp(expiry/1000,timezone.utc).isoformat()
    suffix="26NOV3001"
    names=("KXBTCD-"+suffix+"-L","KXBTCD-"+suffix+"-H","KXBTC-"+suffix+"-B")
    events={family+"-"+suffix:dict(series_ticker=family,collateral_return_type=coll)
            for family,coll in (("KXBTCD","DIRECNET"),("KXBTC","MECNET"))}
    series={f:dict(contract_terms_url=BTC_TERMS,fee_type="quadratic",fee_multiplier=1) for f in ("KXBTCD","KXBTC")}
    markets,books={},{}
    for t,clause,typ,low,high,yy,nn in zip(names,("above 9.99","above 19.99","between 10-19.99"),
            ("greater","greater","between"),("9.99","19.99","10"),(None,None,"19.99"),
            (".38",".59",".20"),(".65",".43",".82")):
        event=t.rsplit("-",1)[0]
        rule="If the simple average of the sixty seconds of CF Benchmarks' Bitcoin Real-Time Index (BRTI) before 1 PM EST is "+clause+" at 1 PM EST"
        markets[t]=dict(ticker=t,event_ticker=event,close_time=close,rules_primary=rule,
                        market_type="binary",notional_value_dollars="1.0000",
                        rules_secondary="Official mean of final 60 prices",floor_strike=low,cap_strike=high,
                        status="active",strike_type=typ)
        books[t]=dict(yes=[[yy,size]],no=[[nn,size]],received=when,sent=when-40,status="active",http={})
    if changed:
        for i,side,px,units in changed:
            books[names[i]][side]=[[px,units]] if units else []
    return dict(cycle=when-40,expiry=expiry,received=when,sent=when-40,mode=mode,
                books=books,markets=markets,events=events,series=series,complete=True,rule_sha256=RULE_HASH)


class BitcoinReplayTests(unittest.TestCase):
    def initialize(self, scenario=Scenario("base",500)):
        self.t=START+1000
        f=observation(self.t)
        choices=screen(f,self.t)["nested"]["positive"]
        self.assertTrue(choices)
        a=Ledger(100,scenario)
        a.propose(f["expiry"],self.t,choices)
        return a

    def test_later_request_required(self):
        a=self.initialize()
        early=observation(self.t+520)
        a.observe(early,early["received"])
        self.assertFalse(a.journal)
        later=observation(self.t+1500)
        a.observe(later,later["received"])
        j=a.journal[0]
        self.assertEqual((j["status"],j["requested_per_leg"],j["conditional_floor"]),("full",10,10))
        self.assertEqual(j["entry_proxy_ms"]-j["decision_ms"],1500)
        self.assertLess(a.cash,100)
        self.assertIsNone(j["realized_proxy_net"])
        a.propose(later["expiry"],later["received"],screen(later,later["received"])["nested"]["positive"])
        self.assertFalse(a.pending)

    def test_failed_second_leg_and_costly_later_unwind(self):
        a=self.initialize()
        entry=observation(self.t+1000,changed=[(1,"no",".9","90")])
        a.observe(entry,entry["received"])
        self.assertFalse(a.journal)
        unwind=observation(self.t+2000)
        a.observe(unwind,unwind["received"])
        row=a.journal[0]
        self.assertEqual((row["status"],row["fills"]),("partial_closed","10|0"))
        # Entry 10 x .38 plus $0.1650. Sale at .35 with fee $0.1593.
        self.assertEqual(row["cash_spent"],D("3.9650"))
        self.assertEqual(row["cash_unwound"],D("3.3407"))
        self.assertEqual(a.cash,D("99.3757"))
        self.assertLess(row["conditional_net"],row["realized_proxy_net"])
        self.assertGreater(a.drawdown,0)

    def test_failed_unwind_halts_sampling_of_capital(self):
        a=self.initialize()
        entry=observation(self.t+1000,changed=[(1,"no",".9","90")])
        a.observe(entry,entry["received"])
        blind=observation(self.t+12000)
        a.observe(blind,blind["received"])
        self.assertEqual(a.journal[0]["status"],"unobserved_unwind")
        self.assertEqual(a.uncertain,1)
        self.assertLess(a.cash,100)
        a.propose(blind["expiry"]+3600000,blind["received"],screen(blind,blind["received"])["nested"]["positive"])
        self.assertFalse(a.pending)

    def test_explicit_missing_depth_and_missing_observation_differ(self):
        a=self.initialize()
        f=observation(self.t+1200,changed=[(0,"yes",None,None),(1,"no",None,None)])
        a.observe(f,f["received"])
        self.assertEqual(a.journal[0]["status"],"no_fill")
        self.assertEqual(a.cash,100)
        b=self.initialize()
        f["complete"]=False
        reserved=b.pending[f["expiry"]]["reserved"]
        b.observe(f,f["received"])
        self.assertEqual(b.journal[0]["status"],"unobserved_entry")
        self.assertIsNone(b.journal[0]["conditional_net"])
        self.assertIsNone(b.journal[0]["cash_spent"])
        self.assertEqual(b.journal[0]["unresolved_entry_reserve"],reserved)
        self.assertEqual(b.cash,D(100)-reserved)

    def test_fee_change_and_invalid_clock_block_entry(self):
        a=self.initialize()
        f=observation(self.t+1000)
        f["series"]["KXBTCD"]["fee_multiplier"]=2
        a.observe(f,f["received"])
        self.assertEqual(a.journal[0]["status"],"unobserved_entry")
        f=observation(self.t)
        for b in f["books"].values():
            b["http"]={"Age":"9"}
        self.assertFalse(screen(f,self.t)["nested"]["positive"])

    def test_income_math_and_sizing(self):
        self.assertEqual(cash_change([(D(".55"),D(".10"))],D(".14"),True,D(".01")),D("-.06"))
        self.assertEqual(cash_change([(D(".35"),D("10"))],D(".07"),False),D("3.3407"))
        tiny=observation(START+100,size=".25")
        self.assertFalse(screen(tiny,START+100)["nested"]["positive"])
        a=Ledger(D(1),Scenario("std",500))
        f=observation(START+500)
        q=screen(f,f["received"])["nested"]["positive"]
        a.propose(f["expiry"],f["received"],q)
        self.assertEqual(a.pending[f["expiry"]]["q"].qty,1)
        self.assertGreaterEqual(a.cash,0)

    def test_rule_and_strike_identity(self):
        f=observation(START+1000)
        self.assertEqual(screen(f,f["received"])["bounding_thresholds_and_range"]["tested"],1)
        next(iter(f["markets"].values()))["rules_secondary"]="different averaging interval"
        self.assertFalse(screen(f,f["received"])["nested"]["positive"])
        self.assertEqual(screen(f,f["received"])["bounding_thresholds_and_range"]["tested"],0)

    def test_mismatched_notional_excludes_route_and_invalidates_pending_entry(self):
        a=self.initialize()
        f=observation(self.t+1000)
        next(iter(f["markets"].values()))["notional_value_dollars"]=".50"
        self.assertFalse(screen(f,f["received"])["nested"]["positive"])
        self.assertEqual(screen(f,f["received"])["bounding_thresholds_and_range"]["tested"],0)
        a.observe(f,f["received"])
        self.assertEqual(a.journal[0]["status"],"unobserved_entry")

    def test_sealed_holdout_and_user_controlled_provenance(self):
        expiry=(HOLDOUT//3600000+1)*3600000
        f=observation(expiry-120000+40,expiry=expiry,mode="scheduled")
        with TemporaryDirectory() as d:
            folder=Path(d)
            self.assertEqual(replay([f],folder,asof=HOLDOUT)["frames"],{})
            self.assertEqual(replay([f],folder,asof=END)["frames"],{"holdout":1})
            with self.assertRaises(ValueError):
                replay([f],folder,fixture=True)
            f["mode"]="synthetic"
            with self.assertRaises(ValueError):
                replay([f],folder,asof=END)
            f["rule_sha256"]="different"
            with self.assertRaises(ValueError):
                replay([f],folder,fixture=True)

    def test_scheduled_label_alone_cannot_admit_nonprotocol_time(self):
        expiry=(START//3600000+1)*3600000
        with TemporaryDirectory() as d:
            for when,end in [(expiry-600000+40,expiry),(expiry-100000+41,expiry),(expiry-100000+40,expiry+1000)]:
                bad=observation(when,expiry=end,mode="scheduled")
                run=replay([bad],Path(d),asof=END)
                self.assertEqual((run["frames"],run["rejected_off_schedule"]),({},1))

    def test_gap_censors_episode_without_multiplying_it(self):
        t=START+10000
        frames=[observation(t),observation(t+15000),observation(t+16000,changed=[(0,"yes",".91","10"),(1,"no",".95","10")])]
        with TemporaryDirectory() as d:
            replay(frames,Path(d),fixture=True)
            with open(Path(d)/"btc_episodes.csv",newline="") as fh:
                rows=[r for r in csv.DictReader(fh) if r["strategy"]=="nested" and r["metric"]=="net"]
            self.assertEqual(len(rows),1)
            self.assertEqual((rows[0]["sightings"],rows[0]["censored"]),("2","True"))
            self.assertEqual(int(rows[0]["observed_close_ms"]),t+16000)

    def test_cluster_sample_size_and_reproducibility(self):
        self.assertEqual(cluster_ci([D(0)]*10),(None,None))
        self.assertEqual(cluster_ci(list(range(9))),(None,None))
        ci=cluster_ci(list(range(10)))
        self.assertEqual(ci,cluster_ci(list(range(10))))
        self.assertLess(ci[0],4.5)
        self.assertGreater(ci[1],4.5)

    def test_interrupted_slot_without_http_response(self):
        f=observation(START+5000)
        failed=dict(f,cycle=f["cycle"]+5000,received=None,sent=None,complete=False,
                    books={},markets={},events={},series={},rule_sha256=None)
        with TemporaryDirectory() as d:
            replay([f,failed],Path(d),fixture=True)
            with open(Path(d)/"btc_attempts.csv",newline="") as file:
                self.assertTrue(all(r["status"]=="unobserved_entry" for r in csv.DictReader(file)))


if __name__=="__main__":
    unittest.main()
