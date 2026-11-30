"""Independent accounting, causality, data integrity and bootstrap checks."""
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from history_models import Bar,block_ci,simulate,target,transact
from history_research import RELEASE_FILES,aggregate,epoch,package


class HistoricalResearchTests(unittest.TestCase):
    def test_archive_is_deterministic_and_allowlisted(self):
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            with self.assertRaises(FileNotFoundError):
                package(folder,folder/"incomplete.zip")
            self.assertFalse((folder/"incomplete.zip").exists())
            for name in RELEASE_FILES:
                (folder/name).write_bytes(name.encode())
            (folder/"extra.tmp").write_bytes(b"ignore")
            package(folder,folder/"first.zip")
            package(folder,folder/"second.zip")
            self.assertEqual((folder/"first.zip").read_bytes(),(folder/"second.zip").read_bytes())
            with ZipFile(folder/"first.zip") as z:
                self.assertEqual(z.namelist(),sorted(RELEASE_FILES))
            with self.assertRaises(FileExistsError):
                package(folder,folder/"first.zip")

    def test_weekly_signal_uses_saturday_not_sunday_or_monday(self):
        monday=date(2025,1,6)
        bars=[Bar(monday+timedelta(days=i-100),D("20"),D("20"),D(5)) for i in range(101)]
        bars[98]=Bar(bars[98].day,D(20),D(19),D(1))
        self.assertFalse(target(bars,100,"trend90"))
        self.assertTrue(target(bars,100,"reversal7"))
        for i in (99,100):
            bars[i]=Bar(bars[i].day,D(100000),D(100000),D(1))
        self.assertFalse(target(bars,100,"trend90"))
        self.assertTrue(target(bars,100,"reversal7"))

    def test_passive_roundtrip_charges_both_sides(self):
        d=date(2025,1,1)
        bars=[Bar(d+timedelta(days=i),D(p),D(p),D(10000)) for i,p in enumerate(("100","120","150"))]
        m,marks,trades=simulate(bars,0,2,"passive_btc",1000,60,10)
        expected=1000*(150/100)*(.999/1.001)*(.994/1.006)
        self.assertAlmostEqual(m["final_usd"],expected,places=5)
        self.assertEqual([t["side"] for t in trades],["buy","sell"])
        self.assertEqual(len(marks),3)
        self.assertEqual(m["mean_holding_days"],2)
        self.assertEqual(m["terminal_unsold_btc"],0)
        self.assertLess(trades[0]["qty"],D(10))

    def test_negative_signal_flat_and_no_subminimum_order(self):
        bar=Bar(date(2025,1,1),D(100),D(100),D(1))
        qty,cash,trade=transact(bar,True,D(0),D(".8"),60,10)
        self.assertEqual((qty,cash,trade),(D(0),D(".8"),None))
        stable,marks,trades=simulate([bar]*3,0,2,"cash",100,0,0)
        self.assertEqual(marks,[100,100,100])
        self.assertEqual(stable["max_drawdown"],0)
        self.assertEqual(trades,[])

    def test_exact_circular_block_bootstrap_constant_differential(self):
        ci=block_ci([.001]*671, reps=200)
        for key in ("lower95","upper95","family_lower","family_upper","mean_annual_log_excess"):
            self.assertAlmostEqual(ci[key],.36525)

    def test_ohlc_aggregation_ignores_synthetic_minutes(self):
        d=date(2017,1,1)
        start=epoch(d)
        empty=("1","1","1","1","0")
        rows=[(start+60*i,empty) for i in range(1440)]
        rows[5]=(rows[5][0],("2","4","1","3","2"))
        rows[7]=(rows[7][0],("3","5","2","4","4"))
        daily=aggregate([rows[:6],rows[5:]],d,d)[0]
        self.assertEqual((daily["open"],daily["high"],daily["close"],daily["volume_btc"]),("2",5.,"4",6.))
        self.assertEqual(daily["first_print_minute_utc"],start+300)
        self.assertEqual(daily["last_print_minute_utc"],start+420)
        with self.assertRaises(ValueError):
            aggregate([rows[:5],rows[6:]],d,d)
        with self.assertRaises(ValueError):
            aggregate([rows[:6],[(rows[5][0],("2","5","1","3","2"))]+rows[6:]],d,d)
