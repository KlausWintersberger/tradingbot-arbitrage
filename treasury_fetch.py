"""Retrieve bounded primary-source Treasury auctions. No exchange or account APIs."""
import argparse
from datetime import date, datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
LEGACY = "auctions_query"
CURRENT = "treasury_securities_auctions_v2"
MAX_PAGE = 10_000_000
START = datetime(2026, 11, 30, 0, 15, tzinfo=timezone.utc)
END = START + timedelta(days=7)


def request_page(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "four-week-bill-research/1.0", "Accept": "application/json"})
            with urlopen(req, timeout=25) as response:
                data = response.read(MAX_PAGE + 1)
            if len(data) > MAX_PAGE:
                raise ValueError("Fiscal Data response exceeded 10 MB page limit")
            return data
        except (OSError, URLError) as err:
            if isinstance(err, HTTPError) and err.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt + 1))


def capture(directory, *, history=False):
    now = datetime.now(timezone.utc)
    if not START <= now < END:
        raise ValueError("Outside the fixed prospective research window")
    directory.mkdir(parents=True, exist_ok=False)
    lower = date(2015, 1, 1) if history else now.date() - timedelta(days=90)
    pieces = []
    for name in (LEGACY, CURRENT):
        earliest = max(lower, date(2026, 10, 1)) if name == CURRENT else lower
        # Results can be public before their issue/record date. Filter by the actual
        # tender date and keep the raw record date separately as provenance.
        date_field = "auction_date" if name == LEGACY else "comp_auction_close_date"
        filters = f"{date_field}:gte:{earliest},{date_field}:lte:{now.date()},security_type:eq:Bill"
        # The original data dictionary uses 4-Week. The v2 schema is sampled separately by bill type.
        if name == LEGACY:
            filters += ",security_term:eq:4-Week"
        count = pages = 0
        for page in range(1, 15):
            params = {"filter": filters, "sort": date_field+",cusip", "page[size]": 200, "page[number]": page}
            url = BASE + name + "?" + urlencode(params)
            raw = request_page(url)
            received = datetime.now(timezone.utc)
            obj = json.loads(raw)
            total = int(obj["meta"]["total-count"])
            rows = obj["data"]
            if not isinstance(rows, list) or len(rows) > 200:
                raise ValueError("Bad Treasury pagination")
            count += len(rows)
            pages += 1
            filename = f"{name}-{page:02d}.json.gz"
            (directory / filename).write_bytes(gzip.compress(raw, mtime=0))
            pieces.append(dict(file=filename, endpoint=name, url=url, received=received.isoformat(),
                               rows=len(rows), api_total=total, sha256_raw=hashlib.sha256(raw).hexdigest()))
            if count == total:
                break
            if count > total or not rows:
                raise ValueError("Inconsistent record count")
            time.sleep(.35)
        else:
            raise ValueError("Page limit exceeded")
        if not count:
            raise ValueError("Treasury returned zero rows for "+name)
        print(f"{name}: {count} records in {pages} response(s)")
    manifest = dict(source="U.S. Treasury Bureau of the Fiscal Service", mode="history" if history else "prospective",
                    campaign_start=START.isoformat(), campaign_end=END.isoformat(), start_utc=now.isoformat(),
                    end_utc=datetime.now(timezone.utc).isoformat(), pages=pieces)
    (directory / "source.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--history", action="store_true", help="include 2015 onward for baseline study")
    options = parser.parse_args()
    capture(options.out, history=options.history)
