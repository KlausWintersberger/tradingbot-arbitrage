"""Offline historical simulation with a frozen signal, cash accounting and paired uncertainty."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_DOWN
import csv
import gzip
import hashlib
import io
import json
import math
import random
from statistics import fmean, stdev

from history_research import START, TERMINAL

FOLDS = (("development", date(2018,1,1),date(2022,1,1)),
         ("forward_2022",date(2022,1,1),date(2023,1,1)),("forward_2023",date(2023,1,1),date(2024,1,1)),
         ("forward_2024",date(2024,1,1),date(2025,1,1)),("holdout",date(2025,1,1),TERMINAL))
COSTS = {"favorable": (40, 5), "baseline": (60, 10), "adverse": (120, 25)}
CAPITAL = (100,500,1000,5000,10000)
MODELS = ("cash","passive_btc","trend90","reversal7")
YEAR = 365.25


@dataclass(frozen=True)
class Bar:
    day: date
    op: D
    close: D
    volume: D


def load_bars(out):
    raw = gzip.decompress((out/"btc_usd_daily.csv.gz").read_bytes())
    provenance = json.loads((out/"provenance.json").read_text(encoding="utf-8"))
    if hashlib.sha256(raw).hexdigest() != provenance["daily_csv_sha256"]:
        raise ValueError("Daily CSV digest differs from provenance")
    bars=[]
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        d=date.fromisoformat(r["date"])
        o,h,l,c,v=map(D,(r[k] for k in ("open","high","low","close","volume_btc")))
        if d != START+timedelta(days=len(bars)) or not (0<l<=min(o,c)<=max(o,c)<=h and v>0):
            raise ValueError("Invalid daily data")
        bars.append(Bar(d,o,c,v))
    if not bars or bars[-1].day != TERMINAL:
        raise ValueError("Incomplete history")
    return bars


def target(bars,i,model):
    """Called at Monday open. Index i-2 is Saturday's close."""
    length={"trend90":90,"reversal7":7}[model]
    if i < length+1:
        raise ValueError("Insufficient past prices")
    prior=[b.close for b in bars[i-length-1:i-1]]
    scaled=prior[-1]*length
    return scaled>sum(prior) if model=="trend90" else scaled<sum(prior)


def transact(bar,buy,qty,cash,fee_bps,slip_bps):
    adverse=D(slip_bps)/10000
    rate=D(fee_bps)/10000
    price=bar.op*(1+adverse if buy else 1-adverse)
    units=(cash/(price*(1+rate))).quantize(D(".00000001"),rounding=ROUND_DOWN) if buy else qty
    notional=units*price
    if units<=0 or notional<1:
        return qty,cash,None
    fee=notional*rate
    signed=units if buy else -units
    cash=cash-signed*price-fee
    qty+=signed
    if cash<0 or qty<0:
        raise ValueError("Underfunded transaction")
    return qty,cash,dict(day=bar.day.isoformat(),side="buy" if buy else "sell",qty=units,
                         reference_open=bar.op,price=price,fee_usd=fee,notional_usd=notional,
                         fraction_daily_volume=units/bar.volume)


def simulate(bars,first,last,model,capital,fee_bps,slip_bps):
    if not (0<=first<last<len(bars)):
        raise ValueError("Invalid fold bounds")
    qty,cash=D(0),D(capital)
    marks=[float(cash)]
    fills=[]
    invested=0
    utilization=0.0
    holding=[]
    entered=None
    for i in range(first,last):
        bar=bars[i]
        desired=bool(qty)
        if model=="passive_btc":
            desired=True
        elif model!="cash" and bar.day.weekday()==0:
            desired=target(bars,i,model)
        if desired != bool(qty):
            qty,cash,trade=transact(bar,desired,qty,cash,fee_bps,slip_bps)
            if trade:
                fills.append(trade)
                if desired:
                    entered=i
                else:
                    holding.append(i-entered)
                    entered=None
        invested+=int(bool(qty))
        value=cash+qty*bar.op
        utilization+=float(qty*bar.op/value) if value else 0
        marks.append(float(cash+qty*bars[i+1].op))
    if qty:
        qty,cash,trade=transact(bars[last],False,qty,cash,fee_bps,slip_bps)
        if trade:
            fills.append(trade)
            holding.append(last-entered)
        # An unsellable residual has zero liquidation proceeds in this experiment.
        marks[-1]=float(cash)
    if cash<=0:
        raise ValueError("Zero equity precludes finite log-return inference")
    # Verify the complete cash-flow ledger independently of the strategy's position state.
    recomputed=D(capital)+sum((t["notional_usd"] if t["side"]=="sell" else -t["notional_usd"])-t["fee_usd"] for t in fills)
    if abs(recomputed-cash)>D(".00000001"):
        raise ValueError("Ledger failed cash reconciliation")
    ratios=[b/a-1 for a,b in zip(marks,marks[1:])]
    peak=marks[0]
    worst=0.
    for mark in marks:
        peak=max(peak,mark)
        worst=max(worst,1-mark/peak)
    n=last-first
    vol=stdev(ratios)*math.sqrt(YEAR) if n>1 else 0
    mean=fmean(ratios)*YEAR
    return dict(final_usd=float(cash),profit_usd=float(cash-D(capital)),net_return=float(cash/D(capital)-1),
                cagr=float(cash/D(capital))**(YEAR/n)-1,annual_volatility=vol,
                sharpe_zero_cash=mean/vol if vol else None,max_drawdown=worst,days=n,days_in_btc=invested,
                mean_fraction_invested=utilization/n,mean_holding_days=fmean(holding) if holding else None,
                fills=len(fills),fee_usd=float(sum(t["fee_usd"] for t in fills)),
                turnover_over_initial=float(sum(t["notional_usd"] for t in fills))/capital,
                max_order_fraction_daily_volume=float(max((t["fraction_daily_volume"] for t in fills),default=0)),
                terminal_unsold_btc=float(qty)), marks, fills


def block_ci(values,seed=78430,reps=2000,block=30):
    """Resample contiguous paired log differentials with circular endpoints."""
    n=len(values)
    if n<block:
        raise ValueError("Insufficient observations")
    cumulative=[0.]
    for x in values+values[:block]:
        cumulative.append(cumulative[-1]+x)
    spans,tail=divmod(n,block)
    rng=random.Random(seed)
    distribution=[]
    for _ in range(reps):
        total=0.
        for _ in range(spans):
            j=rng.randrange(n)
            total+=cumulative[j+block]-cumulative[j]
        if tail:
            j=rng.randrange(n)
            total+=cumulative[j+tail]-cumulative[j]
        distribution.append(total*YEAR/n)
    distribution.sort()
    def interval(alpha):
        return (distribution[max(0,math.floor(reps*alpha/2)-1)],
                distribution[min(reps-1,math.ceil(reps*(1-alpha/2)))])
    low,high=interval(.05)
    family_low,family_high=interval(.05/4)
    return dict(mean_annual_log_excess=fmean(values)*YEAR,lower95=low,upper95=high,
                family_lower=family_low,family_upper=family_high,days=n,block_days=block,replicates=reps)


def write_table(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def continuous_size_check(bars,lo,hi,model,starting,fee,slip):
    """Independent multiplicative return calculation with continuously divisible units."""
    wealth=float(starting)
    long=False
    for i in range(lo,hi):
        want=long
        if model=="passive_btc":
            want=True
        elif model in ("trend90","reversal7") and bars[i].day.weekday()==0:
            length=90 if model=="trend90" else 7
            last=i-2
            # Use exact decimal input on the equality boundary in both implementations.
            threshold=sum(b.close for b in bars[last-length+1:last+1])
            want=(bars[last].close*length>threshold if model=="trend90" else bars[last].close*length<threshold)
        if want and not long:
            wealth/=((1+fee/10000)*(1+slip/10000))
        if long and not want:
            wealth*=(1-fee/10000)*(1-slip/10000)
        if want:
            wealth*=float(bars[i+1].op/bars[i].op)
        long=want
    if long:
        wealth*=(1-fee/10000)*(1-slip/10000)
    return wealth


def analyze(out):
    bars=load_bars(out)
    totals,ci,trades,curve=[],[],[],[]
    for fold,start,end in FOLDS:
        lo=(start-START).days
        hi=(end-START).days
        for scenario,(fee,slip) in COSTS.items():
            for cap in CAPITAL:
                marks_by_model={}
                for model in MODELS:
                    metrics,marks,fills=simulate(bars,lo,hi,model,cap,fee,slip)
                    alternate=continuous_size_check(bars,lo,hi,model,cap,fee,slip)
                    metrics["continuous_size_check_delta_usd"]=metrics["final_usd"]-alternate
                    marks_by_model[model]=marks
                    totals.append(dict(fold=fold,start=start.isoformat(),end=end.isoformat(),cost=scenario,
                                       fee_bps=fee,slippage_bps=slip,starting_usd=cap,model=model,**metrics))
                    if fold=="holdout" and scenario=="baseline" and cap==1000:
                        trades.extend(dict(model=model,**f) for f in fills)
                        curve.extend(dict(model=model,date=(start+timedelta(days=i)).isoformat(),equity_usd=mark)
                                     for i,mark in enumerate(marks))
                if fold=="holdout" and cap==1000 and scenario=="baseline":
                    for model in ("trend90","reversal7"):
                        for benchmark in ("cash","passive_btc"):
                            ratios=[a/b for a,b in zip(marks_by_model[model],marks_by_model[benchmark])]
                            logs=[math.log(b/a) for a,b in zip(ratios,ratios[1:])]
                            ci.append(dict(model=model,benchmark=benchmark,**block_ci(logs)))
    for name,rows in (("backtest_summary",totals),("holdout_intervals",ci),
                      ("holdout_trades",trades),("holdout_equity",curve)):
        write_table(out/(name+".csv"),rows)
    print(f"{len(bars)} daily bars, {len(totals)} scenarios and {len(ci)} paired intervals")
