"""Read bounded prefixes of original EDGAR N-PORT filings for the preregistered ETFs."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from etf_data import AGENT, SERIES

CIKS = (884394, 1064641)
FIELDS = ("month", "ticker", "total_return", "available_date", "accession", "source",
          "report_date", "filing_type", "class_id", "accepted", "prefix_sha256", "prefix_bytes")
SUB = "https://data.sec.gov/submissions/"
ARCH = "https://www.sec.gov/Archives/edgar/data/"
LIMIT = 256 * 1024
ORIGINAL = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}\Z")
SHARD = re.compile(r"CIK[0-9]{10}-submissions-[0-9]+\.json\Z")


def fetch(url, reader):
    for attempt in range(3):
        time.sleep(0.55)
        try:
            req = Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
            with urlopen(req, timeout=25) as response:
                return reader(response)
        except HTTPError as exc:
            # An access refusal is final. Do not cycle origins, identities or proxies.
            if exc.code not in {429, 502, 503, 504} or attempt == 2:
                raise
            retry = exc.headers.get("Retry-After", "")
            if retry and (not retry.isdigit() or int(retry) > 90):
                raise
            time.sleep(max(2 ** (attempt + 1), int(retry or 0)))


def read_index(stream):
    body = stream.read(8_000_001)
    if len(body) > 8_000_000:
        raise ValueError("SEC submissions index exceeds limit")
    return json.loads(body)


def filing_list(cik, first, last):
    archive = fetch(f"{SUB}CIK{cik:010}.json", read_index)
    if int(archive["cik"]) != cik:
        raise ValueError("Registry CIK mismatch")
    recent = archive["filings"]["recent"]
    sources = [recent]
    for shard in archive["filings"]["files"]:
        if shard["filingFrom"] <= last and shard["filingTo"] >= first:
            if not SHARD.fullmatch(shard["name"]) or not shard["name"].startswith(f"CIK{cik:010}-"):
                raise ValueError("Unexpected submissions shard")
            sources.append(fetch(SUB + shard["name"], read_index))
    wanted = {}
    columns = ("form", "accessionNumber", "filingDate", "acceptanceDateTime", "reportDate")
    for source in sources:
        for form, accession, filed, accepted, report in zip(*(source[k] for k in columns), strict=True):
            if form not in {"NPORT-P", "NPORT-P/A"} or not first <= filed <= last:
                continue
            if not ORIGINAL.fullmatch(accession):
                raise ValueError("Invalid accession")
            item = dict(form=form, accession=accession, cik=cik, filed=filed,
                        accepted=accepted, report=report,
                        url=f"{ARCH}{cik}/{accession.replace('-', '')}/primary_doc.xml")
            if accession in wanted and item != wanted[accession]:
                raise ValueError(f"Inconsistent duplicate metadata {accession}")
            wanted[accession] = item
    return sorted(wanted.values(), key=lambda x: (x["filed"], x["accession"]))


def read_header(stream):
    parser = ET.XMLPullParser(events=("end",))
    digest = hashlib.sha256()
    length = 0
    metadata = {}
    returns = []
    while length < LIMIT:
        chunk = stream.read(min(4096, LIMIT - length))
        if not chunk:
            break
        digest.update(chunk)
        length += len(chunk)
        parser.feed(chunk)
        for _, node in parser.read_events():
            name = node.tag.rsplit("}", 1)[-1]
            if name == "genInfo":
                metadata = {e.tag.rsplit("}", 1)[-1]: (e.text or "").strip() for e in node}
            if name == "monthlyTotReturn":
                returns.append(dict(node.attrib))
            if name == "monthlyTotReturns":
                if not metadata or not returns:
                    raise ValueError("Missing fund identity or returns")
                return dict(header=metadata, returns=returns, sha256=digest.hexdigest(), bytes=length)
    raise ValueError("No complete monthly total return element in bounded XML prefix")


def result_rows(item, evidence):
    g = evidence["header"]
    if int(g["regCik"]) != item["cik"]:
        raise ValueError("Original form and submissions registrant disagree")
    end = date.fromisoformat(g["repPdDate"])
    if (item["report"] and item["report"] != end.isoformat()) or end > date.fromisoformat(item["filed"]):
        raise ValueError("Original form and submission dates disagree")
    returns = evidence["returns"]
    if item["cik"] == 884394:
        # This UIT reports through a single registrant. SEC series/class IDs may be absent.
        name = re.sub(r"\(R\)|®", "", g["regName"], flags=re.I).upper()
        if not re.fullmatch(r"(STATE STREET )?SPDR S\s*&\s*P 500 ETF TRUST", name) or len(returns) != 1:
            raise ValueError(f"Unverified SPY identity or return row count: {name!r}")
        ticker = "SPY"
        row = returns[0]
    else:
        series = g.get("seriesId")
        if series not in SERIES:
            return []
        ticker, class_id = SERIES[series]
        if len(returns) != 1 or returns[0].get("classId", "") not in {"", class_id}:
            raise ValueError(f"Unexpected class for {ticker}")
        row = returns[0]
    output = []
    for pos in (1, 2, 3):
        year, month = divmod(end.year * 12 + end.month - 1 + pos - 3, 12)
        value = Decimal(row[f"rtn{pos}"]) / 100
        if not value.is_finite() or value <= -1:
            raise ValueError("Invalid monthly NAV return")
        output.append(dict(month=100*year + month + 1, ticker=ticker, total_return=str(value),
                           available_date=item["filed"], accession=item["accession"], source=item["url"],
                           report_date=end.isoformat(), filing_type=item["form"], class_id=row.get("classId", ""),
                           accepted=item["accepted"], prefix_sha256=evidence["sha256"], prefix_bytes=evidence["bytes"]))
    return output


def write_csv(path, records):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    tmp.replace(path)


def acquire(out, first, last, cap):
    if date.fromisoformat(first) > date.fromisoformat(last) or not 1 <= cap <= 1200:
        raise ValueError("Invalid filing dates or request cap")
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "xml-metadata"
    cache.mkdir(exist_ok=True)
    filings = [f for cik in CIKS for f in filing_list(cik, first, last)]
    if len(filings) > cap:
        raise ValueError(f"{len(filings)} original filings exceed the chosen {cap} cap")
    rows = []
    for i, item in enumerate(filings, start=1):
        snapshot = cache / (item["accession"] + ".json.gz")
        if snapshot.exists():
            entry = json.loads(gzip.decompress(snapshot.read_bytes()))
            if entry["filing"] != item:
                raise ValueError(f"Submission snapshot mismatch in {snapshot}")
            evidence = entry["evidence"]
        else:
            evidence = fetch(item["url"], read_header)
            entry = {"filing": item, "evidence": evidence,
                     "retrieved_utc": datetime.now(timezone.utc).isoformat()}
            tmp = snapshot.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(json.dumps(entry, sort_keys=True).encode(), mtime=0))
            tmp.replace(snapshot)
        rows.extend(result_rows(item, evidence))
        if i % 20 == 0:
            print(f"{i}/{len(filings)} original forms read", flush=True)
    if not rows:
        raise ValueError("No matching reports in the requested filing-date range")
    rows.sort(key=lambda r: (r["month"], r["ticker"], r["available_date"], r["accepted"], r["accession"]))
    first_public = {}
    for row in rows:
        first_public.setdefault((row["month"], row["ticker"]), row)
    write_csv(out / "etf_vintages.csv", rows)
    write_csv(out / "etf_monthly.csv", first_public.values())
    print(f"{len(rows)} disclosures, {len(first_public)} unique ticker-months; {len(filings)} filings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-filed", default="2019-01-01")
    parser.add_argument("--last-filed", default="2026-11-29")
    parser.add_argument("--cap", type=int, default=1200)
    args = parser.parse_args()
    try:
        acquire(args.out, args.first_filed, args.last_filed, args.cap)
    except HTTPError as exc:
        sys.exit(f"SEC HTTP {exc.code}. Use the published quarterly N-PORT files (etf_data.py) or run later from an authorized connection.")

