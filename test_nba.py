"""Synthetic cases explicitly separate from live observations."""
import csv
import json
import tempfile
import unittest
from argparse import Namespace
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from feeds import PublicFeed, KA, PM, levels, complement, snapshot, team, digest, compare_quote
from nba import connect, save, export, pairs, replay
from paper import Paper, CASES, match, sweep, fee, fresh

def market(venue,yes="BOS"):
    terms=["synthetic complete contract","fixture://product"]
    return dict(venue=venue,market=venue+"1",event=venue+"E",game="g",yes=yes,no="NYK" if yes=="BOS" else "BOS",
                start=100000,status="active",terms=terms,rule_hash=digest(terms),rate=".07",raw={},volume="10")

def quotes(at,price=".40",size="10",valid=True):
    return dict(sent=at,received=at+1,valid=valid,yes=[[price,size]],no=[[".65","10"]],
                raw={},status="active",age=0,volume=None,exchange=None)

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.ms=(market("PM"),market("K","NYK"))
        self.review=dict(markets=["PM1","K1"],hashes=[m["rule_hash"] for m in self.ms],reviewed_ms=0,
            expires_ms=100000,evidence="synthetic only",abnormal={s:[["1","0"],["0","1"]] for s in CASES})
        self.model=Paper(latency=100)
        self.run_at(100)

    def run_at(self,t,ab=None,kb=None):
        self.model.observe(self.ms,(ab or quotes(t),kb or quotes(t)),t+1,[self.review])

    def test_two_complete_legs_and_realization(self):
        self.run_at(500)
        e=self.model.executions[0]
        self.assertEqual(e["status"],"full")
        self.assertEqual(self.model.metrics()["realized_pnl"],0)
        self.assertEqual(self.model.metrics()["locked"],D("8.338"))
        self.model.settle(("PM1","K1"),[1,0],120000)
        self.assertEqual(e["pnl"],D("1.662"))
        self.assertEqual(self.model.metrics()["locked"],0)

    def test_no_lookahead_or_repeat_fill(self):
        self.assertFalse(self.model.executions)
        self.run_at(199)
        self.assertFalse(self.model.executions)
        self.run_at(250)
        self.run_at(260)
        self.assertEqual(len(self.model.executions),1)

    def test_later_receipt_with_old_exchange_time_cannot_fill(self):
        old=dict(quotes(500),exchange="1970-01-01T00:00:00.150Z")
        self.run_at(500,old,quotes(500))
        self.model.expire(6000)
        self.assertEqual((self.model.executions[0]["pm_qty"],self.model.executions[0]["k_qty"]),(0,10))

    def test_reservation_reduces_affordable_quantity(self):
        model=Paper("8.34",latency=100)
        model.observe(self.ms,[quotes(100)]*2,101,[self.review])
        entry=model.signals[0]
        self.assertEqual((entry["available_qty"],entry["executable_qty"],entry["qty"]),(10,9,9))
        self.assertIn(("PME","KE"),model.pending)

    def test_partial_and_changed_limit(self):
        self.run_at(500,quotes(500,size="2"),quotes(500,price=".43"))
        e=self.model.executions[0]
        self.assertEqual((e["pm_qty"],e["k_qty"],e["unhedged"]),(2,0,2))
        self.model.settle(("PM1","K1"),[0,1],120000)
        self.assertEqual(self.model.failure_loss,D(".83"))
        self.assertEqual(self.model.drawdown,D(".83"))

    def test_outage_ties_up_one_leg(self):
        game=("PME","KE")
        self.model.fill(game,[quotes(300),None],301)
        self.model.expire(6000)
        self.assertEqual(self.model.executions[0]["status"],"partial")
        self.assertGreater(self.model.metrics()["locked"],0)
        self.model.mark(6000,{})
        self.assertGreater(self.model.metrics()["max_marked_drawdown"],0)

    def test_live_follow_and_batch_replay_agree(self):
        db=connect(":memory:")
        live=Paper(latency=100)
        last=-1
        for t in (100,200,500,700):
            with db:
                for m in self.ms:
                    save(db,t,m,quotes(t))
            last=replay(db,[live],[self.review],last)
        offline=Paper(latency=100)
        replay(db,[offline],[self.review])
        self.assertEqual(live.metrics(),offline.metrics())
        self.assertEqual(live.executions,offline.executions)
        db.close()

    def test_both_legs_failed(self):
        self.model.expire(5000)
        self.assertEqual(self.model.executions[0]["status"],"failed")
        self.assertEqual(self.model.metrics()["locked"],0)

    def test_clock_filters(self):
        self.assertFalse(fresh(quotes(100),4000))
        self.assertFalse(fresh(quotes(500),100))
        self.assertFalse(fresh(quotes(100,valid=False),101))

    def test_unproved_rules_never_execute(self):
        model=Paper()
        model.observe(self.ms,[quotes(100)]*2,101,[])
        self.assertEqual(len(model.signals),1)
        self.assertFalse(model.pending)
        self.assertLess(model.signals[0]["net"],0)

    def test_independent_fair_prices_override_review(self):
        a,b=self.ms
        b=dict(b,terms=["settles to the last fair price"])
        self.assertIn("independent",match(a,b,[self.review],600)[0])

    def test_changed_hash_future_review_and_wrong_start(self):
        a,b=self.ms
        for r in [dict(self.review,hashes=["x","y"]),dict(self.review,reviewed_ms=1100),dict(self.review,expires_ms=9)]:
            self.assertIsNone(match(a,b,[r],1000)[1])
        self.assertIsNone(match(a,dict(b,start=5),[self.review],1000)[1])

    def test_adverse_joint_payout_blocks(self):
        self.review["abnormal"]["void"]=[["0","0"]]
        model=Paper()
        model.observe(self.ms,[quotes(100)]*2,101,[self.review])
        self.assertFalse(model.pending)
        self.assertEqual(model.signals[0]["payout"]["void_0"],0)

    def test_insufficient_cash_and_unknown_fees(self):
        model=Paper(".10")
        model.observe(self.ms,[quotes(100)]*2,101,[self.review])
        self.assertFalse(model.pending)
        model.observe((self.ms[0],dict(self.ms[1],rate=None)),[quotes(110)]*2,111,[self.review])
        self.assertFalse(model.pending)

    def test_duplicate_game_rejection_and_orientation(self):
        a,b=self.ms
        self.assertEqual(list(pairs([a,a,b])),[])
        self.assertEqual(list(pairs([a,dict(b,no="LAL")])),[])
        self.assertEqual(self.model.pending[("PME","KE")]["sides"],("yes","yes"))
        a,b=market("PM"),market("K")
        model=Paper()
        kb=quotes(100); kb["no"]=[[".40","10"]]
        model.observe((a,b),[quotes(100),kb],101,[])
        self.assertEqual(model.signals[0]["k_side"],"no")

    def test_multi_level_arithmetic_independent(self):
        qty,cost,fills=sweep([[".31","1.25"],[".35","5"]],3)
        oracle=Fraction(31,100)*Fraction(5,4)+Fraction(35,100)*Fraction(7,4)
        self.assertEqual(Fraction(cost),oracle)
        self.assertEqual(qty,3)
        self.assertEqual(fee("PM",[(D(".5"),D(1))],D(".1"),D(1)),D(".02"))
        self.assertEqual(fee("K",[(D(".3"),D(1))],D(".07"),D(1)),D(".0147"))

    def test_database_export_replay_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            db=connect(Path(d)/"test.sqlite")
            for t in (100,500):
                for m in self.ms:
                    for _ in range(2):
                        save(db,t,m,quotes(t))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM books").fetchone()[0],4)
            db.commit()
            rp=Path(d)/"review.json"
            rp.write_text(json.dumps([self.review]))
            export(db,Namespace(out=d,reviews=str(rp),capital="100",latency=100,quantity=10,grid=True))
            with (Path(d)/"executions.csv").open() as f:
                self.assertEqual(list(csv.DictReader(f))[0]["status"],"full")
            with (Path(d)/"metrics.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))),8)
            db.close()

class FeedTests(unittest.TestCase):
    def test_stream_sequence_and_level_removal(self):
        from streamfeed import KalshiBook
        book=KalshiBook()
        frame={"type":"orderbook_snapshot","sid":3,"seq":2,"msg":{"market_ticker":"K1",
                 "yes_dollars_fp":[[".38","5"]],"no_dollars_fp":[[".55","2"]]}}
        self.assertEqual(book.update(frame)[1],[["0.45","2"]])
        delta={"type":"orderbook_delta","sid":3,"seq":3,"msg":{"market_ticker":"K1","side":"no",
               "price_dollars":".55","delta_fp":"-2","ts":"2026-11-29T00:00:00Z"}}
        self.assertEqual(book.update(delta)[1],[])
        with self.assertRaisesRegex(ValueError,"sequence gap"):
            book.update(dict(delta,seq=5))

    def test_stream_gap_clears_opposing_quote(self):
        from feeds import packed
        from streamfeed import stream_tape
        db=connect(":memory:")
        for v,t in [("PM",100),("K",200)]:
            m=market(v)
            save(db,t,m,quotes(t))
            db.execute("INSERT INTO stream_events(venue,ref,received,body) VALUES(?,?,?,?)",(v,digest(m),t+1,packed(quotes(t))))
        db.execute("INSERT INTO stream_events(venue,received) VALUES('PM',300)")
        db.execute("INSERT INTO stream_events(venue,ref,received,body) VALUES('K',?,?,?)",(digest(market("K")),401,packed(quotes(400))))
        self.assertEqual([len(rows) for _,rows in stream_tape(db)],[1,2,1])
        db.close()

    def test_decimal_depth_validation(self):
        self.assertEqual(complement([[".69","1.25"]]),[["0.31","1.25"]])
        for bad in [[["nan","1"]],[[".5","0"]],[[".3","5"],[".30","5"]]]:
            with self.assertRaises(ValueError): levels(bad)

    def test_kalshi_fixture(self):
        class Feed:
            def get(self,*args,**kwargs):
                return {"orderbook_fp":{"no_dollars":[[".60","2"]],"yes_dollars":[[".29","1"]]}},100,101,0
        b=snapshot(Feed(),market("K"))
        self.assertEqual(b["yes"],[["0.40","2"]])
        self.assertEqual(b["no"],[["0.71","1"]])
        self.assertIsNone(b["exchange"])

    def test_bad_book_rejection(self):
        class Feed:
            def get(self,*args,**kwargs): return {"marketData":{"marketSlug":"wrong"}},100,101,0
        with self.assertRaises(ValueError): snapshot(Feed(),market("PM"))
        self.assertEqual(team("GS"),"GSW")
        with self.assertRaises(ValueError): team("LA")

    def test_retry_after_rate_limit(self):
        class Body:
            headers={}
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self): return b'{"ok":true}'
        with patch("feeds.urlopen",side_effect=[HTTPError("url",429,"slow",{"Retry-After":"2"},None),Body()]),patch("feeds.time.sleep") as sleep:
            self.assertTrue(PublicFeed(KA).get("/markets")[0]["ok"])
            self.assertGreater(sleep.call_args[0][0],1.9)

if __name__=="__main__": unittest.main()
