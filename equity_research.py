"""Replay the preregistered long-only US equity versus Treasury-bill experiment."""
import argparse
import csv
import hashlib
import io
import json
import math
import random
import statistics
import zipfile
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

SOURCE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_CSV.zip"
BALANCES = (100, 500, 1000, 5000, 10000)
PERIODS = {"development": (200001, 201412), "holdout": (201501, 202512)}


@dataclass(frozen=True)
class Month:
    date: int
    market: float
    bill: float


def next_month(date):
    return date + 89 if date % 100 == 12 else date + 1


def validate(months):
    expected = 199801
    for m in months:
        if m.date != expected:
            raise ValueError(f"Expected month {expected}, found {m.date}")
        if not all(math.isfinite(x) and x > -1 for x in (m.market, m.bill)):
            raise ValueError(f"Invalid return at {m.date}")
        expected = next_month(expected)
    if expected != 202601:
        raise ValueError("Input must cover January 1998 through December 2025")


def load(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            files = [member for member in z.infolist() if member.filename.lower().endswith(".csv")]
            if len(files) != 1 or files[0].file_size > 2_000_000:
                raise ValueError("Unexpected factor archive contents")
            rows = csv.reader(io.StringIO(z.read(files[0]).decode("utf-8-sig", errors="strict")))
            for header in rows:
                if header and header[0].strip() == "" and [h.strip() for h in header[1:]] == ["Mkt-RF","SMB","HML","RF"]:
                    break
            else:
                raise ValueError("Missing monthly market and bill columns")
            months = []
            for row in rows:
                if not row or not row[0].strip():
                    if months:
                        break
                    continue
                key = row[0].strip()
                if not key.isdigit() or len(key) != 6:
                    raise ValueError("Unexpected line in monthly data")
                if not 199801 <= int(key) <= 202512:
                    continue
                excess, bill = float(row[1]), float(row[4])
                if min(excess,bill) <= -99.99:
                    raise ValueError(f"Missing French return in {key}")
                months.append(Month(int(key), (excess+bill)/100, bill/100))
    else:
        with path.open(encoding="utf-8",newline="") as table:
            months = [Month(int(r["yyyymm"]),float(r["market_return"]),float(r["bill_return"])) for r in csv.DictReader(table)]
    validate(months)
    return months


def signals(months):
    weights = {}
    for i in range(13,len(months)):
        observed = months[i-13:i-1]
        weights[months[i].date] = int(math.prod(1+m.market for m in observed) > math.prod(1+m.bill for m in observed))
    return weights


def replay(months, weights, mode, bounds, friction_bp):
    sample = [m for m in months if bounds[0] <= m.date <= bounds[1]]
    cost = friction_bp / 10000
    prev = None
    path = []
    for i,m in enumerate(sample):
        weight = weights[m.date] if mode == "trend" else int(mode == "passive")
        switch = int(prev != weight)
        liquidate = int(i == len(sample)-1)
        funding_return = m.market if weight else m.bill
        annual_expense = .0003 if weight else .001
        growth = (1+funding_return)*(1-annual_expense)**(1/12)*(1-cost)**(switch+liquidate)
        path.append(dict(yyyymm=m.date,equity_weight=weight,transitions=switch+liquidate,
                         net_return=growth-1,bill_return=m.bill))
        prev = weight
    return path


def metric(path):
    returns = [x["net_return"] for x in path]
    excess = [x["net_return"]-x["bill_return"] for x in path]
    years = len(path)/12
    wealth = peak = 1.
    dd = 0.
    for r in returns:
        wealth *= 1+r
        peak = max(peak,wealth)
        dd = min(dd, wealth/peak-1)
    sigma = statistics.stdev(excess)
    return dict(months=len(path),multiple=wealth,cagr=wealth**(1/years)-1,
                annual_volatility=statistics.stdev(returns)*math.sqrt(12),
                sharpe=statistics.mean(excess)/sigma*math.sqrt(12) if sigma else None,
                max_month_end_drawdown=dd,equity_time=statistics.mean(x["equity_weight"] for x in path),
                transitions=sum(x["transitions"] for x in path))


def relative_interval(timing, passive):
    dif = [math.log1p(a["net_return"])-math.log1p(b["net_return"]) for a,b in zip(timing,passive,strict=True)]
    rng = random.Random(4102)
    block = 12
    n = len(dif)
    if n % block:
        raise ValueError("Preregistered complete-year periods required")
    sums = [sum(dif[(start+i)%n] for i in range(block)) for start in range(n)]
    draws = sorted(math.expm1(sum(rng.choices(sums,k=n//block))*12/n) for _ in range(5000))
    return math.expm1(statistics.mean(dif)*12), draws[124], draws[4874]


def write_csv(path,rows):
    with path.open("w",newline="",encoding="utf-8") as stream:
        out=csv.DictWriter(stream,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def verify_ending_values(out):
    """Independent decimal cash ledger using calendar keys for every lagged observation."""
    with (out/"equity_inputs.csv").open(encoding="utf-8",newline="") as f:
        calendar = {}
        for row in csv.DictReader(f):
            year, month = divmod(int(row["yyyymm"]),100)
            calendar[year*12+month-1]=(Decimal(row["market_return"]),Decimal(row["bill_return"]))
    adjustments=[(Decimal(1)-Decimal(s))**(Decimal(1)/12) for s in (".001",".0003")]
    with (out/"equity_metrics.csv").open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            wealth=Decimal(1)
            charge=Decimal(row["friction_bp"])/10000
            first, last=PERIODS[row["period"]]
            held=None
            for serial,(market,bill) in calendar.items():
                year,m=divmod(serial,12)
                if not first<=100*year+m+1<=last:
                    continue
                if row["strategy"]=="trend":
                    stock_index=bill_index=Decimal(1)
                    for lag in range(2,14):
                        historical=calendar[serial-lag]
                        stock_index *= 1+historical[0]
                        bill_index *= 1+historical[1]
                    target=int(stock_index>bill_index)
                else:
                    target=int(row["strategy"]=="passive")
                if target!=held:
                    wealth-=charge*wealth
                wealth *= (1+(market if target else bill))*adjustments[target]
                held=target
            wealth-=charge*wealth
            if abs(wealth-Decimal(row["multiple"]))>Decimal(".000000001"):
                raise ValueError(f"Independent ending wealth check failed: {row['period']} {row['strategy']}")


def analyze(source,out):
    months=load(source)
    out.mkdir(parents=True,exist_ok=True)
    inputs=out/"equity_inputs.csv"
    # A normalized replay source may already live at the desired destination.
    if source.resolve()!=inputs.resolve():
        write_csv(inputs,[dict(yyyymm=m.date,market_return=f"{m.market:.6f}",bill_return=f"{m.bill:.6f}") for m in months])
    # Both source routes use the same decimal inputs so exports reproduce exactly.
    months=load(inputs)
    weights=signals(months)
    summaries, capital, annual, chronology, inference = [],[],[],[],[]
    for period,bounds in PERIODS.items():
        for bp in (0,5,25):
            paths={mode:replay(months,weights,mode,bounds,bp) for mode in ("trend","passive","bills")}
            stats={mode:metric(path) for mode,path in paths.items()}
            for mode,res in stats.items():
                desc=dict(period=period,friction_bp=bp,strategy=mode)
                summaries.append({**desc,**res})
                for start in BALANCES:
                    capital.append({**desc,"initial_usd":start,"ending_usd":start*res["multiple"],
                                    "pnl_usd":start*(res["multiple"]-1),
                                    "vs_passive_usd":start*(res["multiple"]-stats["passive"]["multiple"])})
                if bp==5:
                    chronology.extend({**desc,**record} for record in paths[mode])
                    for year in range(bounds[0]//100,bounds[1]//100+1):
                        yearly=[x for x in paths[mode] if x["yyyymm"]//100==year]
                        annual.append({**desc,"calendar_year":year,"net_return":math.prod(1+x["net_return"] for x in yearly)-1})
            estimate,low,high=relative_interval(paths["trend"],paths["passive"])
            inference.append(dict(period=period,friction_bp=bp,annual_geometric_relative=estimate,
                                  bootstrap_95_low=low,bootstrap_95_high=high))
    for filename,rows in (("metrics",summaries),("capital",capital),("years",annual),
                          ("monthly",chronology),("intervals",inference)):
        write_csv(out/("equity_"+filename+".csv"),rows)
    verify_ending_values(out)
    if source.suffix.lower()==".zip":
        (out/"equity_source.json").write_text(json.dumps(dict(
            url=SOURCE,zip_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            input_sha256=hashlib.sha256(inputs.read_bytes()).hexdigest(),months=len(months),
            first=months[0].date,last=months[-1].date),indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path,help="Official US factors ZIP or the normalized monthly inputs CSV")
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    analyze(args.source,args.out)
