"""Long-only industry momentum versus diversified portfolios, using only local French ZIPs."""
import argparse
from collections import Counter
import csv
from decimal import Decimal
import hashlib
import io
import json
import math
from pathlib import Path
import random
import statistics
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from equity_research import BALANCES, PERIODS, SOURCE as FACTORS_URL, load as load_factors, next_month

INDUSTRIES_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/12_Industry_Portfolios_CSV.zip"
MODES = ("top3","equal_weight","buy_hold_12","broad","bills")


def industries(source):
    with ZipFile(source) as z:
        members = [m for m in z.infolist() if m.filename.lower().endswith(".csv")]
        if len(members)!=1 or members[0].file_size>5_000_000:
            raise ValueError("Unexpected industry ZIP contents")
        lines = iter(z.read(members[0]).decode("utf-8-sig").splitlines())
    for line in lines:
        key = " ".join(line.lower().split())
        if "average value weighted returns" in key and "monthly" in key:
            break
    else:
        raise ValueError("Missing value-weighted monthly table")
    records = csv.reader(lines)
    header = next(records)
    names = [tag.strip() for tag in header[1:]]
    if header[0].strip() or len(names)!=12 or len(set(names))!=12 or any(not name for name in names):
        raise ValueError("Expected 12 unique industry names")
    values = {}
    expected = 199801
    for row in records:
        if not row or not row[0].strip():
            break
        date = int(row[0])
        if not 199801 <= date <= 202512:
            continue
        if len(row)!=13 or date!=expected:
            raise ValueError(f"Malformed row or missing month near {date}")
        percentages = [float(s) for s in row[1:]]
        if any(not math.isfinite(r) or r<=-99.99 for r in percentages):
            raise ValueError(f"Missing/invalid industry return in {date}")
        values[date] = [r/100 for r in percentages]
        expected = next_month(expected)
    if expected!=202601:
        raise ValueError("Industry data incomplete at end of evaluation")
    return names, values


def rank_signals(names, dates, monthly):
    result = {}
    for i in range(12,len(dates)):
        history = [monthly[d] for d in dates[i-12:i-1]]
        scores = [math.prod(1+m[j] for m in history) for j in range(len(names))]
        winners = sorted(range(len(names)),key=lambda j:(-scores[j],names[j]))[:3]
        result[dates[i]] = [1/3 if j in winners else 0. for j in range(len(names))]
    return result


def rebalance(prev, target, cost):
    """Post-fee wealth + proportional costs of every buy and sale = initial wealth."""
    if cost == 0 or prev == target:
        return 1.,sum(abs(a-b) for a,b in zip(prev,target,strict=True))
    def turnover(ratio):
        return sum(abs(ratio*b-a) for a,b in zip(prev,target,strict=True))
    # For costs below one, the RHS is a contraction (Lipschitz constant <= cost).
    ratio=1.
    for _ in range(20):
        new=1-cost*turnover(ratio)
        if abs(new-ratio)<1e-15:
            return new,turnover(new)
        ratio=new
    raise ArithmeticError("Rebalance failed to converge")


def simulate(mode, monthly, market, scores, bounds, bps):
    n = 12 if mode in MODES[:3] else 1
    prev = [0.]*n
    dates = [d for d in sorted(monthly) if bounds[0]<=d<=bounds[1]]
    cost = bps/10000
    expense = .0003 if mode=="broad" else .001
    drags = (1-expense)**(1/12)
    rows = []
    for i,d in enumerate(dates):
        if mode=="top3":
            target=scores[d]
        elif mode=="buy_hold_12" and i:
            target=prev
        else:
            target=[1/n]*n
        ratio,turnover=rebalance(prev,target,cost)
        factors=monthly[d] if n==12 else [market[d].market if mode=="broad" else market[d].bill]
        drift = [x*(1+r) for x,r in zip(target,factors,strict=True)]
        gross=sum(drift)
        prev=[x/gross for x in drift]
        value=ratio*gross*drags
        if i==len(dates)-1:
            turnover+=value
            value*=1-cost
        rows.append(dict(date=d,growth=value,rf=market[d].bill,turnover=turnover,
                         max_weight=max(target),held=tuple(i for i,w in enumerate(target) if w>0)))
    return rows


def metrics(rows):
    growth=[r["growth"] for r in rows]
    excess=[r["growth"]-1-r["rf"] for r in rows]
    multiple=peak=1.
    dd=0.
    for g in growth:
        multiple*=g
        peak=max(peak,multiple)
        dd=min(dd,multiple/peak-1)
    years=len(rows)/12
    sigma=statistics.stdev(excess)
    return dict(months=len(rows),multiple=multiple,cagr=multiple**(1/years)-1,
                vol_annual=statistics.stdev(growth)*math.sqrt(12),
                excess_sharpe=statistics.mean(excess)*math.sqrt(12)/sigma if sigma>0 else None,
                max_month_end_drawdown=dd,annual_turnover=sum(r["turnover"] for r in rows)/years,
                max_target_weight=max(r["max_weight"] for r in rows))


def relative(left,right):
    gaps=[math.log(a["growth"]/b["growth"]) for a,b in zip(left,right,strict=True)]
    n=len(gaps)
    if n%12 or not n:
        raise ValueError("Use complete years")
    block_sums=[sum(gaps[(j+k)%n] for k in range(12)) for j in range(n)]
    rng=random.Random(4114)
    samples=sorted(math.expm1(sum(rng.choices(block_sums,k=n//12))*12/n) for _ in range(5000))
    return math.expm1(statistics.mean(gaps)*12),samples[124],samples[4874]


def audit_rotation(monthly,names,bounds,bps,expected):
    """Independent dollar ledger with calendar-keyed signals and bisection for trading fees."""
    one=Decimal(1)
    costs=Decimal(bps)/10000
    drag=Decimal(".999")**(one/12)
    allocations=[Decimal(0)]*12
    cash=one
    calendar={12*(d//100)+(d%100)-1:[Decimal(str(r)) for r in values] for d,values in monthly.items()}
    for d in sorted(monthly):
        if not bounds[0]<=d<=bounds[1]:
            continue
        serial=12*(d//100)+(d%100)-1
        ranks=[math.prod(one+calendar[serial-lag][j] for lag in range(2,13)) for j in range(12)]
        winners=sorted(range(12),key=lambda j:(-ranks[j],names[j]))[:3]
        balance=cash+sum(allocations)
        low,high=Decimal(0),balance/3
        for _ in range(56):
            stake=(low+high)/2
            fee=costs*sum(abs((stake if j in winners else 0)-v) for j,v in enumerate(allocations))
            if 3*stake+fee>balance:
                high=stake
            else:
                low=stake
        allocations=[low*(one+calendar[serial][j])*drag if j in winners else Decimal(0) for j in range(12)]
        cash=Decimal(0)
    terminal=sum(allocations)*(one-costs)
    if abs(terminal-Decimal(str(expected)))>Decimal(".000000001"):
        raise ValueError("Independent rotation ledger mismatch")


def aggregate(industry_source,factors_source):
    names,monthly=industries(industry_source)
    market={m.date:m for m in load_factors(factors_source)}
    if set(market)!=set(monthly):
        raise ValueError("Factor and industry months differ")
    scores=rank_signals(names,sorted(monthly),monthly)
    summary,capital,calendars,intervals,concentration=[],[],[],[],[]
    for period,bounds in PERIODS.items():
        for bp in (5,25,50):
            paths={mode:simulate(mode,monthly,market,scores,bounds,bp) for mode in MODES}
            stats={mode:metrics(path) for mode,path in paths.items()}
            audit_rotation(monthly,names,bounds,bp,stats["top3"]["multiple"])
            for mode,rows in paths.items():
                prefix=dict(period=period,bps=bp,portfolio=mode)
                res=stats[mode]
                summary.append({**prefix,**res})
                for start in BALANCES:
                    capital.append({**prefix,"initial":start,"ending":start*res["multiple"],
                            "profit":start*(res["multiple"]-1),"vs_broad":start*(res["multiple"]-stats["broad"]["multiple"]),
                            "vs_equal_weight":start*(res["multiple"]-stats["equal_weight"]["multiple"])})
                if bp==5:
                    for year in range(bounds[0]//100,bounds[1]//100+1):
                        subset=[r for r in rows if r["date"]//100==year]
                        calendars.append({**prefix,"year":year,"net_return":math.prod(r["growth"] for r in subset)-1})
            if bp==5:
                counts=Counter(j for r in paths["top3"] for j in r["held"])
                for j,name in enumerate(names):
                    concentration.append(dict(period=period,industry=name,months_selected=counts[j],months=len(paths["top3"])))
            if period=="holdout":
                for mode in ("broad","equal_weight"):
                    value,lo,hi=relative(paths["top3"],paths[mode])
                    intervals.append(dict(period=period,bps=bp,benchmark=mode,annual_relative=value,low_95=lo,high_95=hi))
    return {"metrics.csv":summary,"capital.csv":capital,"calendar.csv":calendars,
            "intervals.csv":intervals,"concentration.csv":concentration}


def write(path,industry_source,factors_source):
    tables=aggregate(industry_source,factors_source)
    raw={}
    for name,rows in tables.items():
        data=io.StringIO(newline="")
        writer=csv.DictWriter(data,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        raw[name]=data.getvalue()
    sources={url:hashlib.sha256(f.read_bytes()).hexdigest() for url,f in (
        (INDUSTRIES_URL,industry_source),(FACTORS_URL,factors_source))}
    raw["sources.json"]=json.dumps(sources,sort_keys=True,indent=2)+"\n"
    path.parent.mkdir(exist_ok=True,parents=True)
    with ZipFile(path,"w") as z:
        for name,body in sorted(raw.items()):
            z.writestr(ZipInfo(name,(2026,11,30,0,0,0)),body,compress_type=ZIP_DEFLATED)
    return tables


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("industries",type=Path)
    parser.add_argument("factors",type=Path)
    parser.add_argument("--out",type=Path,default=Path("exports/sector-results.zip"))
    args=parser.parse_args()
    tables=write(args.out,args.industries,args.factors)
    for row in tables["metrics.csv"]:
        if row["period"]=="holdout" and row["bps"]==5:
            print(row)
    for row in tables["intervals.csv"]:
        print(row)
