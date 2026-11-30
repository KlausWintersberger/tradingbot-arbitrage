"""Offline checks for validated, bounded EDGAR original-filing extraction."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nport_filings as n


def sample(cik=1064641, series="S000006411", share_class="C000017597",
           name="SELECT SECTOR SPDR TRUST", vals=("9.54", "2.70", "-0.32")):
    text = (f"<edgarSubmission xmlns='http://www.sec.gov/edgar/nport'><genInfo>"
            f"<regCik>{cik}</regCik><regName>{name}</regName><seriesId>{series}</seriesId>"
            f"<repPdEnd>2020-09-30</repPdEnd><repPdDate>2020-06-30</repPdDate></genInfo>"
            f"<returnInfo><monthlyTotReturns><monthlyTotReturn classId='{share_class}' "
            f"rtn1='{vals[0]}' rtn2='{vals[1]}' rtn3='{vals[2]}'/></monthlyTotReturns></returnInfo>"
            "<invstOrSecs>" + " " * 20000 + "</invstOrSecs></edgarSubmission>")
    return io.BytesIO(text.encode())


def filing(cik=1064641):
    a = "0001752724-20-177268"
    return dict(cik=cik, accession=a, filed="2020-08-28", report="2020-06-30",
                url=f"{n.ARCH}{cik}/{a.replace('-', '')}/primary_doc.xml",
                accepted="2020-08-28T16:00:00.000Z", form="NPORT-P")


class OriginalFilings(unittest.TestCase):
    def test_sector_report_end_and_units(self):
        f = sample()
        header = n.read_header(f)
        self.assertEqual(f.tell(), 4096)
        rows = n.result_rows(filing(), header)
        self.assertEqual([(x["month"], x["total_return"]) for x in rows],
                         [(202004, "0.0954"), (202005, "0.027"), (202006, "-0.0032")])
        self.assertEqual({r["ticker"] for r in rows}, {"XLF"})
        self.assertEqual(rows[0]["available_date"], "2020-08-28")
        self.assertEqual(len(rows[0]["prefix_sha256"]), 64)

    def test_spy_without_series_and_class(self):
        evidence = n.read_header(sample(884394, "", "", "State Street(R) SPDR(R) S&amp;P 500(R) ETF Trust"))
        self.assertEqual(n.result_rows(filing(884394), evidence)[0]["ticker"], "SPY")
        evidence["returns"].append(dict(evidence["returns"][0]))
        with self.assertRaises(ValueError):
            n.result_rows(filing(884394), evidence)

    def test_reject_inconsistent_metadata(self):
        evidence = n.read_header(sample(share_class="WRONG"))
        with self.assertRaises(ValueError):
            n.result_rows(filing(), evidence)
        evidence = n.read_header(sample())
        for override in ({"report":"2020-09-30"}, {"cik":884394}, {"filed":"2020-05-31"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                n.result_rows(filing() | override, evidence)
        self.assertEqual(n.result_rows(filing(), n.read_header(sample(series="S000099999"))), [])

    def test_truncated_limit_and_invalid_return(self):
        with self.assertRaises(ValueError):
            n.read_header(io.BytesIO(b"<genInfo>" + b" " * n.LIMIT))
        with self.assertRaises(ValueError):
            n.result_rows(filing(), n.read_header(sample(vals=("9", "NaN", "2"))))

    def test_resume_and_atomic_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            with patch.object(n, "filing_list", side_effect=[[filing()], []]), patch.object(
                    n, "fetch", return_value=n.read_header(sample())) as download:
                n.acquire(p, "2020-08-27", "2020-08-29", 5)
                self.assertEqual(download.call_count, 1)
            expected = (p / "etf_monthly.csv").read_bytes()
            with patch.object(n, "filing_list", side_effect=[[filing()], []]), patch.object(
                    n, "fetch", side_effect=AssertionError("cache not reused")):
                n.acquire(p, "2020-08-27", "2020-08-29", 5)
            self.assertEqual((p / "etf_monthly.csv").read_bytes(), expected)

    def test_refusal_is_final(self):
        from urllib.error import HTTPError
        error = HTTPError(n.SUB, 403, "Forbidden", {}, None)
        with patch.object(n, "urlopen", side_effect=error) as call, patch.object(n.time, "sleep"):
            with self.assertRaises(HTTPError):
                n.fetch(n.SUB, n.read_index)
            self.assertEqual(call.call_count, 1)


if __name__ == "__main__":
    unittest.main()

