"""Test a frozen BTC-and-cash rebalancing rule on the previously licensed daily tape."""
import argparse
import csv
from decimal import Decimal as D, ROUND_DOWN
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path
from statistics import fmean, stdev
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from history_models import CAPITAL, COSTS, FOLDS, YEAR, block_ci, load_bars

HALF = D(".5")
SAT = D(".00000001")
MODELS = ("band5","band25","monthly50","drift50","btc","cash")
FRICTION = {"zero":(0,0),**COSTS}


def target_order(cash, units, reference, buy_multiplier, sell_multiplier):
    """Signed BTC quantity giving equal cash and marked BTC after estimated costs."""
    gap = cash-units*reference
    multiplier = buy_multiplier if gap>0 else sell_multiplier
    return (gap/(reference*(1+multiplier))).quantize(SAT,rounding=ROUND_DOWN)


def execute(cash, units, target, bar, fee, slip):
    buy = target>0
    px = bar.op*(1+slip if buy else 1-slip)
    allowed = cash/(px*(1+fee)) if buy else units
    qty = min(abs(target),allowed).quantize(SAT,rounding=ROUND_DOWN)
    if not qty or qty*px<1:
        return cash,units,None
    notional = qty*px
    fee_paid=notional*fee
    signed=qty if buy else -qty
    post_cash=cash-signed*px-fee_paid
    if post_cash<0 or units+signed<0:
        raise ArithmeticError("position limit exceeded")
    return post_cash,units+signed,dict(fill=bar.day,side="buy" if buy else "sell",units=qty,
            price_usd=px,reference_usd=bar.op,fee_usd=fee_paid,notional_usd=notional,
            slip_usd=abs(px-bar.op)*qty,clipped=qty<abs(target),daily_volume_fraction=qty/bar.volume)


def should_reset(model, ref, cash, units, current_day, previous_day):
    if model=="monthly50":
        return current_day.month!=previous_day.month
    if model not in {"band5","band25"}:
        return False
    weight=units*ref/(units*ref+cash)
    band=D(".05") if model=="band5" else D(".25")
    return abs(weight-HALF)>band


def simulate(bars,lo,hi,capital,model,fee_bps,slip_bps):
    if model not in MODELS or not 0<=lo<hi<len(bars):
        raise ValueError("invalid model or window")
    fee,slip=D(fee_bps)/10000,D(slip_bps)/10000
    buyer,seller=(1+slip)*(1+fee),(1-slip)*(1-fee)
    cash,units = D(capital),D(0)
    marks=[float(cash)]
    fills=[]
    weights=[]
    # Each item has the execution date, as well as the earlier decision date and fixed quantity.
    pending=None
    skipped=0
    for i in range(lo,hi):
        bar=bars[i]
        if i==lo and model!="cash":
            qty=(cash/(bar.op*buyer)).quantize(SAT,rounding=ROUND_DOWN) if model=="btc" else target_order(cash,units,bar.op,buyer,seller)
            pending=(lo,None,qty,"initial")
        if pending and i==pending[0]:
            _,decision,target,kind=pending
            cash,units,trade=execute(cash,units,target,bar,fee,slip)
            if trade:
                fills.append(dict(kind=kind,decision=decision,**trade))
            elif target:
                skipped+=1
            pending=None
        weights.append(float(units*bar.op/(cash+units*bar.op)))
        if pending is None and i+2<hi and should_reset(model,bar.close,cash,units,bars[i+2].day,bars[i+1].day):
            qty=target_order(cash,units,bar.close,buyer,seller)
            if qty:
                pending=(i+2,bar.day,qty,"rebalance")
        marks.append(float(cash+units*bars[i+1].op))
    cash,units,trade=execute(cash,units,-units,bars[hi],fee,slip)
    if trade:
        fills.append(dict(kind="terminal",decision=None,**trade))
    elif units:
        skipped+=1
    marks[-1]=float(cash)
    return_metrics=[]
    peak=marks[0]
    dd=0.
    for before,after in zip(marks,marks[1:]):
        return_metrics.append(after/before-1)
        peak=max(peak,after)
        dd=max(dd,1-after/peak)
    vol=stdev(return_metrics)*math.sqrt(YEAR) if len(return_metrics)>1 else 0.
    realized_buy=sum((t["notional_usd"]+t["fee_usd"] for t in fills if t["side"]=="buy"),D(0))
    realized_sell=sum((t["notional_usd"]-t["fee_usd"] for t in fills if t["side"]=="sell"),D(0))
    changed_units=sum((t["units"] if t["side"]=="buy" else -t["units"] for t in fills),D(0))
    if abs(D(capital)-realized_buy+realized_sell-cash)>D(".0000001") or changed_units!=units:
        raise ArithmeticError("independent cash or BTC sum disagrees")
    turnover=sum((t["notional_usd"] for t in fills),D(0))
    return dict(net_usd=cash-D(capital),final_usd=cash,net_return=cash/D(capital)-1,
                cagr=(float(cash)/float(capital))**(YEAR/(hi-lo))-1,annual_volatility=vol,
                sharpe=fmean(return_metrics)*YEAR/vol if vol else None,max_drawdown=dd,
                mean_btc_weight=fmean(weights),fills=len(fills),resets=sum(t["kind"]=="rebalance" for t in fills),
                turnover_over_initial=turnover/capital,max_trade_fraction_day_volume=max((t["daily_volume_fraction"] for t in fills),default=0),
                fee_usd=sum((t["fee_usd"] for t in fills),D(0)),slip_usd=sum((t["slip_usd"] for t in fills),D(0)),
                clipped_fills=sum(t["clipped"] for t in fills),skipped_small=skipped,terminal_unsold_btc=units),marks,fills


def csv_bytes(rows):
    buf=StringIO(newline="")
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def run(source,archive):
    with TemporaryDirectory() as temp:
        folder=Path(temp)
        names=("btc_usd_daily.csv.gz","provenance.json","DATA_LICENSE.md")
        with ZipFile(source) as z:
            for name in names:
                (folder/name).write_bytes(z.read(name))
        bars=load_bars(folder)
        metadata=json.loads((folder/"provenance.json").read_text(encoding="utf-8"))
        license_text=(folder/"DATA_LICENSE.md").read_bytes()
    dates={bar.day:i for i,bar in enumerate(bars)}
    rows,intervals,fills,curves=[],[],[],[]
    for fold,start,end in FOLDS:
        for case,(fee,spread) in FRICTION.items():
            for capital in CAPITAL:
                marks={}
                for model in MODELS:
                    metrics,marks[model],transactions=simulate(bars,dates[start],dates[end],capital,model,fee,spread)
                    rows.append(dict(fold=fold,start=start,end=end,cost=case,fee_bps=fee,slip_bps=spread,
                                     capital=capital,model=model,**metrics))
                    if fold=="holdout" and case=="baseline" and capital==1000:
                        fills.extend(dict(model=model,**t) for t in transactions)
                        curves.extend(dict(model=model,day=bars[dates[start]+i].day,mark_usd=m) for i,m in enumerate(marks[model]))
                if fold=="holdout" and case=="baseline" and capital==1000:
                    for model in ("band5","band25"):
                        for control in ("drift50","monthly50"):
                            rel=[a/b for a,b in zip(marks[model],marks[control])]
                            diffs=[math.log(b/a) for a,b in zip(rel,rel[1:])]
                            intervals.append(dict(model=model,control=control,**block_ci(diffs)))
    release={"metrics.csv":csv_bytes(rows),"paired_intervals.csv":csv_bytes(intervals),
             "baseline_holdout_trades.csv":csv_bytes(fills),"baseline_holdout_curves.csv":csv_bytes(curves),
             "DATA_LICENSE.md":license_text+b"\nThis adaptation simulates fixed-weight BTC/cash rebalancing and computes net returns and diagnostics.\n",
             "input.json":(json.dumps(dict(source_revision=metadata["revision"],daily_csv_sha256=metadata["daily_csv_sha256"],
                    protocol_sha256=sha256(Path(__file__).with_name("REBALANCE_PROTOCOL.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()),
                                     sort_keys=True,indent=2)+"\n").encode()}
    archive.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(archive,"x") as z:
        for name,data in sorted(release.items()):
            entry=ZipInfo(name,(2026,11,30,0,0,0))
            entry.create_system=3
            z.writestr(entry,data,compress_type=ZIP_DEFLATED,compresslevel=9)
    print(len(rows),"scenario rows;",len(intervals),"paired uncertainty intervals")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=Path("history-results.zip"))
    parser.add_argument("--out",type=Path,default=Path("exports/rebalance-results.zip"))
    args=parser.parse_args()
    run(args.source,args.out)
