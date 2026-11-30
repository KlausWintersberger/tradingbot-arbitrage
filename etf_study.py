"""Offline, point-in-time ETF ranking with separately identified publication and price limitations."""
import argparse
import calendar
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import date,timedelta
from decimal import Decimal as D
import hashlib
import io
import json
import math
from pathlib import Path
import random
import statistics
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from sector_research import rebalance

SECTORS=("XLB","XLE","XLF","XLI","XLK","XLP","XLU","XLV","XLY")
SYMBOLS=(*SECTORS,"SPY")
BALANCES=(100,500,1000,5000,10000)
PERIODS={"development":(200101,201412),"validation":(201501,202512),"later":(202601,202610)}
MODES=("rotation","eventual_returns_diagnostic","equal_sectors","broad","bills")


def serial(ym):
    year,month=divmod(int(ym),100)
    if year<1900 or not 1<=month<=12:
        raise ValueError(f"Invalid month {ym}")
    return year*12+month-1


def yyyymm(idx):
    year,month=divmod(idx,12)
    return year*100+month+1


def decision_cutoff(i):
    year, month=divmod(yyyymm(i-1),100)
    d=date(year,month,calendar.monthrange(year,month)[1])
    while d.weekday()>=5:
        d-=timedelta(days=1)
    return d


@dataclass(frozen=True)
class Return:
    value: float
    available: date


def load_returns(path):
    values={}
    with path.open(encoding="utf-8-sig",newline="") as file:
        for r in csv.DictReader(file):
            ticker=r["ticker"]
            if ticker not in SYMBOLS:
                continue
            i=serial(r["month"])
            k=(i,ticker)
            value=float(r["total_return"])
            available=date.fromisoformat(r["available_date"][:10])
            if not math.isfinite(value) or value<=-1 or available.year*100+available.month<int(r["month"]):
                raise ValueError(f"Implausible return or date {k}")
            if k not in values or values[k].available>available:
                values[k]=Return(value,available)
            elif values[k].available==available and abs(values[k].value-value)>1e-10:
                raise ValueError(f"Conflicting same-day vintages {k}")
    return values


def load_bills(path):
    """Read actual RF past 2025 where included in the supplied public ZIP vintage."""
    bills={}
    with ZipFile(path) as z:
        members=[n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(members)!=1:
            raise ValueError("Expected one US factors CSV")
        rows=csv.reader(io.StringIO(z.read(members[0]).decode("utf-8-sig")))
        for header in rows:
            if [v.strip() for v in header]==["","Mkt-RF","SMB","HML","RF"]:
                break
        else:
            raise ValueError("Missing US monthly factors table")
        for r in rows:
            if not r or not r[0].strip():
                break
            i=serial(r[0].strip())
            rf=float(r[4])
            if not math.isfinite(rf) or rf<=-99.99 or i in bills:
                raise ValueError("Bad RF month")
            bills[i]=rf/100
    return bills


def load_prices(path):
    """Optional actual unadjusted market closes and checked corporate actions for each holding month."""
    if path is None:
        return {}
    prices={}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r["ticker"] not in SYMBOLS:
                continue
            k=(serial(r["month"]),r["ticker"])
            v=tuple(D(r[s]) for s in ("start_close","end_close","shares_per_start_share","cash_dividend_per_start_share"))
            if not all(n.is_finite() for n in v) or min(v[:3])<=0 or v[3]<0 or not r["source"].strip() or k in prices:
                raise ValueError(f"Invalid nominal prices or corporate actions {k}")
            if r.get("corporate_action_review")!="cash_and_integer_splits_only":
                raise ValueError(f"Missing action review or unsupported noncash distribution at {k}")
            # Fractional entitlements from reverse splits/spinoffs need explicit cash-in-lieu terms.
            if v[2]!=v[2].to_integral_value():
                raise ValueError(f"Unsupported non-integral share exchange {k}")
            prices[k]=v
    for (i,t),current in prices.items():
        previous=prices.get((i-1,t))
        if previous and previous[1]!=current[0]:
            raise ValueError(f"Consecutive market closes disagree for {yyyymm(i)} {t}")
    return prices


def select(returns,i,causal):
    cutoff=decision_cutoff(i)
    score=[]
    for t in SECTORS:
        history=[returns.get((h,t)) for h in range(i-12,i-1)]
        if any(x is None for x in history):
            return None,"missing_history"
        if causal and any(x.available>=cutoff for x in history):
            return None,"late_disclosure"
        score.append((math.prod(1+x.value for x in history),t))
    return tuple(t for _,t in sorted(score,key=lambda x:(-x[0],x[1]))[:3]),"ranked"


def coverage(returns,bills,first,last):
    blocks=[]
    for i in range(serial(first),serial(last)+1):
        if i not in bills or any((i,t) not in returns for t in SYMBOLS):
            continue
        if not blocks or i!=blocks[-1][-1]+1:
            blocks.append([])
        blocks[-1].append(i)
    return blocks


def choices(mode,ranks):
    if mode in ("rotation","eventual_returns_diagnostic"):
        return ranks[mode]
    return {"equal_sectors":(SECTORS,"fixed"),"broad":(("SPY",),"fixed"),"bills":((),"fixed")}[mode]


def fractional(returns,bills,dates,mode,targets,cost):
    holdings=[0.]*len(SYMBOLS)
    cash=1.
    rows=[]
    for pos,i in enumerate(dates):
        selected,state=choices(mode,targets[i])
        before=sum(holdings)+cash
        fees=volume=0.
        if selected is not None and selected:
            old=[x/before for x in holdings]
            target=[1/len(selected) if t in selected else 0. for t in SYMBOLS]
            ratio,turn=rebalance(old,target,cost)
            holdings=[before*ratio*w for w in target]
            cash=0.
            volume=turn*before
            fees=volume*cost
        cash_weight=cash/(sum(holdings)+cash)
        holdings=[x*(1+returns[i,t].value) for x,t in zip(holdings,SYMBOLS,strict=True)]
        cash*=1+bills[i]
        if pos==len(dates)-1:
            sale=sum(holdings)
            fees+=sale*cost
            volume+=sale
            cash+=sale*(1-cost)
            holdings=[0.]*len(holdings)
        rows.append((yyyymm(i),(cash+sum(holdings))/before,cash_weight,fees,volume/before,state,bills[i]))
    return rows


def whole(returns,bills,prices,dates,mode,targets,bps,initial):
    # Market closes and per-start-share cash distributions; no fractional dividend reinvestment.
    cash=D(initial)
    h=[0]*len(SYMBOLS)
    rows=[]
    fee_rate=D(bps)/10000
    for pos,i in enumerate(dates):
        px=[prices[i,t] for t in SYMBOLS]
        before=cash+sum(n*p[0] for n,p in zip(h,px))
        selection,state=choices(mode,targets[i])
        volume=fees=D(0)
        if selection:
            target=[1/len(selection) if t in selection else 0. for t in SYMBOLS]
            ratio,_=rebalance([float(n*p[0]/before) for n,p in zip(h,px)],target,float(fee_rate))
            target_per_asset=before*D(str(ratio))/len(selection)
            new=[int(target_per_asset/p[0]) if t in selection else 0 for t,p in zip(SYMBOLS,px)]
            volume=sum(abs(v-old)*p[0] for v,old,p in zip(new,h,px))
            fees=volume*fee_rate
            cash=before-sum(n*p[0] for n,p in zip(new,px))-fees
            if cash<D("-.000001"):
                raise ArithmeticError("Negative cash after whole-share sizing")
            cash=max(cash,D(0))
            h=new
        cash_weight=float(cash/(before-fees))
        cash*=1+D(str(bills[i]))
        cash+=sum(n*p[3] for n,p in zip(h,px))
        h=[old*int(p[2]) for old,p in zip(h,px)]
        value=sum(n*p[1] for n,p in zip(h,px))
        if pos==len(dates)-1:
            fees+=value*fee_rate
            volume+=value
            cash+=value*(1-fee_rate)
            value=D(0)
        rows.append((yyyymm(i),float((cash+value)/before),cash_weight,float(fees/initial),float(volume/before),state,bills[i]))
    return rows


def metrics(rows):
    periods=len(rows)
    peak=value=1.
    dd=0.
    for _,g,*_ in rows:
        value*=g
        peak=max(peak,value)
        dd=min(dd,value/peak-1)
    excess=[r[1]-1-r[6] for r in rows]
    sd=statistics.stdev(excess) if periods>1 else 0
    counts=Counter(r[5] for r in rows)
    return dict(months=periods,multiple=value,compounded_return=value-1,
                cagr=value**(12/periods)-1 if periods>=12 else None,
                annual_vol=statistics.stdev(r[1] for r in rows)*math.sqrt(12) if periods>=12 else None,
                sharpe=statistics.mean(excess)/sd*math.sqrt(12) if sd>1e-12 and periods>=12 else None,
                max_month_end_drawdown=dd,mean_cash_weight=statistics.mean(r[2] for r in rows),
                fees_per_initial_usd=sum(r[3] for r in rows),gross_turnover=sum(r[4] for r in rows),
                decisions_ranked=counts["ranked"],decisions_late=counts["late_disclosure"],
                decisions_missing=counts["missing_history"])


def audit_fractional(returns,bills,dates,mode,bp,expected):
    """Independent calendar-keyed ranking and dollar holdings with a bisection fee solution."""
    balance=D(1)
    assets={t:D(0) for t in SYMBOLS}
    rate=D(bp)/10000
    for idx,i in enumerate(dates):
        selected=()
        if mode in MODES[:2]:
            observations={t:[returns.get((i-lag,t)) for lag in range(2,13)] for t in SECTORS}
            if all(item is not None and (mode!=MODES[0] or item.available<decision_cutoff(i))
                   for items in observations.values() for item in items):
                ranks={t:math.prod(1+D(str(x.value)) for x in items) for t,items in observations.items()}
                selected=sorted(SECTORS,key=lambda t:(-ranks[t],t))[:3]
        elif mode=="broad":
            selected=("SPY",)
        elif mode=="equal_sectors":
            selected=SECTORS
        if selected:
            pretrade=balance+sum(assets.values())
            low,high=D(0),pretrade/len(selected)
            for _ in range(45):
                each=(low+high)/2
                turn=sum(abs((each if t in selected else 0)-x) for t,x in assets.items())
                if each*len(selected)+turn*rate>pretrade:
                    high=each
                else:
                    low=each
            assets={t:(low if t in selected else D(0)) for t in SYMBOLS}
            balance=D(0)
        for t in SYMBOLS:
            assets[t]*=1+D(str(returns[i,t].value))
        balance*=1+D(str(bills[i]))
        aggregate=balance+sum(assets.values())*(1-rate if idx==len(dates)-1 else 1)
        observed=math.prod(row[1] for row in expected[:idx+1])
        if abs(aggregate-D(str(observed)))>D("0.00000001")*max(aggregate,1):
            raise ArithmeticError(f"Independent fractional ledger disagreement at {yyyymm(i)} {mode}")


def paired_interval(active,benchmark):
    n=len(active)
    if n<12 or n!=len(benchmark):
        return None
    differences=[math.log(a[1]/b[1]) for a,b in zip(active,benchmark,strict=True)]
    rng=random.Random(4125)
    def block_sums(length):
        return [sum(differences[(j+k)%n] for k in range(length)) for j in range(n)]
    whole_blocks,remainder=divmod(n,12)
    blocks=block_sums(12)
    tails=block_sums(remainder) if remainder else []
    boot=[]
    for _ in range(5000):
        total=sum(rng.choices(blocks,k=whole_blocks))+(rng.choice(tails) if tails else 0)
        boot.append(math.expm1(12*total/n))
    boot.sort()
    return math.expm1(12*statistics.mean(differences)),boot[124],boot[4874]


def decisions(summaries,intervals):
    """Use only complete preregistered periods, the causal rotation and named benchmarks."""
    checked=[]
    for account,b in (("fractional",1),("whole",500),("whole",1000)):
        for period in ("validation","later"):
            for bp in (5,25):
                rows={r["portfolio"]:r for r in summaries if r["period"]==period and r["account"]==account
                      and r["sizing_balance"]==b and r["bps"]==bp and r["complete_required_period"]}
                for ref in ("broad","equal_sectors"):
                    result=None
                    if "rotation" in rows and ref in rows:
                        result=rows["rotation"]["multiple"]>rows[ref]["multiple"]
                    checked.append(dict(account=account,sizing_balance=b,period=period,bps=bp,
                                        criterion="beat_"+ref,result=result))
                if bp==5 and period=="validation":
                    for ref in ("broad","equal_sectors"):
                        interval=next((i for i in intervals if i["period"]==period and i["account"]==account and
                            i["portfolio"]=="rotation" and i["sizing_balance"]==b and i["bps"]==5 and
                            i["complete_required_period"] and i["reference"]==ref),None)
                        checked.append(dict(account=account,sizing_balance=b,period=period,bps=bp,
                              criterion="positive_lower_bound_vs_"+ref,result=interval["lower_95"]>0 if interval else None))
                    dd=None
                    if "rotation" in rows and "broad" in rows:
                        dd=rows["rotation"]["max_month_end_drawdown"]>=rows["broad"]["max_month_end_drawdown"]
                    checked.append(dict(account=account,sizing_balance=b,period=period,bps=bp,
                                        criterion="drawdown_no_worse_than_broad",result=dd))
    return checked


def analyze(source,billfile,pricefile=None):
    returns=load_returns(source)
    bills=load_bills(billfile)
    prices=load_prices(pricefile)
    summaries=[]; cap=[]; annual=[]; intervals=[]; spans=[]
    for period,bounds in PERIODS.items():
        blocks=coverage(returns,bills,*bounds)
        desired=serial(bounds[1])-serial(bounds[0])+1
        span_months=[i for block in blocks for i in block]
        spans.append(dict(period=period,expected_months=desired,complete_input_months=sum(map(len,blocks)),
                          whole_share_input_months=sum(all((i,t) in prices for t in SYMBOLS) for i in span_months),
                          blocks="|".join(f"{yyyymm(b[0])}-{yyyymm(b[-1])}" for b in blocks)))
        for dates in blocks:
            complete=len(dates)==desired
            targets={i:{mode:select(returns,i,mode=="rotation") for mode in MODES[:2]} for i in dates}
            lots=all((i,t) in prices for i in dates for t in SYMBOLS)
            for bps in (5,25,50):
                for account,balance in [("fractional",1)]+([("whole",b) for b in BALANCES] if lots else []):
                    paths={mode:(fractional(returns,bills,dates,mode,targets,bps/10000) if account=="fractional"
                              else whole(returns,bills,prices,dates,mode,targets,bps,balance)) for mode in MODES}
                    for mode, rows in paths.items():
                        if account=="fractional":
                            audit_fractional(returns,bills,dates,mode,bps,rows)
                        meta=dict(period=period,first=yyyymm(dates[0]),last=yyyymm(dates[-1]),
                                  complete_required_period=complete,account=account,
                                  sizing_balance=balance,bps=bps,portfolio=mode)
                        m=metrics(rows)
                        summaries.append({**meta,**m})
                        for b in BALANCES if account=="fractional" else [balance]:
                            cap.append({**meta,"initial":b,"terminal":b*m["multiple"],"pnl":b*m["compounded_return"],
                                "difference_from_broad":b*(m["multiple"]-math.prod(r[1] for r in paths["broad"])),
                                "difference_from_equal":b*(m["multiple"]-math.prod(r[1] for r in paths["equal_sectors"]))})
                        if bps==5:
                            for year in sorted({r[0]//100 for r in rows}):
                                segment=[r[1] for r in rows if r[0]//100==year]
                                annual.append({**meta,"calendar_year":year,"months_in_year":len(segment),
                                               "compounded_return":math.prod(segment)-1})
                        if period=="validation" and mode in MODES[:2] and len(dates)>=12:
                            for ref in ("broad","equal_sectors"):
                                estimate,lo,hi=paired_interval(rows,paths[ref])
                                intervals.append({**meta,"reference":ref,"relative_annual":estimate,
                                                  "lower_95":lo,"upper_95":hi})
    source_coverage=[]
    for ticker in SYMBOLS:
        obs=sorted((i,r) for (i,t),r in returns.items() if t==ticker)
        ages=[]
        for i,item in obs:
            y,m=divmod(yyyymm(i),100)
            last=date(y,m,calendar.monthrange(y,m)[1])
            ages.append((item.available-last).days)
        source_coverage.append(dict(ticker=ticker,months=len(obs),first=yyyymm(obs[0][0]) if obs else None,
            last=yyyymm(obs[-1][0]) if obs else None,median_publication_lag_days=statistics.median(ages) if ages else None,
            max_publication_lag_days=max(ages) if ages else None))
    return {"summary.csv":summaries,"capital.csv":cap,"calendar.csv":annual,
            "intervals.csv":intervals,"coverage.csv":spans,"source_coverage.csv":source_coverage,
            "gate.csv":decisions(summaries,intervals)}


def write(tables,path,inputs):
    path.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(path,"w") as z:
        for name,rows in tables.items():
            if rows:
                buf=io.StringIO(newline="")
                w=csv.DictWriter(buf,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
                z.writestr(ZipInfo(name,(2026,11,30,0,0,0)),buf.getvalue(),compress_type=ZIP_DEFLATED)
        hashes={label:hashlib.sha256(f.read_bytes()).hexdigest() for label,f in inputs.items() if f}
        z.writestr(ZipInfo("input_hashes.json",(2026,11,30,0,0,0)),json.dumps(hashes,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("monthly",type=Path)
    cli.add_argument("factors_zip",type=Path)
    cli.add_argument("--prices",type=Path)
    cli.add_argument("--out",type=Path,default=Path("exports/etf-results.zip"))
    args=cli.parse_args()
    tables=analyze(args.monthly,args.factors_zip,args.prices)
    write(tables,args.out,dict(monthly=args.monthly,factors=args.factors_zip,prices=args.prices))
    print(json.dumps(tables["coverage.csv"],indent=2))
