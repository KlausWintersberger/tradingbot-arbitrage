"""Acquire the CC0 trader298/sec-nport mirror, pinned to one public revision."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import quote
from urllib.request import Request, urlopen

from etf_data import FIRST, LAST, TICKERS, nav_rows, write

PUBLISHER = "https://huggingface.co/datasets/trader298/sec-nport"
METADATA = "https://huggingface.co/api/datasets/trader298/sec-nport"
COLUMNS = {
    "SUBMISSION": ("ACCESSION_NUMBER", "FILING_DATE", "REPORT_DATE", "SUB_TYPE"),
    "REGISTRANT": ("ACCESSION_NUMBER", "CIK"),
    "FUND_REPORTED_INFO": ("ACCESSION_NUMBER", "SERIES_ID"),
    "MONTHLY_TOTAL_RETURN": ("ACCESSION_NUMBER", "CLASS_ID", "MONTHLY_TOTAL_RETURN1",
                             "MONTHLY_TOTAL_RETURN2", "MONTHLY_TOTAL_RETURN3"),
}


def retrieve(url, ceiling):
    request = Request(url, headers={"User-Agent": "etf-research/1.0", "Accept-Encoding": "identity"})
    with urlopen(request, timeout=90) as response:
        data = response.read(ceiling + 1)
    if len(data) > ceiling:
        raise ValueError("Unexpected download size for " + url)
    return data


def catalog(metadata, first, last):
    if metadata.get("cardData", {}).get("license") != "cc0-1.0":
        raise ValueError("Dataset must retain its documented CC0 license")
    revision = metadata["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected an immutable dataset revision")
    files = {entry["rfilename"] for entry in metadata["siblings"]}
    quarters = {}
    missing = []
    for year in range(2019, 2027):
        for number in range(1, 5):
            period = f"{year}q{number}"
            if not first <= period <= last:
                continue
            paths = {table: f"{table}/year={year}/quarter={number}/data.parquet" for table in COLUMNS}
            if not any(path in files for path in paths.values()):
                missing.append(period)
            elif not all(path in files for path in paths.values()):
                raise ValueError("Incomplete public mirror partition for " + period)
            else:
                quarters[period] = paths
    if not quarters or any(min(quarters) < gap < max(quarters) for gap in missing):
        raise ValueError("Missing coverage inside the requested history")
    return revision, quarters, missing


def projected_rows(path, names):
    import duckdb
    with duckdb.connect() as connection:
        cursor = connection.execute(f"SELECT {','.join(names)} FROM read_parquet(?)", [str(path)])
        output = io.StringIO()
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(names)
        while batch := cursor.fetchmany(10000):
            writer.writerows(batch)
        return output.getvalue().encode()


def quarter(pair, revision, out, temporary):
    period, paths = pair
    sidecar = out / (period + ".json.gz")
    if sidecar.exists():
        item = json.loads(gzip.decompress(sidecar.read_bytes()))
        if item["revision"] != revision or item["period"] != period:
            raise ValueError("Saved partition belongs to another revision")
        return item
    sources = {}
    tables = {}
    for table, path in paths.items():
        url = f"{PUBLISHER}/resolve/{revision}/{quote(path,safe='/=')}"
        payload = retrieve(url, 50_000_000)
        file = temporary / (period + "-" + table + ".parquet")
        file.write_bytes(payload)
        tables[table] = projected_rows(file, COLUMNS[table])
        file.unlink()
        sources[table] = dict(url=url, bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest())
    item = dict(period=period, revision=revision, sources=sources, rows=nav_rows(tables),
                downloaded_utc=datetime.now(timezone.utc).isoformat())
    tmp = sidecar.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(item, sort_keys=True).encode(), mtime=0))
    tmp.replace(sidecar)
    print(period, len(item["rows"]), "monthly disclosures", flush=True)
    return item


def acquire(out, first=FIRST, last=LAST, revision=None):
    out.mkdir(parents=True, exist_ok=True)
    if revision and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full dataset revision")
    url = METADATA + ("/revision/" + revision if revision else "")
    metadata = json.loads(retrieve(url, 3_000_000))
    sha, quarters, missing = catalog(metadata, first, last)
    if revision and sha != revision:
        raise ValueError("Mirror changed the requested revision")
    print(f"CC0 mirror {sha}, {len(quarters)} complete partitions. Missing: {missing}", flush=True)
    with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=2) as pool:
        items = list(pool.map(lambda pair: quarter(pair, sha, out, Path(directory)), quarters.items()))
    vintages = sorted((r for item in items for r in item["rows"]),
                      key=lambda r: (r["month"],r["ticker"],r["available_date"],r["accession"]))
    first_seen = {}
    for r in vintages:
        key = r["ticker"], r["month"]
        previous = first_seen.setdefault(key, r)
        if previous["available_date"] == r["available_date"] and previous["total_return"] != r["total_return"]:
            raise ValueError("Conflicting, simultaneously released fund disclosures")
    rows = sorted(first_seen.values(), key=lambda r:(r["month"],r["ticker"]))
    if {r["ticker"] for r in rows} != set(TICKERS) | {"SPY"}:
        raise ValueError("Expected all ten registered funds")
    write(out / "etf_monthly.csv", rows)
    write(out / "etf_vintages.csv", vintages)
    manifest = dict(distributor=PUBLISHER, license="CC0-1.0", revision=sha,
                    official_source="https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets",
                    source_method="Independent publisher's typed Parquet of original SEC filing-quarter tables",
                    calendar="Month 1 oldest, month 3 report month. Returns in decimal, as-filed NAV.",
                    available_date="Filing date. Same-day decisions require at least one calendar day lag.",
                    earliest=rows[0]["month"], latest=rows[-1]["month"], distinct_rows=len(rows),
                    duplicate_disclosures=len(vintages)-len(rows), missing_partitions=missing,
                    vintages=[{k:v for k,v in item.items() if k!="rows"} for item in items])
    (out/"etf_provenance.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(len(rows), "unique fund months", rows[0]["month"], "..", rows[-1]["month"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revision", help="Reproduce an earlier capture using its full mirror commit SHA")
    parser.add_argument("--first", default=FIRST)
    parser.add_argument("--last", default=LAST)
    args = parser.parse_args()
    acquire(args.out, args.first, args.last, args.revision)
