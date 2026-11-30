"""Research a fixed holding in QUAL using the sector experiment's frozen source partitions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from etf_data import iso, write
from etf_mirror import COLUMNS, PUBLISHER, retrieve


REVISION = "a9ace4083d364415e6e558c3514d9e6aa3519519"
CIK, SERIES, CLASS = 1100663, "S000041444", "C000128677"


def return_rows(record):
    accession, filing_date, report_date, form, class_id, *values = record
    filed, end = iso(str(filing_date).split(" ")[0]), iso(str(report_date).split(" ")[0])
    if end > filed or class_id != CLASS or len(values) != 3:
        raise ValueError(f"Invalid QUAL identity, dates or returns in {accession}")
    for offset, value in enumerate(values, start=-2):
        year, month = divmod(end.year * 12 + end.month - 1 + offset, 12)
        factor = Decimal(str(value)) / 100
        if not factor.is_finite() or factor <= -1:
            raise ValueError(f"Invalid QUAL return in {accession}")
        yield dict(month=year * 100 + month + 1, ticker="QUAL", total_return=str(factor),
                   available_date=filed.isoformat(), accession=accession, report_date=end.isoformat(),
                   filing_type=form, class_id=class_id,
                   source=f"https://www.sec.gov/Archives/edgar/data/{CIK}/{accession.replace('-', '')}/primary_doc.xml")


def quarter(item):
    import duckdb
    period = item["period"]
    year, number = period.split("q")
    with tempfile.TemporaryDirectory() as temp:
        paths = {}
        for table in COLUMNS:
            source = item["sources"][table]
            url = f"{PUBLISHER}/resolve/{REVISION}/{table}/year={year}/quarter={number}/data.parquet"
            if source["url"] != url or item["revision"] != REVISION:
                raise ValueError("Unexpected mirror URL or revision")
            data = retrieve(url, 50_000_000)
            if len(data) != source["bytes"] or hashlib.sha256(data).hexdigest() != source["sha256"]:
                raise ValueError(f"Frozen partition hash mismatch at {period} {table}")
            path = Path(temp) / (table + ".parquet")
            path.write_bytes(data)
            paths[table] = str(path)
        with duckdb.connect() as con:
            results = con.execute("""
                SELECT s.ACCESSION_NUMBER,s.FILING_DATE,s.REPORT_DATE,s.SUB_TYPE,m.CLASS_ID,
                       m.MONTHLY_TOTAL_RETURN1,m.MONTHLY_TOTAL_RETURN2,m.MONTHLY_TOTAL_RETURN3
                FROM read_parquet(?) s JOIN read_parquet(?) r USING (ACCESSION_NUMBER)
                JOIN read_parquet(?) f USING (ACCESSION_NUMBER)
                JOIN read_parquet(?) m USING (ACCESSION_NUMBER)
                WHERE TRY_CAST(r.CIK AS BIGINT)=? AND f.SERIES_ID=?
                AND s.SUB_TYPE IN ('NPORT-P','NPORT-P/A')
            """, [paths[name] for name in COLUMNS] + [CIK, SERIES]).fetchall()
    rows = [row for record in results for row in return_rows(record)]
    print(period, len(rows), "reported months including overlapping vintages", flush=True)
    return rows


def capture(archive, out):
    with ZipFile(archive) as source:
        provenance = json.loads(source.read("etf_provenance.json"))
    items = provenance["vintages"]
    expected = [f"{year}q{q}" for year in range(2019, 2027) for q in range(1, 5)
                if "2019q4" <= f"{year}q{q}" <= "2026q3"]
    if provenance["revision"] != REVISION or sorted(i["period"] for i in items) != expected:
        raise ValueError("Expected the original 28 partitions")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = [r for chunk in pool.map(quarter, items) for r in chunk]
    if not rows:
        raise ValueError("No QUAL data")
    rows.sort(key=lambda r: (r["month"], r["available_date"], r["accession"]))
    out.mkdir(parents=True, exist_ok=True)
    if (out / "qual_vintages.csv").exists():
        raise FileExistsError("Use a fresh capture folder")
    write(out / "qual_vintages.csv", rows)
    print(len(rows), "fund-month disclosures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True, help="Output directory for the verified public fund disclosures")
    parser.add_argument("--source", type=Path, default=Path("etf-source.zip"))
    args = parser.parse_args()
    capture(args.source, args.capture)
