"""Private analysis of issuer NAV/distribution workbooks; values are indicative, never fills."""
import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import re
from statistics import median
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import etf_study as study


SPLIT_DAY = date(2025, 12, 5)
SPLIT_FUNDS = {"XLB", "XLE", "XLK", "XLU", "XLY"}
# As reported by the Trust in its 2024 annual report, before the 2025 split.
ANCHORS = dict(zip(study.SECTORS, map(D, ("96.42", "87.81", "45.31", "135.51",
                                        "225.80", "83.03", "80.76", "154.01", "200.45"))))
SPIN_DAY = date(2016, 9, 19)
XLRE_ENTITLEMENT = D("0.139146")


def workbook(path):
    """Read just the supplied official first worksheet, retaining real Excel column positions."""
    with ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 350_000_000:
            raise ValueError("Unexpected workbook size")
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        if wb.find("{*}workbookPr") is not None and wb.find("{*}workbookPr").get("date1904") in ("true", "1"):
            raise ValueError("Unsupported 1904 serial dates")
        names = ["".join(v.itertext()) for v in ET.fromstring(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in z.namelist() else []
        with z.open("xl/worksheets/sheet1.xml") as stream:
            for _, row in ET.iterparse(stream, events=("end",)):
                if not row.tag.endswith("}row"):
                    continue
                result = {}
                for cell in row.findall("{*}c"):
                    col = re.sub("[0-9]+$", "", cell.attrib["r"])
                    val = cell.findtext("{*}v")
                    if cell.get("t") == "inlineStr":
                        result[col] = "".join(cell.find("{*}is").itertext()).strip()
                    elif val is not None:
                        result[col] = (names[int(val)] if cell.get("t") == "s" else val).strip()
                row.clear()
                if result:
                    yield result


def day(text):
    for fmt in ("%d-%b-%Y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    if re.fullmatch(r"\d+(\.0+)?", text):
        return date(1899, 12, 30) + timedelta(days=int(D(text)))
    raise ValueError(f"Unrecognized date {text!r}")


def load_nav(path, ticker):
    nav = {}
    rows = workbook(path)
    labels = []
    for row in rows:
        if row.get("A") == "Date":
            if row.get("B") != "NAV" or ticker not in labels:
                raise ValueError(f"NAV columns or ticker mismatch in {path.name}")
            break
        labels.extend(row.values())
    else:
        raise ValueError(f"No NAV header in {path.name}")
    for row in rows:
        if "B" not in row or "A" not in row:
            continue
        try:
            d = day(row["A"])
        except ValueError:
            if re.search(r"\d", row["A"][:10]):
                raise
            continue
        value = D(row["B"])
        if not value.is_finite() or value <= 0 or (d in nav and value != nav[d]):
            raise ValueError(f"Invalid or conflicting NAV for {ticker} {d}")
        nav[d] = value
    return nav


def normalize_nav(nav, ticker):
    """Restore historical per-share units only after the independent SEC/issuer split checks agree."""
    if ticker not in ANCHORS:
        return nav
    anchor = date(2024, 9, 30)
    if anchor not in nav:
        raise ValueError(f"{ticker} misses the SEC 2024 verification date")
    scale = 1
    if ticker in SPLIT_FUNDS:
        prev = nav[date(2025, 12, 4)]
        after = nav[SPLIT_DAY]
        if abs(prev / after - 1) < D(".12"):
            scale = 2
        elif abs(prev / (2 * after) - 1) >= D(".12"):
            raise ValueError(f"{ticker} unrecognized NAV split basis")
    if abs(nav[anchor] * scale - ANCHORS[ticker]) > D(".011"):
        raise ValueError(f"{ticker} SEC 2024 per-share check failed")
    return {d: value * (scale if d < SPLIT_DAY else 1) for d, value in nav.items()}


def quarter(d):
    return d.year * 4 + (d.month - 1) // 3


def covered_quarter(days, final_day, ex_dates, declared_quarters):
    q = quarter(days[0])
    if q in declared_quarters:
        return True
    # A complete October can precede a scheduled December distribution in the
    # workbook's latest (still open) quarter. Never extend through the unobserved date.
    prior_dates = [d for d in ex_dates if 0 < (days[0] - d).days <= 730]
    return (q == quarter(final_day) and days[-1] < final_day and days[-1].month % 3 != 0
            and all(q - lag in declared_quarters for lag in range(1, 5))
            and bool(prior_dates) and all(d.month % 3 == 0 for d in prior_dates))


def load_distributions(path):
    events = {t: {} for t in study.SYMBOLS}
    rows = workbook(path)
    header = next(rows)
    if [header.get(c) for c in "BDFGHI"] != ["TICKER", "EX-DATE", "PAYABLE DATE", "DIVIDEND ($)",
                                             "SHORT TERM CAPITAL GAIN ($)", "LONG TERM CAPITAL GAIN ($)"]:
        raise ValueError("Distribution columns changed")
    for row in rows:
        ticker = row.get("B")
        if ticker not in events:
            continue
        ex, paid = day(row["D"]), day(row["F"])
        amount = sum(D(row.get(c) or 0) for c in "GHI")
        # Issuer XLSX gives an impossible 2002 XLE payable date. All workbooks start
        # December 2003; pre-coverage events must never enter the calculation.
        if ex < date(2003, 12, 1):
            continue
        if ex in events[ticker] or paid < ex or amount < 0:
            raise ValueError(f"Invalid distribution {ticker} {ex}")
        kind = "in_kind" if (ticker, ex) == ("XLF", SPIN_DAY) else "cash"
        if kind == "in_kind" and amount != XLRE_ENTITLEMENT:
            raise ValueError("Unexpected 2016 XLRE entitlement")
        events[ticker][ex] = (paid, amount, kind)
    if SPIN_DAY not in events["XLF"]:
        raise ValueError("Issuer distribution history is missing the XLF spin-off")
    return events


def time_slice(d):
    return study.serial(d.year * 100 + d.month)


def build_months(nav, events):
    """Compound daily ex-dividend NAV factors in historical per-share units."""
    dates = sorted(nav["SPY"])
    if any(set(dates) != set(nav[t]) for t in study.SECTORS):
        raise ValueError("Fund NAV trading calendars differ")
    sessions = defaultdict(list)
    for d in dates:
        sessions[time_slice(d)].append(d)
    if any((b - a).days > 7 for a, b in zip(dates, dates[1:])):
        raise ValueError("Unexpected NAV data gap")
    months = {}
    for ticker in study.SYMBOLS:
        dist = events[ticker]
        if any(min(dates) <= d <= max(dates) and d not in nav[ticker] for d in dist):
            raise ValueError(f"No corresponding NAV on {ticker} ex-date")
        filed_quarters = {quarter(d) for d in dist}
        for i, days in sessions.items():
            if i - 1 not in sessions or i + 1 not in sessions:
                continue
            # Do not invent a zero distribution in a missing quarter. Ongoing, unfinished
            # quarter may contain valid October data preceding December's scheduled distribution.
            if not covered_quarter(days, dates[-1], dist, filed_quarters):
                continue
            prev = sessions[i - 1][-1]
            wealth = D(1)
            for d in days:
                splits = 2 if ticker in SPLIT_FUNDS and d == SPLIT_DAY else 1
                amount = D(0)
                if d in dist:
                    _, amount, kind = dist[d]
                    if kind == "in_kind":
                        amount *= nav["XLRE"][d]
                gross = splits * (nav[ticker][d] + amount) / nav[ticker][prev]
                if not D(".65") < gross < D("1.45"):
                    raise ValueError(f"Unreviewed daily NAV move {ticker} {d}")
                wealth *= gross
                prev = d
            months[i,ticker] = study.Return(float(wealth - 1), sessions[i+1][0])
    return months, sessions


def integer_path(nav, events, bills, sessions, dates, mode, targets, bp, initial):
    """Credit pay-date cash, segregate receivables and deduct assumed costs on in-kind sale."""
    cash = D(initial)
    units = {t: 0 for t in study.SYMBOLS}
    claims = []  # (pay date, quantity, cash or XLRE)
    rate = D(bp) / 10000
    rows = []
    for pos, i in enumerate(dates):
        start, end = sessions[i-1][-1], sessions[i][-1]
        def claims_mark(d):
            return sum(qty * (nav["XLRE"][d] if kind == "in_kind" else 1) for _, qty, kind in claims)
        def marks(d):
            return {t: n * nav[t][d] for t, n in units.items()}
        held = marks(start)
        starting = cash + sum(held.values()) + claims_mark(start)
        spendable = cash + sum(held.values())
        selection, state = study.choices(mode, targets[i])
        turnover = cost = D(0)
        if selection and spendable:
            weights = [1 / len(selection) if t in selection else 0. for t in study.SYMBOLS]
            ratio, _ = study.rebalance([float(held[t] / spendable) for t in study.SYMBOLS], weights, float(rate))
            target = spendable * D(str(ratio)) / len(selection)
            new = {t: int(target / nav[t][start]) if t in selection else 0 for t in study.SYMBOLS}
            turnover = sum(abs(new[t] - units[t]) * nav[t][start] for t in units)
            cost = turnover * rate
            cash = spendable - sum(new[t] * nav[t][start] for t in units) - cost
            if cash < 0:
                raise ArithmeticError("Unfunded NAV proxy rebalance")
            units = new
        cash_weight = float(cash / (starting - cost))
        interest = cash * D(str(bills[i]))
        for d in sessions[i]:
            for t in units:
                if t in SPLIT_FUNDS and d == SPLIT_DAY:
                    units[t] *= 2
                if units[t] and d in events[t]:
                    paid, amount, kind = events[t][d]
                    claims.append((paid, units[t] * amount, kind))
            retained = []
            for paid, quantity, kind in claims:
                if paid <= d:
                    if kind == "in_kind":
                        proceeds = quantity * nav["XLRE"][d]
                        turnover += proceeds
                        cost += proceeds * rate
                        cash += proceeds * (1-rate)
                    else:
                        cash += quantity
                else:
                    retained.append((paid, quantity, kind))
            claims = retained
        cash += interest
        final = cash + sum(marks(end).values()) + claims_mark(end)
        if pos == len(dates) - 1:
            sale = sum(marks(end).values())
            turnover += sale
            cost += sale * rate
            final -= sale * rate
        rows.append((study.yyyymm(i), float(final / starting), cash_weight, float(cost / initial),
                     float(turnover / starting), state, bills[i]))
    return rows


def inputs(folder):
    files = {t: folder / f"navhist-us-en-{t.lower()}.xlsx" for t in (*study.SYMBOLS, "XLRE")}
    nav = {t: normalize_nav(load_nav(f, t), t) for t, f in files.items()}
    files["distributions"] = folder / "spdr-etf-historical-distributions.xlsx"
    events = load_distributions(files["distributions"])
    months, sessions = build_months(nav, events)
    payment = delayed_reinvestment(nav, events, months, sessions)
    # Sector financial highlights expressly reinvest on pay-date. SPY is a separate
    # unit trust; ex-date compounding reproduces its monthly N-PORT returns.
    months.update({k:v for k,v in payment.items() if k[1] in study.SECTORS})
    files["bills"] = folder / "F-F_Research_Data_Factors_CSV.zip"
    return files, nav, events, months, sessions, study.load_bills(files["bills"])


def reconcile(months, original):
    shared = set(months).intersection(original)
    rows = []
    for label in ("ALL", *study.SYMBOLS):
        obs = sorted((abs(months[k].value - original[k].value) * 10000, k)
                     for k in shared if label == "ALL" or k[1] == label)
        if obs:
            rows.append(dict(fund=label, n=len(obs), median_absolute_bps=median(x[0] for x in obs),
                             max_absolute_bps=obs[-1][0], max_month=study.yyyymm(obs[-1][1][0]),
                             max_fund=obs[-1][1][1], above_5bps=sum(x[0] > 5 for x in obs)))
    return rows


def delayed_reinvestment(nav, events, months, sessions):
    """Alternative convention to audit distribution timing against actual SEC return reports."""
    results = {}
    for t in study.SYMBOLS:
        quantity = D(1)
        claims = []
        previous = None
        for i, days in sessions.items():
            for d in days:
                if d == SPLIT_DAY and t in SPLIT_FUNDS:
                    quantity *= 2
                if d in events[t]:
                    pay, amount, kind = events[t][d]
                    claims.append((pay, quantity * amount, kind))
                if any(pay <= d for pay, _, _ in claims):
                    payable = sum(q * (nav["XLRE"][d] if kind == "in_kind" else 1)
                                  for pay, q, kind in claims if pay <= d)
                    quantity += payable / nav[t][d]
                    claims = [claim for claim in claims if claim[0] > d]
            d = days[-1]
            marked = quantity * nav[t][d] + sum(q * (nav["XLRE"][d] if kind == "in_kind" else 1)
                                                for _, q, kind in claims)
            if previous and (i, t) in months:
                results[i, t] = study.Return(float(marked / previous - 1), months[i, t].available)
            previous = marked
    return results


def equity_only(months, first, last):
    """Complete fractional equity segment only when RF has exactly zero economic weight."""
    dates = range(study.serial(first), study.serial(last) + 1)
    rows = []
    for bp in (5,25,50):
        rate = bp / 10000
        for mode in ("rotation", "equal_sectors", "broad"):
            account = {t: 0. for t in study.SYMBOLS}
            for i in dates:
                ranked = study.select(months, i, True) if mode == "rotation" else (None,None)
                held, _ = study.choices(mode, {"rotation":ranked})
                if not held or any((i,t) not in months for t in study.SYMBOLS):
                    raise ValueError("Equity-only path requires all dates and investment targets")
                start = sum(account.values()) if i != dates.start else 1.
                ratio, _ = study.rebalance([v/start for v in account.values()],
                        [1/len(held) if t in held else 0. for t in account],rate)
                account = {t:(start*ratio/len(held)*(1+months[i,t].value) if t in held else 0.)
                           for t in account}
            rows.append(dict(first=first,last=last,months=len(dates),account="fractional_equity_nav_only",
                             bps=bp,portfolio=mode,compounded_return=sum(account.values())*(1-rate)-1))
    return rows


def analyze(folder, sec, output):
    files, nav, events, months, sessions, bills = inputs(folder)
    output.mkdir(parents=True, exist_ok=True)
    summaries, intervals = [], []
    observed_sec = study.load_returns(sec)
    for period, bounds in study.PERIODS.items():
        for dates in study.coverage(months, bills, *bounds):
            targets = {i: {"rotation": study.select(months, i, True)} for i in dates}
            for bp in (5, 25, 50):
                scenarios = [("fractional_nav", 1)] + [("integer_nav", b) for b in study.BALANCES]
                for account, initial in scenarios:
                    paths = {}
                    for mode in ("rotation", "equal_sectors", "broad", "bills"):
                        if account == "fractional_nav":
                            path = study.fractional(months, bills, dates, mode, targets, bp / 10000)
                            study.audit_fractional(months, bills, dates, mode, bp, path)
                        else:
                            path = integer_path(nav, events, bills, sessions, dates, mode, targets, bp, initial)
                        paths[mode] = path
                        meta = dict(period=period, first=study.yyyymm(dates[0]), last=study.yyyymm(dates[-1]),
                                    complete_period=(study.yyyymm(dates[0]),study.yyyymm(dates[-1])) == bounds,
                                    account=account, bps=bp, sizing_balance=initial)
                        summaries.append({**meta, "portfolio":mode, **study.metrics(path)})
                    if period == "validation":
                        for control in ("broad", "equal_sectors"):
                            rel, low, high = study.paired_interval(paths["rotation"], paths[control])
                            intervals.append({**meta,"control":control,"annual_relative":rel,"lower_95":low,"upper_95":high})
    exdate, _ = build_months(nav,events)
    payday = delayed_reinvestment(nav,events,months,sessions)
    for name, rows in (("aggregate", summaries), ("paired", intervals),
                       ("sec_reconciliation", reconcile(months, observed_sec)),
                       ("exdate_reconciliation", reconcile(exdate, observed_sec)),
                       ("payday_reconciliation", reconcile(payday, observed_sec)),
                       ("equity_only", equity_only(months,*study.PERIODS["later"]))):
        with (output / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    files["sec"] = sec
    manifest = dict(inputs_sha256={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in files.items()},
                    first_nav=min(nav["SPY"]).isoformat(), last_nav=max(nav["SPY"]).isoformat(),
                    common_daily_dates=len(nav["SPY"]), last_rf=study.yyyymm(max(bills)),
                    assumptions="Reconstructed present-vintage daily NAV total returns. First subsequent NAV session is modeled availability; no vintage certification. Aggregate diagnostics only.")
    (output / "manifest.json").write_text(json.dumps(manifest,indent=2) + "\n",encoding="utf-8")
    return summaries, intervals


def pack_aggregates(folder, dest):
    """Allowlist report files so a private source workbook cannot enter an archive."""
    names = ("aggregate.csv","paired.csv","sec_reconciliation.csv","exdate_reconciliation.csv",
             "payday_reconciliation.csv","equity_only.csv","manifest.json")
    with ZipFile(dest,"w") as out:
        for name in names:
            out.writestr(ZipInfo(name,(2026,11,30,0,0,0)), (folder/name).read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--sec", type=Path, required=True, help="First-filed monthly ETF total return CSV")
    parser.add_argument("--out", type=Path, required=True, help="Directory for aggregate diagnostics only")
    parser.add_argument("--zip",type=Path,help="Pack only the named aggregate output files")
    args = parser.parse_args()
    analyze(args.inputs, args.sec, args.out)
    if args.zip:
        pack_aggregates(args.out,args.zip)
