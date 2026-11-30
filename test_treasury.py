import gzip
import hashlib
import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from treasury import Auction, collect_rows, simulate
from treasury_fetch import LEGACY


def dt(value):
    return date.fromisoformat("2025-"+value)


class TreasuryCashTests(unittest.TestCase):
    def test_units_set_before_auction_and_interest_after_maturity(self):
        bills=[Auction("test1",dt("01-02"),dt("01-07"),dt("02-04"),D("99.123456")),
               Auction("test2",dt("01-30"),dt("02-04"),dt("03-04"),D("99.00")),
               Auction("test3",dt("02-04"),dt("02-06"),dt("03-06"),D("99.00")),
               Auction("test4",dt("02-06"),dt("02-11"),dt("03-11"),D("99.25"))]
        result, ledger=simulate(bills,dt("01-01"),dt("03-11"),500)
        self.assertEqual([p["cusip"] for p in ledger],["test1","test4"])
        self.assertEqual(ledger[0]["face"],D(500))
        self.assertEqual(ledger[0]["purchase_debit"],D("495.62"))
        self.assertEqual(result["end_cash"],D("508.13"))
        self.assertEqual(result["max_cost_basis_drawdown"],0)
        self.assertTrue(0<result["invested_fraction"]<1)

    def test_minimum_fee_and_no_quantity_lookahead(self):
        bill=Auction("test",dt("01-02"),dt("01-07"),dt("02-04"),D("98"))
        r,_=simulate([bill],dt("01-01"),dt("02-04"),100,D(1))
        self.assertEqual((r["purchases"], r["end_cash"]),(0,100))
        r,_=simulate([bill],dt("01-01"),dt("02-04"),199)
        self.assertEqual(r["net"],D(2))

    def test_unmatured_excluded_tax_sensitivity(self):
        bill=Auction("test",dt("01-02"),dt("01-07"),dt("02-04"),D("99.1"))
        early,_=simulate([bill],dt("01-01"),dt("02-03"),100)
        full,_=simulate([bill],dt("01-01"),dt("02-04"),100,tax=D(".24"))
        self.assertEqual(early["net"],0)
        self.assertEqual(full["net"],D(".68"))

    def test_provenance_and_conflicting_releases(self):
        row=dict(security_type="Bill",security_term="4-Week",cash_management_bill_cmb="No",
                 auction_date="2025-01-02",issue_date="2025-01-07",maturity_date="2025-02-04",
                 cusip="TEST",record_date="2025-01-02",high_price="99.65",high_discnt_rate="4.50")
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def fixture(rows):
                raw=json.dumps(dict(data=rows)).encode()
                (folder/"test.json.gz").write_bytes(gzip.compress(raw))
                meta=dict(file="test.json.gz",sha256_raw=hashlib.sha256(raw).hexdigest(),rows=len(rows),endpoint=LEGACY)
                (folder/"source.json").write_text(json.dumps(dict(pages=[meta])))
            fixture([row,row])
            self.assertEqual(len(collect_rows(folder)[1]),1)
            # A separately labelled four-week regular bill with a 25-day actual term is valid.
            shortened=dict(row,issue_date="2025-01-10",high_price="99.687500")
            fixture([shortened])
            self.assertEqual((collect_rows(folder)[1][0].maturity-collect_rows(folder)[1][0].issue).days,25)
            fixture([dict(shortened,maturity_date="2025-01-08")])
            with self.assertRaisesRegex(ValueError,"Unexpected bill"): collect_rows(folder)
            fixture([dict(shortened,high_price="99.75")])
            with self.assertRaisesRegex(ValueError,"discount rate"): collect_rows(folder)
            fixture([row,dict(row,high_price="99.50")])
            with self.assertRaises(ValueError): collect_rows(folder)
            (folder/"test.json.gz").write_bytes(gzip.compress(b"{}"))
            with self.assertRaisesRegex(ValueError,"checksum"): collect_rows(folder)
