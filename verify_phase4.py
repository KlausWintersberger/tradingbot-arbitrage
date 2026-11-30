"""Offline Phase 4 release audit. Run py -3 verify_phase4.py from this checkout."""
import csv
from contextlib import redirect_stdout
from decimal import Decimal, InvalidOperation
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

from history_models import analyze as replay_btc
from treasury import analyze as replay_bills, monitor
from verify_treasury import verify as check_cents

ARCHIVES = {
    "history": "8b6a6772dcf1be74bf75f8918b41eb918816c28ba96f44d4c89512afdaca448e",
    "treasury": "f28d668f941cb8f1d09254b9b8b2b27fff64eb1d781cbd2a9d1ef9d105289c79",
    "equity": "b47a08b46a32c17db142e985e97f2fb9b523329a6c3c6a85349c5cb0b5d4e140",
    "sector": "3b4c3e4f2e75a469de5b9ba264ffd37581d45c77db57e17a2c97716cb185ce01",
}


def table(source):
    return list(csv.DictReader(io.StringIO(source.decode("utf-8-sig"))))


def compare(name, saved, rebuilt):
    left, right = table(saved), table(rebuilt.read_bytes())
    if not left or len(left)!=len(right) or left[0].keys()!=right[0].keys():
        raise ValueError("Different table shape: "+name)
    for i,(a,b) in enumerate(zip(left,right),2):
        for key in a:
            if a[key]==b[key]:
                continue
            # Standard-library floating-point log/exp can vary by operating system.
            try:
                x,y=Decimal(a[key]),Decimal(b[key])
                near=abs(x-y)<=Decimal("1e-10")*max(1,abs(x),abs(y))
            except InvalidOperation:
                near=False
            if not near:
                raise ValueError(f"{name} line {i}, {key}: {a[key]!r} differs from {b[key]!r}")
    return len(left)


def verify(root, workspace):
    for study, sha in ARCHIVES.items():
        path=root/(study+"-results.zip")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError("Published SHA-256 mismatch: "+path.name)
        target=workspace/study
        with ZipFile(path) as archive:
            # The committed archive hash above authenticates the exact members before extraction.
            archive.extractall(target)
            if study=="history":
                with redirect_stdout(io.StringIO()):
                    replay_btc(target)
                tables={n:compare(n,archive.read(n),target/n) for n in archive.namelist() if n.endswith(".csv")}
                print(f"BTC: {len(tables)} replayed tables, {tables['backtest_summary.csv']} historical scenarios.")
            elif study=="treasury":
                for line in archive.read("SHA256SUMS.txt").decode().splitlines():
                    digest, member=line.split("  ",1)
                    if hashlib.sha256(archive.read(member)).hexdigest()!=digest:
                        raise ValueError("Treasury member hash mismatch: "+member)
                for capture in ("first","final"):
                    rebuilt=workspace/("replay-"+capture)
                    with redirect_stdout(io.StringIO()):
                        replay_bills(target/capture,rebuilt)
                    cases=check_cents(rebuilt)
                    count=compare("cash_benchmark.csv",archive.read("results/cash_benchmark.csv"),rebuilt/"cash_benchmark.csv")
                    if capture=="final":
                        for n in ("auction_rows.csv","annual_dispersion.csv","tenders.csv"):
                            compare(n,archive.read("results/"+n),rebuilt/n)
                    print(f"Treasury {capture}: {count} scenarios match, {cases} direct balances independently verified in cents.")
                receipts=workspace/"receipts"
                with redirect_stdout(io.StringIO()):
                    monitor([target/"first",target/"final"],receipts)
                compare("prospective receipts",archive.read("results/prospective_receipts.csv"),receipts/"prospective_receipts.csv")
            else:
                equity=study=="equity"
                rows=table(archive.read("equity_metrics.csv" if equity else "metrics.csv"))
                labels=[(r["strategy" if equity else "portfolio"],float(r["cagr"])) for r in rows
                        if r["period"]=="holdout" and r["friction_bp" if equity else "bps"]=="5"]
                if len(labels)!=(3 if equity else 5):
                    raise ValueError("Unexpected holdout summary: "+study)
                summary=", ".join(f"{rule} {growth:.2%}" for rule,growth in labels)
                print(f"{study.title()} saved holdout CAGR, 5 bp: {summary}.")
    print("Equity and sector checks cover the released summaries. Source-return replay instructions are in EQUITY.md and SECTOR.md.")


if __name__=="__main__":
    start=perf_counter()
    with TemporaryDirectory(prefix="phase4-audit-") as temp:
        verify(Path(__file__).resolve().parent,Path(temp))
    print(f"Verified four release archives in {perf_counter()-start:.2f}s.")
