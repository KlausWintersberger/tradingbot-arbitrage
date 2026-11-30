"""Check SEC attribution and dates without requesting external data."""
import unittest

from etf_data import Catalog, nav_rows


class SecETFDataTests(unittest.TestCase):
    @staticmethod
    def filing():
        return {
            "SUBMISSION":b"ACCESSION_NUMBER\tFILING_DATE\tREPORT_DATE\tSUB_TYPE\nf\t25-FEB-2025\t31-DEC-2024\tNPORT-P\ng\t2025-02-28\t2024-12-31\tNPORT-P\n",
            "REGISTRANT":b"ACCESSION_NUMBER\tCIK\nf\t0001064641\ng\t0000884394\n",
            "FUND_REPORTED_INFO":b"ACCESSION_NUMBER\tSERIES_ID\nf\tS000006408\ng\t\n",
            "MONTHLY_TOTAL_RETURN":b"ACCESSION_NUMBER\tCLASS_ID\tMONTHLY_TOTAL_RETURN1\tMONTHLY_TOTAL_RETURN2\tMONTHLY_TOTAL_RETURN3\nf\tC000017594\t1.2\t-4\t0\ng\t\t1.1\t2\t-3\n"}

    def test_nav_unit_month_order_and_publication_lag(self):
        rows=nav_rows(self.filing())
        self.assertEqual(len(rows),6)
        self.assertEqual([r["month"] for r in rows[:3]],[202410,202411,202412])
        self.assertEqual([r["total_return"] for r in rows[:3]],["0.012","-0.04","0"])
        self.assertEqual({r["available_date"] for r in rows[:3]},{"2025-02-25"})
        self.assertEqual([rows[0]["ticker"],rows[-1]["ticker"]],["XLY","SPY"])

    def test_class_and_date_errors(self):
        fields=self.filing()
        fields["MONTHLY_TOTAL_RETURN"]=fields["MONTHLY_TOTAL_RETURN"].replace(b"C000017594",b"C000017596")
        with self.assertRaisesRegex(ValueError,"identity"):
            nav_rows(fields)
        fields=self.filing()
        fields["SUBMISSION"]=fields["SUBMISSION"].replace(b"25-FEB-2025",b"01-DEC-2024")
        with self.assertRaisesRegex(ValueError,"date"):
            nav_rows(fields)

    def test_archive_catalog_uses_official_links(self):
        parser=Catalog()
        parser.feed('<a href="https://unrelated.net/2020q3_nport.zip">No</a><a href="/files/2020q3_nport.zip">Yes</a>')
        self.assertEqual(parser.urls,{"2020q3":"https://www.sec.gov/files/2020q3_nport.zip"})
