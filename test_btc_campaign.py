"""No-network campaign tests and explicitly synthetic end-to-end commissioning fixture."""
import argparse
from contextlib import closing
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from decimal import Decimal as D

import btc_campaign as b

EXPIRY = b.stamp("2026-11-30T01:00:00Z")
FIRST = EXPIRY-b.WINDOW
PREFIX = "If the simple average of the sixty seconds of CF Benchmarks' Bitcoin Real-Time Index (BRTI) before 8 PM EST"
SUFFIX = " at 8 PM EST on Nov 29, 2026, then the market resolves to Yes."


def example_markets(count=10):
    series,events={},{}
    for family in b.FAMILIES:
        is_range=family=="KXBTC"
        name=family+"-26NOV2920"
        series[family]=dict(ticker=family,fee_type="quadratic",fee_multiplier=1,contract_terms_url=b.RULE_URL)
        event=dict(event_ticker=name,series_ticker=family,strike_date="2026-11-30T01:00:00Z",
                   product_metadata={"cadence":"hourly"},collateral_return_type="MECNET" if is_range else "DIRECNET",
                   mutually_exclusive=is_range,settlement_sources=[dict(name="CF Benchmarks",url="https://www.cfbenchmarks.com/data/indices/BRTI")],
                   markets=[])
        for i in range(count+int(not is_range)):
            lo=60_000+i*100
            t=name+("-B"+str(lo+50) if is_range else "-T"+str(D(lo)-D(".01")))
            condition=f"between {lo}-{D(lo)+D('99.99')}" if is_range else f"above {D(lo)-D('.01')}"
            m=dict(ticker=t,event_ticker=name,status="active",market_type="binary",notional_value_dollars="1.0000",
                   close_time="2026-11-30T01:00:00Z",expected_expiration_time="2026-11-30T01:05:00Z",
                   strike_type="between" if is_range else "greater",rules_primary=PREFIX+" is "+condition+SUFFIX,
                   rules_secondary="Fixture only. Common final-minute BRTI mean.",floor_strike=lo if is_range else str(D(lo)-D(".01")),
                   volume_fp=str(100-i),title="Synthetic listing",yes_sub_title="Synthetic listing")
            if is_range:
                m["cap_strike"]=str(D(lo)+D("99.99"))
            event["markets"].append(m)
        events[family]=[event]
    return series,events


class FixtureFeed:
    """Deterministic surrogate transport. No URLs are opened. Payloads are constructed here."""
    def __init__(self, con):
        self.con=con
        self.series,self.events=example_markets()
        self.partial=False
        self.age="0"

    def get(self, cycle, kind, url, deadline):
        params=parse_qs(urlsplit(url).query)
        if kind=="terms":
            # Return the mocked, reviewed-template identity; the exchange PDF is not copied.
            return b.RULE_HASH,None
        if kind=="series":
            data={"series":self.series[url.rsplit("/",1)[1]]}
        elif kind=="events":
            data={"events":self.events[params["series_ticker"][0]],"cursor":""}
        else:
            rows=[]
            for t in params["tickers"]:
                if "-T" in t:
                    floor=D(t.split("-T")[1])+D(".01")
                    fair=D(".90")-(floor-D(60_000))/100*D(".05")
                else:
                    fair=D(".05")
                    if t.endswith("B60350") and 2 <= (cycle-FIRST)//b.SLOT <= 8:
                        fair=D(".25")
                book=dict(yes_dollars=[[str(fair-D(".01")),"20.00"]],
                          no_dollars=[[str(1-fair-D(".01")),"20.00"]])
                rows.append(dict(ticker=t,orderbook_fp=book))
            data={"orderbooks":rows[:-1] if self.partial else rows}
        with self.con:
            body=b.packed(data).encode()
            key=b.store_bytes(self.con,body)
            req=self.con.execute("INSERT INTO requests(cycle,kind,url,sent,received,http,hash,error) VALUES(?,?,?,?,?,?,?,'')",
                (cycle,kind,"synthetic://fixture/"+kind,cycle+100,cycle+102,b.packed({"status":200,"Age":self.age,"rtt_ms":2}),key)).lastrowid
        return data,req


def create_fixture(path):
    if path.exists():
        raise ValueError("Choose an unused fixture path")
    with closing(b.open_db(path,24,dataset="synthetic")) as con:
        feed=FixtureFeed(con)
        for idx in range(14):
            slot=FIRST+idx*b.SLOT
            with patch.object(b,"clock",return_value=slot):
                b.capture(con,feed,slot,EXPIRY,"synthetic",EXPIRY)
    return b.status(path)


class BtcCampaignTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"private.sqlite"

    def test_select_uses_exact_expiry_and_cadence_and_frozen_members(self):
        series,events=example_markets()
        for family in b.FAMILIES:
            unrelated=deepcopy(events[family][0])
            unrelated["product_metadata"]["cadence"]="weekly"
            events[family].append(unrelated)
        cat=b.select_markets(series,events,EXPIRY)
        self.assertEqual(len(cat["markets"]),17)
        self.assertIn("KXBTC-26NOV2920-B60050",cat["markets"])
        self.assertNotIn("KXBTC-26NOV2920-B60850",cat["markets"])
        events["KXBTC"][0]["markets"][-1]["volume_fp"]="1000"
        self.assertNotEqual(set(cat["markets"]),set(b.select_markets(series,events,EXPIRY)["markets"]))
        self.assertEqual(set(cat["markets"]),set(b.select_markets(series,events,EXPIRY,cat["markets"])["markets"]))
        events["KXBTC"][0]["markets"][0]["status"]="closed"
        with self.assertRaises(ValueError):
            b.select_markets(series,events,EXPIRY,cat["markets"])
        with self.assertRaises(ValueError):
            b.select_markets(series,events,EXPIRY+b.HOUR)
        with self.assertRaisesRegex(ValueError,"Fewer than eight"):
            b.select_markets(*example_markets(count=7),EXPIRY)

    def test_resumable_slots_raw_bytes_and_failure_gaps(self):
        mode="synthetic"
        with closing(b.open_db(self.path,24,dataset=mode)) as con:
            feed=FixtureFeed(con)
            with patch.object(b,"clock",return_value=FIRST):
                b.capture(con,feed,FIRST,EXPIRY,mode,EXPIRY)
                b.capture(con,feed,FIRST,EXPIRY,mode,EXPIRY)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM requests WHERE kind='batch'").fetchone()[0],1)
        with closing(b.open_db(self.path,24,dataset=mode)) as con:
            feed=FixtureFeed(con)
            feed.partial=True
            with patch.object(b,"clock",return_value=FIRST+b.SLOT):
                b.capture(con,feed,FIRST+b.SLOT,EXPIRY,mode,EXPIRY)
            feed.partial=False
            feed.age="2"
            with patch.object(b,"clock",return_value=FIRST+2*b.SLOT):
                b.capture(con,feed,FIRST+2*b.SLOT,EXPIRY,mode,EXPIRY)
            for (key,) in con.execute("SELECT hash FROM payloads"):
                self.assertEqual(hashlib.sha256(b.read_bytes(con,key)).hexdigest(),key)
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        frames=list(b.iter_frames(self.path))
        self.assertEqual([f["complete"] for f in frames],[True,False,False])
        self.assertEqual(len(frames[0]["books"]),17)
        self.assertEqual(frames[1]["books"],{})
        t="KXBTCD-26NOV2920-T59999.99"
        self.assertEqual([tuple(map(D,level)) for level in frames[0]["books"][t]["yes"]],[(D(".91"),D(20))])
        self.assertEqual(b.status(self.path)["by_mode"][0]["expiries"],1)
        self.assertIn("Cached",frames[2]["reason"])
        with patch.object(b,"RULE_HASH","later-software-revision"):
            self.assertEqual(next(b.iter_frames(self.path))["rule_sha256"],frames[0]["rule_sha256"])

    def test_fee_change_rejects_catalog_after_refresh(self):
        with closing(b.open_db(self.path,24,dataset="synthetic")) as con:
            feed=FixtureFeed(con)
            with patch.object(b,"clock",return_value=FIRST):
                b.capture(con,feed,FIRST,EXPIRY,"synthetic",EXPIRY)
            feed.series["KXBTC"]["fee_multiplier"]=2
            with patch.object(b,"clock",return_value=FIRST+100000):
                b.capture(con,feed,FIRST+100000,EXPIRY,"synthetic",EXPIRY)
        self.assertIn("changed",list(b.iter_frames(self.path))[-1]["reason"])

    def test_private_access_guard_and_separate_database(self):
        with self.assertRaises(ValueError):
            b.collect(self.path,1,True,8)
        self.assertFalse(self.path.exists())
        with closing(sqlite3.connect(self.path)) as con:
            con.execute("CREATE TABLE unrelated(id INTEGER)")
        with self.assertRaises(ValueError):
            b.open_db(self.path,24)
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute("SELECT name FROM sqlite_master").fetchall(),[("unrelated",)])

    def test_fixture_provenance_and_complete_counts(self):
        info=create_fixture(self.path)
        self.assertEqual(info["dataset"],"synthetic")
        self.assertEqual(info["by_mode"],[dict(mode="synthetic",attempted=14,complete=14,expiries=1)])
        with self.assertRaises(ValueError):
            b.open_db(self.path,24)
        with self.assertRaises(ValueError):
            create_fixture(self.path)

    def test_stop_file_and_end_never_extend_horizon(self):
        flag=Path(self.temp.name)/"stop"
        flag.touch()
        with patch.object(b,"clock",return_value=FIRST), patch.object(b,"urlopen",side_effect=AssertionError):
            self.assertEqual(b.collect(self.path,1,False,8,True,flag)["by_mode"],[])
        with patch.object(b,"clock",return_value=b.END+1), patch.object(b,"urlopen",side_effect=AssertionError):
            info=b.collect(self.path,None,True,8,True)
            self.assertEqual(info["by_mode"],[])
            self.assertEqual(info["elapsed_scheduled_coverage"]["ended_windows"],168)
            self.assertEqual(info["elapsed_scheduled_coverage"]["missed_or_incomplete_due_slots"],168*96)

    def test_rate_limit_wait_survives_restart(self):
        with closing(b.open_db(self.path,24,dataset="synthetic")) as con:
            with patch.object(b,"clock",return_value=FIRST), patch.object(b,"urlopen",
                side_effect=b.HTTPError("https://example.invalid",429,"slow",{"Retry-After":"120"},None)):
                with self.assertRaises(OSError):
                    b.Transport(con).get(FIRST,"batch","https://example.invalid",EXPIRY)
                transport=b.Transport(con)
                self.assertEqual(transport.next_ms,FIRST+120000)
                with self.assertRaisesRegex(OSError,"backoff"):
                    transport.get(FIRST,"batch","https://example.invalid",EXPIRY)
            self.assertEqual(con.execute("SELECT count(*) FROM requests").fetchone()[0],1)


if __name__=="__main__":
    if "--fixture" in sys.argv:
        p=argparse.ArgumentParser()
        p.add_argument("--fixture",type=Path,required=True)
        print(json.dumps(create_fixture(p.parse_args().fixture)))
    else:
        unittest.main()
