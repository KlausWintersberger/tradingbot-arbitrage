"""Evaluate static QUAL, SPY and bills on their common observed monthly history."""
import argparse
import csv
from decimal import Decimal
import hashlib
import io
import json
import math
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from etf_study import BALANCES, PERIODS, load_bills, metrics, paired_interval, serial, yyyymm
from qual_fund import CLASS


def first_returns(rows, ticker):
    """Take the earliest captured disclosure of each month's distribution-reinvested NAV return."""
    first = {}
    for r in rows:
        if r['ticker'] != ticker:
            continue
        if ticker == 'QUAL' and r['class_id'] != CLASS:
            raise ValueError('Wrong share class')
        month, value = serial(r['month']), Decimal(r['total_return'])
        if not value.is_finite() or value <= -1:
            raise ValueError('Invalid return')
        key = r['available_date']
        if month not in first or key < first[month][0]:
            first[month] = (key, value)
        elif key == first[month][0] and value != first[month][1]:
            raise ValueError('Conflicting same-date disclosures')
    return {i: v for i, (_, v) in first.items()}


def segments(common, start, end):
    groups = []
    for i in sorted(common):
        if serial(start) <= i <= serial(end):
            if not groups or i != groups[-1][-1] + 1:
                groups.append([])
            groups[-1].append(i)
    return groups


def hold(months, asset, bills, bps, is_cash=False):
    rate = Decimal(bps)/10000 if not is_cash else Decimal(0)
    invested = Decimal(1) / (1+rate)
    end = invested
    rows = []
    for n, i in enumerate(months):
        before = end if n else Decimal(1)
        end *= 1 + asset[i]
        fee = invested * rate if n == 0 else Decimal(0)
        if n == len(months) - 1:
            fee += end * rate
            end *= 1 - rate
        rows.append((yyyymm(i), float(end / before), float(is_cash), float(fee), 0., 'static', bills[i]))
    check = math.prod(1+float(asset[i]) for i in months) * float((1-rate)/(1+rate))
    if not math.isclose(float(end), check, rel_tol=1e-12):
        raise ArithmeticError('Cash ledger and cumulative net return disagree')
    return rows


def csv_bytes(rows):
    stream = io.StringIO(newline='')
    if rows:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    return stream.getvalue().encode()


def run(qual_file, sector_zip, supplement, factors, out):
    with qual_file.open(encoding='utf-8-sig', newline='') as file:
        qual = first_returns(csv.DictReader(file), 'QUAL')
    with ZipFile(sector_zip) as src:
        spy_rows = list(csv.DictReader(io.StringIO(src.read('etf_monthly.csv').decode('utf-8-sig'))))
    with supplement.open(encoding='utf-8-sig',newline='') as file:
        spy_rows.extend(csv.DictReader(file))
    spy, cash = first_returns(spy_rows, 'SPY'), load_bills(factors)
    portfolios = {'QUAL':qual, 'SPY':spy, 'bills':{i:Decimal(str(v)) for i,v in cash.items()}}
    common = set(qual) & set(spy) & set(cash)
    bounds, coverage, summaries, dollars = [], [], [], []
    for period, (start, end) in PERIODS.items():
        groups = segments(common, start, end)
        required = serial(end)-serial(start)+1
        covered = sum(map(len,groups))
        coverage.append(dict(period=period,requested_start=start,requested_end=end,required=required,
                             observed=covered,complete=covered==required,
                             windows='|'.join(f'{yyyymm(g[0])}-{yyyymm(g[-1])}' for g in groups)))
        for group in groups:
            for bp in (5,25,50):
                series = {}
                for name, asset in portfolios.items():
                    series[name] = hold(group,asset,cash,bp,is_cash=name=='bills')
                    result = metrics(series[name])
                    key = dict(period=period,start=yyyymm(group[0]),end=yyyymm(group[-1]),bps=bp)
                    measures = {k:result[k] for k in ('months','multiple','compounded_return','cagr','annual_vol',
                                'sharpe','max_month_end_drawdown','fees_per_initial_usd')}
                    summaries.append(dict(**key,portfolio=name,**measures))
                    for capital in BALANCES:
                        dollars.append(dict(**key,portfolio=name,initial_usd=capital,
                                            final_usd=round(capital*result['multiple'],2)))
                if period=='validation' and len(group)>=12:
                    estimate, lo, hi=paired_interval(series['QUAL'],series['SPY'])
                    bounds.append(dict(**key,relative_cagr=estimate,low95=lo,high95=hi))
    if not summaries:
        raise ValueError('No common fund and bill return months')
    # Independent audit against issuer July 2025 audited financial highlights, page 28.
    checked = []
    for year,official in [(2021,.3863),(2022,-.1009),(2023,.1647),(2024,.2428),(2025,.0831)]:
        ids=range(serial((year-1)*100+8),serial(year*100+7)+1)
        if all(i in qual for i in ids):
            observed=math.prod(1+float(qual[i]) for i in ids)-1
            checked.append(dict(year_ended_july=year,issuer_return=official,
                                compound_reported_months=observed,difference_bps=10000*(observed-official)))
    files={n:csv_bytes(r) for n,r in [('coverage.csv',coverage),('metrics.csv',summaries),('capital.csv',dollars),
                                        ('intervals.csv',bounds),('issuer_checks.csv',checked)]}
    files['input_sha256.json']=json.dumps({name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in
        [('qual',qual_file),('sector_archive',sector_zip),('spy_supplement',supplement),('factors',factors)]},
        sort_keys=True,indent=2).encode()+b'\n'
    out.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(out,'x') as src:
        for name,value in sorted(files.items()):
            info=ZipInfo(name,(2026,11,30,0,0,0))
            info.create_system=3
            src.writestr(info,value,compress_type=ZIP_DEFLATED,compresslevel=9)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vintages',type=Path)
    parser.add_argument('factors',type=Path)
    parser.add_argument('--sectors',type=Path,default=Path('etf-source.zip'))
    parser.add_argument('--supplement',type=Path,default=Path('etf_filings_2026q3.csv'))
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    run(args.vintages,args.sectors,args.supplement,args.factors,args.out)
