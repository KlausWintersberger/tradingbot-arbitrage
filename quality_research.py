"""Fixed long-only US operating profitability portfolios against equity and bill controls."""
import argparse
import csv
from decimal import Decimal as D
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from equity_research import BALANCES, PERIODS, load, metric, next_month, relative_interval, write_csv

SOURCE="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Portfolios_Formed_on_OP_CSV.zip"
MODES=("high","low","broad","bills")


def monthly_styles(source):
    with ZipFile(source) as z:
        files=[m for m in z.infolist() if m.filename.lower().endswith(".csv")]
        if len(files)!=1 or files[0].file_size>5_000_000:
            raise ValueError("Unexpected profitability archive")
        lines=iter(z.read(files[0]).decode("utf-8-sig").splitlines())
    for line in lines:
        name=" ".join(line.lower().split())
        if name in {"average value weight returns -- monthly","average value weighted returns -- monthly"}:
            break
    else:
        raise ValueError("Missing value-weighted monthly returns")
    rows=csv.reader(lines)
    header=[s.strip().lower() for s in next(rows)]
    if header.count("lo 10")!=1 or header.count("hi 10")!=1 or header[0]:
        raise ValueError(f"Expected named first and tenth deciles, got {header}")
    positions=[header.index("hi 10"),header.index("lo 10")]
    months={}
    expected=200001
    for row in rows:
        if not row or not row[0].strip():
            break
        date=int(row[0])
        if not 200001<=date<=202512:
            continue
        if date!=expected or len(row)!=len(header):
            raise ValueError(f"Invalid row, duplicate or missing month near {date}")
        returns=[D(row[i]) for i in positions]
        if not all(x.is_finite() and x>D("-99.99") for x in returns):
            raise ValueError(f"Missing or invalid decile return for {date}")
        months[date]=[x/100 for x in returns]
        expected=next_month(date)
    if expected!=202601:
        raise ValueError("Incomplete date coverage")
    return months


def evaluate(series,mode,bps):
    style=mode in {"high","low"}
    expense=D(".0025") if style else D(".0003") if mode=="broad" else D(".001")
    annual=(1-expense)*(1-D(bps)/10000 if style else 1)
    monthly=float(annual)**(1/12)
    execution=1-.0005
    path=[]
    independent=D(1)
    for i,(date,point) in enumerate(series):
        r=point[mode]
        trades=int(i==0)+int(i==len(series)-1)
        gross=(1+float(r))*monthly*execution**trades
        path.append(dict(yyyymm=date,net_return=gross-1,bill_return=float(point["bills"]),
                         equity_weight=int(mode!="bills"),transitions=trades))
        independent *= 1+r
    expected=independent*annual**(D(len(series))/12)*D(".9995")**2
    actual=math.prod(1+x["net_return"] for x in path)
    if abs(D(str(actual))-expected)>D(".000000001"):
        raise ArithmeticError("Decimal cash ledger disagrees with direct monthly computation")
    return path


def analyze(source,factors,out):
    style=monthly_styles(source)
    months=load(factors)
    values={m.date:dict(high=style[m.date][0],low=style[m.date][1],
                        broad=D(str(m.market)),bills=D(str(m.bill))) for m in months if m.date in style}
    summaries,capitals,intervals,years=[],[],[],[]
    for period,(first,last) in PERIODS.items():
        data=[(d,r) for d,r in values.items() if first<=d<=last]
        for bp in (0,50,150):
            paths={m:evaluate(data,m,bp) for m in MODES}
            stats={m:metric(p) for m,p in paths.items()}
            for mode,s in stats.items():
                tag=dict(period=period,style_drag_bp=bp,strategy=mode)
                summaries.append({**tag,**s})
                if bp==50:
                    for start in BALANCES:
                        capitals.append({**tag,"initial_usd":start,"ending_usd":start*s["multiple"],
                                         "pnl_usd":start*(s["multiple"]-1),
                                         "vs_broad_usd":start*(s["multiple"]-stats["broad"]["multiple"])})
                    for yr in range(first//100,last//100+1):
                        observations=[r["net_return"] for r in paths[mode] if r["yyyymm"]//100==yr]
                        years.append({**tag,"year":yr,"net_return":math.prod(1+x for x in observations)-1})
            for comparison in ("broad","low"):
                relative,lo,hi=relative_interval(paths["high"],paths[comparison])
                intervals.append(dict(period=period,style_drag_bp=bp,comparison=comparison,
                                      annual_geometric_relative=relative,bootstrap_low=lo,bootstrap_high=hi))
    out.mkdir(exist_ok=True,parents=True)
    files=[]
    for title,rows in [("metrics",summaries),("capital",capitals),("years",years),("intervals",intervals)]:
        p=out/("quality_"+title+".csv")
        write_csv(p,rows)
        files.append(p)
    hashes=dict(decile_source=SOURCE,decile_zip_sha256=sha256(source.read_bytes()).hexdigest(),
                market_input_sha256=sha256(factors.read_bytes()).hexdigest(),months=len(values),
                first=min(values),last=max(values))
    dest=out/"quality_source.json"
    dest.write_text(json.dumps(hashes,indent=2)+"\n",encoding="utf-8")
    files.append(dest)
    with ZipFile(out/"quality-results.zip","w") as z:
        for f in files:
            z.writestr(ZipInfo(f.name,(2026,11,30,0,0,0)),f.read_bytes(),compress_type=ZIP_DEFLATED)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("style_zip",type=Path)
    parser.add_argument("market_factors",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    analyze(args.style_zip,args.market_factors,args.out)
