import csv
from decimal import Decimal
from pathlib import Path
import unittest
from zipfile import ZipFile

from etf_study import serial
from qual_analysis import first_returns, hold, segments
from qual_fund import CLASS, return_rows


ROOT = Path(__file__).parent


class QualityFundTests(unittest.TestCase):
    def test_original_dates_class_and_percentage(self):
        sample = ('abc', '23-DEC-2025', '31-OCT-2025', 'NPORT-P', CLASS, '2.57', '3.22', '.88')
        rows = list(return_rows(sample))
        self.assertEqual([r['month'] for r in rows], [202508, 202509, 202510])
        self.assertEqual(Decimal(rows[0]['total_return']), Decimal('.0257'))
        with self.assertRaises(ValueError):
            list(return_rows(sample[:4] + ('wrong class',) + sample[5:]))

    def test_amendment_and_same_date_conflict(self):
        original = {'ticker':'QUAL','class_id':CLASS,'month':202001,'total_return':'.01','available_date':'2020-03-13'}
        later = dict(original,total_return='.03',available_date='2020-04-01')
        self.assertEqual(first_returns([later,original], 'QUAL')[serial(202001)], Decimal('.01'))
        with self.assertRaises(ValueError):
            first_returns([original,dict(later,available_date='2020-03-13')], 'QUAL')

    def test_costs_and_no_stitching(self):
        a, c = serial(202001), serial(202003)
        self.assertEqual(segments({a,c}, 202001, 202012), [[a],[c]])
        values = {a: Decimal('.10')}
        rows = hold([a],values,{a:.1},50)
        self.assertAlmostEqual(rows[0][1], 1.1 * .995 / 1.005)
        self.assertEqual(hold([a],values,{a:.1},50,True)[0][1], 1.1)

    def test_published_evidence_and_original_filing(self):
        with (ROOT / 'qual_vintages.csv').open(newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual((len(rows),len(first_returns(rows,'QUAL'))),(87,84))
        direct = {r['month']:Decimal(r['total_return']) for r in rows if r['accession']=='0001004726-25-003167'}
        self.assertEqual(direct, {'202508':Decimal('.0257'),'202509':Decimal('.0322'),'202510':Decimal('.0088')})
        with ZipFile(ROOT/'qual-results.zip') as archive:
            checks = list(csv.DictReader(archive.read('issuer_checks.csv').decode().splitlines()))
        self.assertEqual(len(checks),5)
        self.assertLess(max(abs(float(r['difference_bps'])) for r in checks),3)
