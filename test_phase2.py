"""Phase 2 regression tests with entirely synthetic quotes and markets."""
import csv
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from compare_feeds import compare
from feeds import digest, kalshi_rate, packed, pm_api_fee, stamp
from nba import connect, persist_batch, replay, save, tape
from paper import CASES, Paper, fresh, match
from streamfeed import KalshiBook
from study import study, distribution
from telemetry import Resources
from test_nba import market, quotes


class Phase2(unittest.TestCase):
    def setUp(self):
        self.pm=market("PM")
        self.k=market("K","NYK")
        self.ms=(self.pm,self.k)
        self.review=dict(markets=[m["market"] for m in self.ms],hashes=[m["rule_hash"] for m in self.ms],
                         reviewed_ms=0,expires_ms=100000,evidence="unit test",
                         abnormal={c:[[1,0],[0,1]] for c in CASES})

    def test_fee_override_and_unsupported_schedule(self):
        series=dict(fee_type="quadratic",fee_multiplier=1)
        self.assertEqual(D(kalshi_rate(series,{"fee_multiplier_override":0})),0)
        self.assertEqual(D(kalshi_rate(series,{"fee_multiplier_override":"1.5"})),D(".105"))
        self.assertIsNone(kalshi_rate(series,{"fee_type_override":"flat"}))
        self.assertIsNone(kalshi_rate(series,None))

    def test_published_pm_fee_window_uses_eastern_midnight(self):
        start=stamp("2026-11-21T05:01:00Z")
        end=stamp("2027-01-01T05:00:00Z")
        self.assertEqual([pm_api_fee(t) for t in (start-1,start,end-1,end)],[None,"0.0695","0.0695",None])

    def test_transport_comparison_excludes_future_frames_boundaries_and_inflight(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        for t in (100,200,300,400,500,5000):
            save(db,t,self.pm,quotes(t))
        for t,source,price,size in ((150,True,".4","10.0"),(301,True,".4","9"),(350,False,"0","0"),
                                    (450,True,".40","8")):
            b=dict(quotes(t,price,size),received=t,exchange="1970-01-01T00:00:00.150Z")
            db.execute("INSERT INTO stream_events(venue,ref,received,body) VALUES(?,?,?,?)",
                       ("PM",digest(self.pm) if source else None,t,packed(b) if source else None))
        rows=list(compare(db))
        self.assertEqual([r["comparison"] for r in rows],
                         ["no stream coverage","comparable","frame during request or same millisecond",
                          "no stream coverage","comparable","stale or unverified stream"])
        self.assertTrue(rows[1]["full_depth_agrees"])
        self.assertTrue(rows[4]["best_prices_agree"])
        self.assertFalse(rows[4]["full_depth_agrees"])

    def test_product_terms_still_rejected_if_listing_omits_clause(self):
        pm=dict(self.pm,terms=["overtime included","https://www.polymarketexchange.com/files/product-terms/AEC.pdf"])
        self.assertIsNone(match(pm,self.k,[self.review],101)[1])
        self.assertIn("discretionary",match(pm,self.k,[self.review],101)[0])

    def test_past_source_timestamp_and_unstamped_public_kalshi(self):
        self.assertFalse(fresh(dict(quotes(3000),exchange="1970-01-01T00:00:00Z"),3001))
        self.assertFalse(fresh(dict(quotes(100),raw={"orderbook_fp":{}}),101))

    def test_delta_uses_record_time_not_network_queue_time(self):
        decoder=KalshiBook()
        frame={"type":"orderbook_snapshot","seq":1,"sid":3,"sending_ts_ms":12345,
               "msg":{"market_ticker":"K1","yes_dollars_fp":[],"no_dollars_fp":[]}}
        self.assertIsNone(decoder.update(frame)[3])
        frame.update(type="orderbook_delta",seq=2,msg=dict(market_ticker="K1",side="yes",price_dollars=".4",delta_fp="2",ts_ms=1000,ts="wrong"))
        self.assertTrue(decoder.update(frame)[3].startswith("1970-01-01T00:00:01"))

    def test_half_depth_and_rejected_leg_settlement(self):
        model=Paper(latency=200,depth_factor=".5",drop_leg="K")
        model.observe(self.ms,[quotes(100)]*2,101,[self.review])
        model.observe(self.ms,[quotes(400)]*2,401,[self.review])
        row=model.executions[0]
        self.assertEqual((row["pm_qty"],row["k_qty"],row["unhedged"]),(5,0,5))
        model.mark(402,{})
        self.assertGreater(model.metrics()["peak_open_cost"],2)
        model.settle(("PM1","K1"),[0,1],120000)
        self.assertEqual(row["pnl"],-row["pm_cost"]-row["pm_fee"])
        self.assertEqual(model.metrics()["incomplete_rate"],1)

    def test_invalid_first_post_latency_quote_cannot_fill_later(self):
        model=Paper(latency=100)
        model.observe(self.ms,[quotes(100)]*2,101,[self.review])
        model.observe(self.ms,[quotes(300,valid=False),quotes(300)],301,[self.review])
        model.observe(self.ms,[quotes(350)]*2,351,[self.review])
        self.assertEqual((model.executions[0]["pm_qty"],model.executions[0]["k_qty"]),(0,10))

    def test_unpublished_batch_and_late_release(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        with patch("nba.clock",return_value=9000):
            persist_batch(db,90,80,[(m,quotes(100)) for m in self.ms],Resources())
        model=Paper()
        replay(db,[model],[self.review])
        self.assertEqual(len(model.signals),0)
        db.execute("UPDATE batches SET ready=NULL")
        self.assertFalse(list(tape(db)))

    def test_later_independent_check_cannot_move_paper_decision_time(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        rows=[(m,dict(quotes(100),quote_check={"received":9000,"match":True})) for m in self.ms]
        with patch("nba.clock",return_value=150):
            persist_batch(db,90,80,rows,Resources())
        model=Paper()
        replay(db,[model],[self.review])
        self.assertEqual(model.signals[0]["first_ms"],150)

    def test_unique_game_gap_across_mirrors_outage_and_reopening(self):
        db=connect(":memory:")
        self.addCleanup(db.close)
        other=dict(market("K"),market="K2")
        for t,cheap in ((100,True),(5000,True),(6000,False),(7000,True)):
            for m in (self.pm,self.k,other):
                b=quotes(t,price=".4" if cheap else ".65")
                if m is other:
                    b["yes"]=[[".7","10"]]
                    b["no"]=[[".4" if cheap else ".65","10"]]
                save(db,t,m,b)
        with tempfile.TemporaryDirectory() as folder:
            summary=study(db,folder)
            self.assertEqual((summary["distinct_games"],summary["distinct_pairs"],summary["gap_runs"]),(1,2,2))
            with (Path(folder)/"gap_runs.csv").open() as f:
                runs=list(csv.DictReader(f))
            self.assertEqual((runs[0]["sightings"],runs[0]["closed"]),("2","True"))

    def test_empirical_quantiles_have_explicit_empty_denominator(self):
        self.assertIsNone(distribution([])["p95"])
        self.assertEqual(distribution([0,100])["p99"],99)
