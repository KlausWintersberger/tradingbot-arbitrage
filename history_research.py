"""Download the licensed Bitstamp minute archive and replay the frozen BTC spot study."""
import argparse
import csv
from datetime import date, datetime, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
import zipfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO = "ff137/bitstamp-btcusd-minute-data"
INPUTS = ("data/historical/btcusd_bitstamp_1min_2012-2025.csv.gz",
          "data/updates/btcusd_bitstamp_1min_latest.csv")
START = date(2017, 1, 1)
TERMINAL = date(2026, 11, 1)
DAILY_FIELDS = ("date", "open", "high", "low", "close", "volume_btc",
                "first_print_minute_utc", "last_print_minute_utc", "traded_minutes")
RELEASE_FILES = ("DATA_LICENSE.md","backtest_summary.csv","btc_usd_daily.csv.gz","holdout_equity.csv",
                 "holdout_intervals.csv","holdout_trades.csv","provenance.json")
ATTRIBUTION = """# Attribution and reuse

Adapted Bitstamp BTC/USD daily candles and related exports are CC BY-SA 4.0.
https://creativecommons.org/licenses/by-sa/4.0/

Zielak (mczielinski), Bitcoin Historical Data, Kaggle. Historical records through January 7, 2025. CC BY-SA 4.0.
https://www.kaggle.com/datasets/mczielinski/bitcoin-historical-data

Bitstamp BTC/USD minute data, github.com/ff137/bitstamp-btcusd-minute-data. Subsequent updates are CC BY 4.0.
https://github.com/ff137/bitstamp-btcusd-minute-data/blob/main/DATA_LICENSE

We aggregated positive-volume minutes into daily UTC OHLCV, added coverage columns, selected dates, and computed historical strategy results. These modifications are provided under CC BY-SA 4.0. The publishers do not endorse this adaptation.
"""


def epoch(day):
    return (day - date(1970, 1, 1)).days * 86400


def retrieve(url, destination, max_bytes):
    headers = {"User-Agent": "tradingbot-arbitrage-historical-research/1.0"}
    for attempt in range(4):
        try:
            digest = hashlib.sha256()
            total = 0
            with urlopen(Request(url, headers=headers), timeout=40) as response, destination.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("Historical input exceeds its size limit")
                    digest.update(chunk)
                    out.write(chunk)
            return {"url":url, "bytes":total, "sha256":digest.hexdigest()}
        except (HTTPError, URLError, TimeoutError, ConnectionError) as err:
            if isinstance(err, HTTPError) and err.code != 429 and err.code < 500:
                raise
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("No response")


def minute_rows(path, first, stop):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [name.strip().lower() for name in next(reader)]
        wanted = ["timestamp", "open", "high", "low", "close", "volume"]
        indices = [header.index(name) for name in wanted]
        for row in reader:
            ts = int(row[indices[0]])
            if first <= ts < stop:
                yield ts, tuple(row[j] for j in indices[1:])


def aggregate(streams, start=START, terminal=TERMINAL):
    first, stop = epoch(start), epoch(terminal) + 86400
    expected = first
    previous = None
    volumes = []
    daily = []
    for stream in streams:
        for ts, fields in stream:
            if ts == expected - 60 and ts >= first and previous == (ts, fields):
                continue
            if ts != expected or not first <= ts < stop:
                raise ValueError(f"Minute gap, duplicate conflict or wrong ordering at {expected}: {ts}")
            previous = (ts, fields)
            expected += 60
            op, hi, lo, close, vol = map(float, fields)
            if not all(map(math.isfinite,(op,hi,lo,close,vol))) or not 0 < lo <= min(op,close) <= max(op,close) <= hi or vol < 0:
                raise ValueError(f"Invalid OHLCV at {ts}")
            if vol:
                if not volumes:
                    opening, high, low, first_trade = fields[0], hi, lo, ts
                high, low = max(hi, high), min(lo, low)
                closing, last_trade = fields[3], ts
                volumes.append(vol)
            if expected % 86400 == 0:
                if not volumes:
                    raise ValueError(f"No observed trades on day ending {expected}")
                daily.append(dict(zip(DAILY_FIELDS, (datetime.fromtimestamp(ts, timezone.utc).date().isoformat(),
                    opening, high, low, closing, math.fsum(volumes), first_trade, last_trade, len(volumes)))))
                volumes = []
    if expected != stop:
        raise ValueError(f"Missing terminal data: reached {expected}, expected {stop}")
    return daily


def download(out, revision=None):
    out.mkdir(parents=True, exist_ok=True)
    dataset_path = out / "btc_usd_daily.csv.gz"
    if dataset_path.exists() or (out/"provenance.json").exists():
        raise FileExistsError("Use a new directory to preserve existing evidence")
    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        if not revision:
            ref = temp / "commit.json"
            retrieve(f"https://api.github.com/repos/{REPO}/commits/main", ref, 4_000_000)
            revision = json.loads(ref.read_text(encoding="utf-8"))["sha"]
        if not re.fullmatch("[a-f0-9]{40}", revision):
            raise ValueError("Expected full Git commit id")
        paths = []
        requests = []
        for filename in INPUTS:
            path = temp / Path(filename).name
            url = f"https://raw.githubusercontent.com/{REPO}/{revision}/{filename}"
            requests.append(retrieve(url, path, 160_000_000))
            paths.append(path)
        daily = aggregate(minute_rows(p,epoch(START),epoch(TERMINAL)+86400) for p in paths)
    csv_buffer = io.StringIO(newline="")
    writer = csv.DictWriter(csv_buffer, fieldnames=DAILY_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(daily)
    canonical = csv_buffer.getvalue().encode("utf-8")
    metadata = dict(revision=revision, requested_utc=datetime.now(timezone.utc).isoformat(), requests=requests,
                    source="Bitstamp BTC/USD minute archive, trade-positive minutes aggregated to daily UTC candles",
                    license="CC BY-SA 4.0 for combined adapted data", daily_csv_sha256=hashlib.sha256(canonical).hexdigest(),
                    days=len(daily), first=daily[0]["date"], last=daily[-1]["date"])
    dataset_path.write_bytes(gzip.compress(canonical,mtime=0))
    (out/"provenance.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
    (out/"DATA_LICENSE.md").write_bytes(ATTRIBUTION.encode("utf-8"))
    print(json.dumps(metadata))


def package(out, destination):
    """Create the seven-file release in byte-sorted order with fixed ZIP metadata."""
    # Pre-read the allowlist so a missing input cannot leave half an archive.
    files = [(name,(out/name).read_bytes()) for name in sorted(RELEASE_FILES)]
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_STORED) as archive:
        for name, data in files:
            info=zipfile.ZipInfo(name,(2026,11,30,0,0,0))
            info.create_system=3
            info.external_attr=0o100644 << 16
            archive.writestr(info,data)
    print(f"{destination}: {hashlib.sha256(destination.read_bytes()).hexdigest()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("download","analyze","pack"))
    parser.add_argument("--out",type=Path,default=Path("history_evidence"))
    parser.add_argument("--revision",help="Full source commit SHA for a byte-verifiable re-download")
    parser.add_argument("--archive",type=Path,default=Path("history-results.zip"),help="New output path for pack")
    args = parser.parse_args()
    if args.command == "download":
        download(args.out,args.revision)
    elif args.command=="pack":
        package(args.out,args.archive)
    else:
        from history_models import analyze
        analyze(args.out)


if __name__ == "__main__":
    main()
