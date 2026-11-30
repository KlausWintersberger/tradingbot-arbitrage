import csv
from decimal import Decimal
import io
from itertools import combinations
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from etf_study import SECTORS
from lot_capacity import allocate, read_navs, screen


ROOT = Path(__file__).parent


class LotCapacityTests(unittest.TestCase):
    def test_fee_cannot_be_spent_twice(self):
        prices = {s: Decimal("10") for s in "abc"}
        self.assertEqual(allocate(30, tuple("abc"), prices, Decimal(1)), ([1, 1, 1], 0))
        self.assertEqual(allocate(30, tuple("abc"), prices, Decimal("1.0005")), ([0, 0, 0], 30))
        counts, cash = allocate(31, tuple("abc"), prices, Decimal("1.0005"))
        self.assertEqual((counts, cash), ([1, 1, 1], Decimal("0.985")))

    def test_nominal_panel_and_combinatorial_identity(self):
        annual = list(read_navs(ROOT / "sector_annual_nav.csv"))
        self.assertEqual([end.year for end, _ in annual], list(range(2015, 2026)))
        self.assertEqual(annual[-1][1]["XLK"], Decimal("282.03"))
        for _, navs in annual:
            for balance in (100, 500, 1000):
                eligible = [s for s in SECTORS if navs[s] * Decimal("3.0015") <= balance]
                count = sum(all(allocate(balance, legs, navs, Decimal("1.0005"))[0])
                            for legs in combinations(SECTORS, 3))
                self.assertEqual(count, len(list(combinations(eligible, 3))))

    def test_reproduce_published_signals_from_frozen_source(self):
        with tempfile.TemporaryDirectory() as tmp, ZipFile(ROOT / "etf-source.zip") as src:
            file = Path(tmp) / "returns.csv"
            name, = [n for n in src.namelist() if Path(n).name == "etf_monthly.csv"]
            file.write_bytes(src.read(name))
            rows = list(screen(ROOT / "sector_annual_nav.csv", file, Decimal(5)))
        self.assertEqual(len(rows), 55)
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        self.assertEqual(buffer.getvalue(), (ROOT / "sector_lot_capacity.csv").read_text())
        september = [r for r in rows if r["usd"] == 500 and r["eventual_rank"]]
        self.assertEqual(len(september), 6)
        self.assertTrue(all(r["causal_rank_status"] == "late_disclosure" for r in september))
        self.assertEqual(september[-1]["eventual_shares"], "3/0/0")
        self.assertEqual(september[-1]["min_equal_budget_usd"], Decimal("846.52"))
