"""Replay actual Treasury four-week bill auction results with a strictly causal tender size."""
import argparse
from calendar import monthrange
import csv
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal as D, ROUND_CEILING
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median

from treasury_fetch import CURRENT, END, LEGACY, START

CENT = D(".01")
FACE = D(100)
BALANCES = (100, 500, 1000, 5000, 10000)
CUTOFF = date(2026, 11, 29)


@dataclass(frozen=True)
class Auction:
    cusip: str
    auction: date
    issue: date
    maturity: date
    price_per_100: D


def field(row, *names):
    for name in names:
        value = row.get(name)
        if value is not None and str(value).strip().lower() not in ("null", "n/a", ""):
            return str(value).strip()
    return None


def is_four_week(row):
    if str(row.get("security_type")).lower() != "bill":
        return False
    # The updated dataset's description is the labelled term; "security_term" may instead count days.
    term = field(row,"security_desc","security_term") or ""
    term = term.upper().replace("-"," ").split()
    return len(term)>=2 and term[:2] in (["4","WEEK"],["4","WEEKS"])


def collect_rows(directory):
    manifest = json.loads((directory/"source.json").read_text(encoding="utf-8"))
    merged, sources, record_dates, discounted = {}, {}, {}, {}
    skipped_unpublished = 0
    for part in manifest["pages"]:
        raw = gzip.decompress((directory/part["file"]).read_bytes())
        if hashlib.sha256(raw).hexdigest()!=part["sha256_raw"]:
            raise ValueError("Response checksum mismatch")
        payload=json.loads(raw)["data"]
        if len(payload)!=part["rows"]:
            raise ValueError("Response row count mismatch")
        for row in payload:
            if not is_four_week(row):
                continue
            cmb = field(row, "cash_management_bill_cmb", "cash_management_bill", "cmb_ind")
            if cmb is None:
                raise ValueError("Unknown cash management classification: "+str(row["cusip"]))
            if cmb.lower() in ("yes","y","true","1"):
                continue
            if cmb.lower() not in ("no","n","false","0"):
                raise ValueError("Unrecognized cash management classification: "+cmb)
            raw_price = field(row,"price_per100","price_per_100","high_price","auction_price")
            if raw_price is None:
                skipped_unpublished+=1
                continue
            auction = date.fromisoformat(field(row,"auction_date","comp_auction_close_date"))
            issue = date.fromisoformat(field(row,"issue_date"))
            maturity = date.fromisoformat(field(row,"maturity_date"))
            price = D(raw_price)
            bill = Auction(row["cusip"],auction,issue,maturity,price)
            # Four-week is an official auction category. Holiday and calendar transitions can
            # have irregular actual day counts, which are checked against the published rate.
            if not (auction<=issue<maturity and D(0)<price<=FACE):
                raise ValueError(f"Unexpected bill dates, price or term: {bill}")
            key=(bill.cusip,auction)
            if key in merged and merged[key]!=bill:
                raise ValueError(f"Conflicting releases: {key}")
            merged[key]=bill
            sources.setdefault(key,set()).add(part["endpoint"])
            record_dates.setdefault(key,set()).add(row["record_date"])
            discount=field(row,"high_discnt_rate","high_discount_rate","high_disc_rate","high_rate")
            if discount is not None:
                est=100-D(discount)*D((maturity-issue).days)/360
                if abs(est-price)>D(".000005"):
                    raise ValueError(f"Bill price disagrees with discount rate: {key} {price} vs {est}")
                discounted[key]=discount
    if not merged:
        raise ValueError("No eligible auction prices found")
    auctions = sorted(merged.values(),key=lambda b:(b.auction,b.cusip))
    # Two regular eligible bills on the same day would require a new choice rule.
    if len({b.auction for b in auctions}) != len(auctions):
        raise ValueError("Ambiguous regular four-week auction on the same date")
    rows=[]
    for b in auctions:
        k=(b.cusip,b.auction)
        rows.append(dict(**asdict(b), discount_pct=discounted.get(k), sources="|".join(sorted(sources[k])),
                         record_dates="|".join(sorted(record_dates[k]))))
    return manifest, auctions, rows, skipped_unpublished


def simulate(bills, start, end, initial, fee=D(0), tax=D(0)):
    cash = D(initial)
    free = start-timedelta(days=1)
    invested_days = D(0)
    equity_days = D(0)
    last_account_date = start
    peak = cash
    max_drawdown = D(0)
    ledger = []
    for b in bills:
        if b.auction<start or b.auction<=free or b.maturity>end:
            continue
        n = int((cash-fee)//FACE)
        if n<=0:
            continue
        actual_price = (b.price_per_100*n).quantize(CENT,rounding=ROUND_CEILING)
        face = FACE*n
        interest = face-actual_price
        haircut = (tax*interest).quantize(CENT,rounding=ROUND_CEILING)
        after = cash+interest-fee-haircut
        equity_days += cash*(b.maturity-last_account_date).days-fee*(b.maturity-b.issue).days
        invested_days += actual_price*(b.maturity-b.issue).days
        max_drawdown=max(max_drawdown,peak-(cash-fee),peak-after)
        peak=max(peak,after)
        ledger.append(dict(cusip=b.cusip,auction=b.auction,issue=b.issue,maturity=b.maturity,
                           starting_cash=cash,face=face,purchase_debit=actual_price,fee=fee,tax=haircut,
                           interest=interest,net=after-cash,ending_cash=after))
        free=b.maturity
        last_account_date=b.maturity
        cash=after
    days=(end+timedelta(days=1)-start).days
    equity_days += cash*(end+timedelta(days=1)-last_account_date).days
    holding=[(r["maturity"]-r["issue"]).days for r in ledger]
    growth=cash/D(initial)
    return dict(from_date=start,through_date=end,initial=initial,end_cash=cash,net=cash-D(initial),
                purchases=len(ledger),return_fraction=growth-1,cagr=float(growth)**(365.25/days)-1,
                invested_fraction=invested_days/equity_days if equity_days else None,
                min_hold_days=min(holding,default=None),max_hold_days=max(holding,default=None),
                max_cost_basis_drawdown=max_drawdown,zero_interest_benchmark_net=D(0)),ledger


def write_csv(path, rows):
    with path.open("w",newline="",encoding="utf-8") as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def analyze(directory, output):
    manifest,bills,rows,skipped=collect_rows(directory)
    output.mkdir(parents=True,exist_ok=True)
    write_csv(output/"auction_rows.csv",rows)
    important={LEGACY,CURRENT}
    duplicate_count=sum(x["sources"].count("|")>0 for x in rows)
    coverage=dict(first_auction=str(bills[0].auction),last_auction=str(bills[-1].auction),
                  distinct_auctions=len(bills),cross_schema_verified=duplicate_count,
                  no_final_price=skipped,discount_price_checks=sum(r["discount_pct"] is not None for r in rows),
                  endpoints_present=sorted(important.intersection(s for r in rows for s in r["sources"].split("|"))),
                  observed_utc=manifest["end_utc"],mode=manifest["mode"])
    if manifest["mode"]=="history":
        months={b.auction.strftime("%Y-%m") for b in bills}
        coverage["missing_months"]=[f"{year:04d}-{month:02d}" for year in range(2015,2027)
            for month in range(1,13) if date(year,month,monthrange(year,month)[1])<=CUTOFF and f"{year:04d}-{month:02d}" not in months]
        if coverage["missing_months"]:
            raise ValueError("Missing auction months: "+str(coverage["missing_months"]))
        periods=[("initial_2015_2020",date(2015,1,1),date(2020,12,31)),
                 ("held_out_2021_2025",date(2021,1,1),date(2025,12,31)),
                 ("recent_2026",date(2026,1,1),CUTOFF)]
        periods += [(str(y), date(y,1,1),date(y,12,31)) for y in range(2015,2026)]
        summary, ledger = [], []
        for name,start,end in periods:
            for capital in BALANCES:
                for case,fee,tax in [("direct",D(0),D(0)),("fee_1",D(1),D(0)),("tax_24pct",D(0),D(".24"))]:
                    result,positions=simulate(bills,start,end,capital,fee,tax)
                    summary.append(dict(period=name,case=case,**result))
                    if case=="direct" and name in {"initial_2015_2020","held_out_2021_2025","recent_2026"}:
                        ledger.extend(dict(period=name,initial=capital,**r) for r in positions)
        write_csv(output/"cash_benchmark.csv",summary)
        write_csv(output/"tenders.csv",ledger)
        dispersion=[]
        for capital in BALANCES:
            sample=[r["return_fraction"] for r in summary
                    if r["period"].isdigit() and r["case"]=="direct" and r["initial"]==capital]
            dispersion.append(dict(initial=capital,calendar_years=len(sample),positive_years=sum(r>0 for r in sample),
                                   min_year_return=min(sample),median_year_return=median(sample),max_year_return=max(sample)))
        write_csv(output/"annual_dispersion.csv",dispersion)
    (output/"coverage.json").write_text(json.dumps(coverage,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(coverage))


def monitor(directories, output):
    """Track vintages of a CUSIP/auction. Old rows returned by many polls count once."""
    snapshots=[]
    for directory in directories:
        manifest, bills, _, _ = collect_rows(directory)
        received=datetime.fromisoformat(manifest["end_utc"])
        if not START<=received<END:
            raise ValueError("Snapshot is outside the fixed prospective window")
        snapshots.append((received,manifest["mode"],bills))
    seen, report, all_receipts = {}, [], set()
    for received, mode, bills in sorted(snapshots,key=lambda x:x[0]):
        if received in all_receipts:
            raise ValueError("Duplicate snapshot receipt")
        all_receipts.add(received)
        new = revised = 0
        for b in bills:
            key = (b.cusip,b.auction)
            if b.auction<START.date() or b.auction>received.date():
                continue
            if key in seen:
                revised += b!=seen[key]
            else:
                new+=1
            seen[key]=b
        report.append(dict(received_utc=received.isoformat(),mode=mode,rows_in_snapshot=len(bills),
            newly_seen_campaign_auctions=new,revised_campaign_auctions=revised,cumulative_distinct=len(seen)))
    output.mkdir(parents=True,exist_ok=True)
    write_csv(output/"prospective_receipts.csv",report)
    print(f"{len(report)} snapshot(s), {len(seen)} distinct auction(s) dated inside campaign")


if __name__ == "__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory",type=Path)
    args.add_argument("--out",type=Path,required=True)
    args.add_argument("--compare",type=Path,nargs="*",default=None,help="track additional dated snapshot folders")
    ns=args.parse_args()
    if ns.compare is None:
        analyze(ns.directory,ns.out)
    else:
        monitor([ns.directory,*ns.compare],ns.out)
