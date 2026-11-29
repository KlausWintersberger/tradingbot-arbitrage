"""Check the November 2026 feasibility exports against their raw books independently."""
import argparse
import csv
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_EVEN
import gzip
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(tape, exports):
    books, rates, overrides = {}, {}, {}
    with gzip.open(tape, "rt", encoding="utf-8") as stream:
        for line in stream:
            r = json.loads(line)
            data = r.get("data", {})
            meta = r["meta"]
            if r["kind"] == "series" and "series" in data:
                s = data["series"]
                rates[s["ticker"]] = (s.get("fee_type"), s.get("fee_multiplier"))
            if r["kind"] == "events":
                for e in data.get("events", []):
                    for m in e.get("markets", []):
                        overrides[m["ticker"]] = (e["series_ticker"], e.get("fee_type_override"), e.get("fee_multiplier_override"))
            if r["kind"] == "book" and "marketData" in data:
                x = data["marketData"]
                require(1795237260000 <= r["received"] < 1798779600000, "Review the dated PM fee before reusing this audit")
                for side, raw in (("yes", "offers"), ("no", "bids")):
                    depth = [(D(a["px"]["value"]), D(a["qty"])) for a in x.get(raw, [])]
                    books[meta["cycle"], x["marketSlug"], side] = (
                        sorted((p if side == "yes" else 1-p, q) for p, q in depth), "PM", D(".0695"))
            if r["kind"] not in {"batch", "single"} or "error" in r:
                continue
            rows = data["orderbooks"] if r["kind"] == "batch" else [dict(ticker=meta["ticker"],orderbook_fp=data["orderbook_fp"])]
            for x in rows:
                t = x["ticker"]
                series, kind, mult = overrides[t]
                default_kind, default_mult = rates[series]
                require((kind or default_kind) in {"quadratic","quadratic_with_maker_fees"}, "Unrecognized fee")
                rate = D(".07") * D(str(default_mult if mult is None else mult))
                for side, field in (("yes","no_dollars"),("no","yes_dollars")):
                    depth = sorted((1-D(p),D(q)) for p,q in x["orderbook_fp"][field] or [])
                    books[meta["cycle"],t,side] = depth, "K", rate

    checked = priced = 0
    with (exports/"portfolios.csv").open(encoding="utf-8", newline="") as table:
        for r in csv.DictReader(table):
            checked += 1
            price = fees = D(0)
            complete = True
            for leg in r["legs"].split("|"):
                t, side = leg.rsplit(":",1)
                depth, venue, rate = books[int(r["cycle"]),t,side]
                remaining = D(r["qty"])
                for p, size in depth:
                    n = min(size, remaining)
                    subtotal = n*p
                    raw_fee = rate*subtotal*(1-p)
                    if venue == "PM":
                        fees += raw_fee.quantize(D(".01"), rounding=ROUND_HALF_EVEN)
                    else:
                        fees += (subtotal+raw_fee).quantize(D(".0001"), rounding=ROUND_CEILING)-subtotal
                    price += subtotal
                    remaining -= n
                    if not remaining:
                        break
                if remaining:
                    complete = False
                    break
            require(complete == bool(r["net"]), f"Depth disagrees at row {checked}")
            if complete:
                priced += 1
                require((price,fees,D(r["assumed_payout"])-price-fees)==tuple(D(r[k]) for k in ("price","fees","net")),
                        f"Price, fee or net disagrees at row {checked}")
    require(checked and priced,"Empty study")
    return dict(books=len(books)//2, portfolio_rows=checked, fully_priced=priced)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape",type=Path)
    parser.add_argument("exports",type=Path)
    args=parser.parse_args()
    print(json.dumps(verify(args.tape,args.exports)))
