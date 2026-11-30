"""Verify the Phase 5 release in temporary storage using only local inputs."""
import argparse
import calendar
from contextlib import redirect_stdout
from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

import etf_study
import qual_analysis
import quality_research
import rebalance
from verify_phase4 import compare, table

ARCHIVES = {
    "issuer-nav-results.zip": "5a6396a1f8e7d36d7c955f38ec15c1855be6813fc75a800fbcebcfe104169fa4",
    "qual-results.zip": "854999f86ed0259724c00e77fff40712e7893d9776ca31906a22dac0fd82eff6",
    "history-results.zip": "8b6a6772dcf1be74bf75f8918b41eb918816c28ba96f44d4c89512afdaca448e",
    "rebalance-results.zip": "d99134ce6300e5b0048f5a3b86a4f9759c55a9e424429ddc5001611433387eac",
    "quality-results.zip": "cbb789ca034fb0be9b349bc0473ab1aac52e203554bb3495c9a090bb128773ae",
    "etf-source.zip": "feb4a38645d192e8ebda75bd48061cde2945c3e357a46dab84d9b6b94d72496c",
    "etf-results.zip": "c9d5393539aae5da542f6303b63a96ddfa536400f8fa1568994d481942783b1f",
}
SUPPLEMENT = "098f3d95e0763fce4086c39cc8b5265b974e423cada50dd63af9a7738799f0be"
NAV_SHA = "013125b5c6e7b1bf92b25474287c3e9f7974039ec5d671a9bf3c0d23afd2edf8"
REVISION = "a9ace4083d364415e6e558c3514d9e6aa3519519"
FUNDS = frozenset("XLB XLE XLF XLI XLK XLP XLU XLV XLY SPY".split())
BASE = "https://huggingface.co/datasets/trader298/sec-nport/resolve/" + REVISION + "/"
TABLES = {"FUND_REPORTED_INFO", "MONTHLY_TOTAL_RETURN", "REGISTRANT", "SUBMISSION"}
# Values are directly transcribed percentages from Item B.5.a of four original SEC reports.
ORIGINALS = (
    ("SPY", 202001, "0001752724-20-111515", ["-.05", "-8.21", "-12.26"]),
    ("XLF", 202004, "0001752724-20-177268", ["9.54", "2.70", "-.32"]),
    ("XLK", 202510, "0001410368-26-020063", ["6.58", "-4.77", ".73"]),
    ("XLE", 202510, "0001410368-26-019987", ["-1.39", "2.68", "-.30"]),
)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def digest(data):
    return sha256(data).hexdigest()


def validate_months(rows, first, count):
    month = first
    expected = []
    for _ in range(count):
        expected.extend((month, ticker) for ticker in sorted(FUNDS))
        y, m = divmod(month, 100)
        month = (y+1)*100+1 if m == 12 else month+1
    require([(int(r["month"]), r["ticker"]) for r in rows] == expected,
            "Missing, duplicated, unsorted or unexpected ETF months")
    for row in rows:
        year, month = divmod(int(row["month"]), 100)
        last = date(year, month, calendar.monthrange(year,month)[1])
        report = date.fromisoformat(row["report_date"])
        filed = date.fromisoformat(row["available_date"])
        value = Decimal(row["total_return"])
        require(last <= report <= filed and value.is_finite() and value > -1
                and row["filing_type"] == "NPORT-P", "Invalid fund return or filing identity")
        cik = 884394 if row["ticker"] == "SPY" else 1064641
        accession = row["accession"]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-','')}/primary_doc.xml"
        require(re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) and url == row["source"],
                "Disclosed source URL and accession differ")


def audit_source(root, target):
    with ZipFile(root/"etf-source.zip") as archive:
        nav = archive.read("etf_monthly.csv")
        require(digest(nav) == NAV_SHA and nav == archive.read("etf_vintages.csv"),
                "Normalized first-publication and vintage tables disagree")
        manifest = json.loads(archive.read("etf_provenance.json"))
        require(manifest["revision"] == REVISION and manifest["license"] == "CC0-1.0",
                "Unexpected filing source or revision")
        rows = table(nav)
        validate_months(rows, 201907, 84)
        joined = []
        quarters = [f"{year}q{quarter}" for year in range(2019,2027)
                    for quarter in range(1,5) if "2019q4" <= f"{year}q{quarter}" <= "2026q3"]
        require([x["period"] for x in manifest["vintages"]] == quarters, "Quarterly coverage changed")
        for info in manifest["vintages"]:
            p = info["period"]
            side = json.loads(gzip.decompress(archive.read(p+".json.gz")))
            require({k:v for k,v in side.items() if k!="rows"} == info, "Sidecar provenance mismatch in " + p)
            require(set(info["sources"]) == TABLES and info["revision"] == REVISION, "Source table mismatch in " + p)
            for name, data in info["sources"].items():
                url = f"{BASE}{name}/year={p[:4]}/quarter={p[-1]}/data.parquet"
                require(data["url"] == url and data["bytes"] > 0 and re.fullmatch(r"[a-f0-9]{64}",data["sha256"]),
                        "Unexpected source fingerprint in "+p)
            joined.extend({k:str(v) for k,v in r.items()} for r in side["rows"])
        require(rows == sorted(joined, key=lambda r:(r["month"],r["ticker"])), "Saved rows disagree with vintage records")
        by_key = {(int(r["month"]),r["ticker"]):r for r in rows}
        for ticker, start, accession, values in ORIGINALS:
            for i, percent in enumerate(values):
                r = by_key[start+i,ticker]
                require(r["accession"] == accession and Decimal(r["total_return"])*100 == Decimal(percent),
                        f"Independent SEC comparison differs for {ticker} {start+i}")
    extra = (root/"etf_filings_2026q3.csv").read_bytes().replace(b"\r\n", b"\n")
    require(digest(extra) == SUPPLEMENT, "Supplemental SEC filings SHA-256 mismatch")
    validate_months(table(extra), 202607, 3)
    header, body = extra.split(b"\n", 1)
    require(nav.startswith(header+b"\n") and nav.endswith(b"\n"), "Different ETF source schema")
    merged = nav + body.rstrip(b"\n") + b"\n"
    validate_months(table(merged), 201907, 87)
    target.write_bytes(merged)
    print("ETF source: 840 mirror rows, 28 quarter sidecars, 112 pinned source fingerprints, 12 original-form "
          "sample values and 30 supplemental fund months verified. Original remote Parquets are unbundled.")


def check_replay(saved, replay, temp):
    with ZipFile(saved) as original, ZipFile(replay) as regenerated:
        require(set(original.namelist()) == set(regenerated.namelist()), "Replay member-set mismatch in " + saved.name)
        counts = {}
        for name in original.namelist():
            a, b = original.read(name), regenerated.read(name)
            if name.endswith(".csv"):
                local = temp/"compare.csv"
                local.write_bytes(b)
                counts[name] = compare(name, a, local)
            elif name.endswith(".json"):
                require(json.loads(a) == json.loads(b), "Replay JSON mismatch for " + name)
            else:
                require(a.replace(b"\r\n",b"\n") == b.replace(b"\r\n",b"\n"), "Replay mismatch for "+name)
        return counts


def verify(root, temp, french):
    for name, expected in ARCHIVES.items():
        require(digest((root/name).read_bytes()) == expected, "Published archive checksum mismatch: " + name)
    merged = temp/"etf_monthly.csv"
    audit_source(root, merged)
    # Text checkouts can use CRLF on Windows. Match the archived LF source bytes.
    qual_source = temp/"qual_vintages.csv"
    supplement = temp/"etf_filings_2026q3.csv"
    for path in (qual_source, supplement):
        path.write_bytes((root/path.name).read_bytes().replace(b"\r\n", b"\n"))
    with ZipFile(root/"qual-results.zip") as z:
        sources = json.loads(z.read("input_sha256.json"))
        require(sources["qual"] == digest(qual_source.read_bytes()) and
                sources["spy_supplement"] == digest(supplement.read_bytes()),
                "QUAL disclosure inputs do not match the result archive")
    print("Investable QUAL and issuer NAV portfolio archives authenticated.")
    for filename, label, columns in (("quality-results.zip","quality","quality_metrics.csv"),
                                    ("etf-results.zip","ETF","summary.csv")):
        with ZipFile(root/filename) as z:
            n = len(table(z.read(columns)))
            if label == "ETF":
                require(json.loads(z.read("input_hashes.json"))["monthly"] == digest(merged.read_bytes()),
                        "ETF result archive used a different merged input")
        print(f"{label}: {n} released summary rows authenticated.")
    with redirect_stdout(io.StringIO()):
        rebalance.run(root/"history-results.zip", temp/"rebalanced.zip")
    counts = check_replay(root/"rebalance-results.zip", temp/"rebalanced.zip", temp)
    print(f"BTC: {counts['metrics.csv']} scenarios, {counts['paired_intervals.csv']} paired intervals, "
          f"{counts['baseline_holdout_trades.csv']} trades and {counts['baseline_holdout_curves.csv']} equity marks replayed.")
    if french is None:
        print("Use --french-dir with the two original French ZIPs to also replay the quality and ETF calculations.")
        return
    factors = french/"F-F_Research_Data_Factors_CSV.zip"
    styles = french/"Portfolios_Formed_on_OP_CSV.zip"
    with ZipFile(root/"quality-results.zip") as z:
        meta = json.loads(z.read("quality_source.json"))
    require(digest(factors.read_bytes()) == meta["market_input_sha256"] and
            digest(styles.read_bytes()) == meta["decile_zip_sha256"],
            "Local French ZIP differs from the released input vintage")
    quality_research.analyze(styles, factors, temp/"quality")
    counts = check_replay(root/"quality-results.zip",temp/"quality"/"quality-results.zip",temp)
    print(f"Quality: all {sum(counts.values())} rows of four tables replayed from the original French files.")
    results = etf_study.analyze(merged, factors, None)
    replay = temp/"etf.zip"
    etf_study.write(results, replay, dict(monthly=merged,factors=factors))
    counts = check_replay(root/"etf-results.zip",replay,temp)
    print(f"ETF: all {sum(counts.values())} rows of {len(counts)} tables regenerated from filed returns and the original bill series.")
    qual_replay = temp/"qual.zip"
    qual_analysis.run(qual_source, root/"etf-source.zip", supplement, factors, qual_replay)
    counts = check_replay(root/"qual-results.zip", qual_replay, temp)
    print(f"QUAL: all {sum(counts.values())} rows of {len(counts)} tables regenerated.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--french-dir", type=Path, help="Directory containing the original factors and operating-profitability ZIPs")
    args = cli.parse_args()
    start = perf_counter()
    with TemporaryDirectory(prefix="phase5-audit-") as temp:
        verify(Path(__file__).resolve().parent,Path(temp),args.french_dir)
    print(f"Verified in {perf_counter()-start:.2f}s.")
