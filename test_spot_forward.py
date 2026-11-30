import unittest
from decimal import Decimal
from unittest.mock import call, patch
from urllib.error import HTTPError
from spot_forward import END, START, FULL_CAP, TAIL_SIZE, decode_window, get_update, hour_rows, parse


class SpotForwardTests(unittest.TestCase):
    def test_unsupported_suffix_retries_the_same_pinned_url_with_byte_limit(self):
        for code in (416,501):
            url="https://example.org/pinned.csv"
            failure=HTTPError(url,code,"Unsupported client range",{},None)
            result=(b"full file",200,"")
            with patch("spot_forward.get",side_effect=[failure,result]) as fetch:
                self.assertEqual(get_update(url),(result,code))
                self.assertEqual(fetch.call_args_list,[call(url,FULL_CAP,"bytes=-"+str(TAIL_SIZE)),call(url,FULL_CAP)])

    def test_forbidden_file_is_never_retried(self):
        error=HTTPError("https://example.org/pinned.csv",403,"Forbidden",{},None)
        with patch("spot_forward.get",side_effect=error) as fetch:
            with self.assertRaises(HTTPError):
                get_update("https://example.org/pinned.csv")
            self.assertEqual(fetch.call_count,1)

    def test_locked_campaign_window_and_calendar_hour_edges(self):
        hours=hour_rows({},END)
        self.assertEqual(len(hours),169)
        self.assertEqual([hours[0]["target_minutes"],hours[-1]["target_minutes"]],[45,15])
        self.assertEqual(sum(r["target_minutes"] for r in hours),10080)
        self.assertEqual(sum(r["target_minutes"]==60 for r in hours),167)
        self.assertTrue(all(r["status"]=="awaiting_source" for r in hours))

    def test_elapsed_traded_and_zero_volume_minutes(self):
        lines=[f"{START-60},1,1,1,1,5",f"{START},2,3,1,2,1.2",
               f"{START+60},99,99,99,99,0",f"{START+120},2,4,2,4,2.5"]
        records,last=parse("\n".join(lines),START+125,False)
        self.assertEqual(last,START+120)
        self.assertEqual(len(records),2)
        h=hour_rows(records,START+125)[0]
        self.assertEqual((h["elapsed_minutes"],h["published_minutes"],h["positive_volume_minutes"]),(2,2,1))
        self.assertEqual((h["first_traded_open"],h["traded_high"],h["last_traded_close"]),(2,3,2))
        self.assertEqual(h["observed_volume_btc"],Decimal("1.2"))
        self.assertEqual(h["status"],"in_progress")

    def test_duplicates_and_invalid_or_non_finite_candles_fail(self):
        row=f"{START},2,3,1,2,1"
        for text in (row+"\n"+row,f"{START},2,1,0,2,1",f"{START},NaN,3,1,2,1"):
            with self.assertRaises(ValueError):
                parse(text,END,False)

    def test_suffix_coverage_and_byte_validation(self):
        body=b"tial\n123,1,1,1,1,2\n"
        n=len(body)
        lines,size,partial=decode_window(body,206,f"bytes 10-{9+n}/{10+n}")
        self.assertEqual((lines,size,partial),("123,1,1,1,1,2\n",10+n,True))
        with self.assertRaises(ValueError):
            decode_window(body,206,f"bytes 10-{10+n}/{11+n}")
        with self.assertRaises(ValueError):
            parse(f"{START+60},1,1,1,1,1",END,True)

    def test_missing_hours_are_visible_and_ending_is_exclusive(self):
        lines="\n".join(f"{t},3,3,3,3,1" for t in (START,START+120,END))
        rows,_=parse(lines,END+180,False)
        self.assertNotIn(END,rows)
        self.assertEqual(hour_rows(rows,END)[0]["missing_elapsed_minutes"],43)
        self.assertEqual(hour_rows(rows,END)[0]["status"],"incomplete_source")
