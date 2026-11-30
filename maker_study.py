"""Passive-order feasibility on the reviewed Phase 3 tape. This program makes no network calls."""
import argparse
import csv
from collections import defaultdict
from decimal import Decimal as D
import hashlib
import io
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from discovery_analysis import bitcoin_ranges, load_sample
from feeds import kalshi_rate, number, stamp
from paper import fee, sweep

BALANCES = (100, 500, 1000, 5000, 10000)
CENT = D(".01")


def cash_size(balance):
    return min(10, int(D(balance) / 10 / D("3.06")))


def fees_for(terms, event):
    taker = kalshi_rate(terms, event)
    if taker is None:
        raise ValueError("Unknown fee classification")
    cls = event.get("fee_type_override") or terms.get("fee_type")
    return number(taker), number(taker)/4 if cls == "quadratic_with_maker_fees" else D(0)


def bid_offer(book, side):
    offers = book[side]
    opposite = book["yes" if side == "no" else "no"]
    if not offers or not opposite:
        return None
    bid, ask = 1-number(opposite[0][0]), number(offers[0][0])
    if not 0 < bid < ask < 1:
        return None
    return bid, ask, number(opposite[0][1])


def valid(group, legs, close):
    if any(t not in group or group[t]["status"] != "active" for t, _ in legs):
        return False
    for ticker, _ in legs:
        b = group[ticker]
        if b["sent"] > b["received"]:
            return False
        if b["yes"] and b["no"] and number(b["yes"][0][0])+number(b["no"][0][0])<1:
            return False
    latest = max(group[t]["received"] for t, _ in legs)
    return latest < close and 0 <= latest-min(group[t]["sent"] for t, _ in legs) <= 3000


def buy(group, leg, qty, rates, passive=False):
    ticker, side = leg
    book = group[ticker]
    if passive:
        quote = bid_offer(book, side)
        if quote is None:
            return None
        fills = [(quote[0], D(qty))]
        price = quote[0] * qty
    else:
        count, price, fills = sweep(book[side], qty)
        if count != qty:
            return None
    return price, fee("K", fills, rates[ticker][int(passive)], D(1))


def hedge_cost(group, legs, qty, rates):
    amounts = [buy(group, leg, qty, rates) for leg in legs]
    return sum(sum(x) for x in amounts) if all(x is not None for x in amounts) else None


def assess(group, legs, qty, rates, close):
    if not valid(group, legs, close):
        return None
    hedge = hedge_cost(group, legs[:2], qty, rates)
    maker = buy(group, legs[2], qty, rates, True)
    if maker is None or hedge is None:
        return None
    bid, ask, ahead = bid_offer(group[legs[2][0]], legs[2][1])
    payout = D(2*qty)
    all_maker = [buy(group, leg, qty, rates, True) for leg in legs]
    taker_range = buy(group, legs[2], qty, rates)
    net = payout - sum(maker) - hedge
    return dict(cycle=group[legs[0][0]]["cycle"], quantity=qty,
                tickers="|".join(t for t,s in legs),
                decision_ms=max(group[t]["received"] for t,s in legs),
                range_bid=bid, range_ask=ask, range_bid_queue=ahead, range_cash=sum(maker),
                taker_hedge_cash=hedge, conditional_net=net,
                all_taker_net=payout-sum(taker_range)-hedge if taker_range else None,
                all_passive_net=payout-sum(sum(x) for x in all_maker) if all(all_maker) else None,
                range_price_saving=taker_range[0]-maker[0] if taker_range else None,
                range_fee_saving=taker_range[1]-maker[1] if taker_range else None)


def next_markout(observation, later, legs, rates, close):
    result = dict(next_state="missing_or_stale", next_ms=None, next_range_ask_touch=None,
                  next_range_bid_change=None, next_range_ask=None, next_hedge_cash=None,
                  hedge_worsening=None, next_conditional_net=None)
    if not valid(later, legs, close):
        return result
    end = max(later[t]["received"] for t,s in legs)
    if min(later[t]["sent"] for t,s in legs) <= observation["decision_ms"] or end-observation["decision_ms"] > 10000:
        return result
    result["next_ms"] = end
    ticker, side = legs[2]
    aq = later[ticker][side]
    opp = later[ticker]["yes"]
    if aq:
        result["next_range_ask"] = number(aq[0][0])
        result["next_range_ask_touch"] = int(result["next_range_ask"] <= observation["range_bid"])
    if opp:
        result["next_range_bid_change"] = 1-number(opp[0][0])-observation["range_bid"]
    hedge = hedge_cost(later, legs[:2], observation["quantity"], rates)
    result["next_state"] = "missing_hedge" if hedge is None else "repriced"
    if hedge is not None:
        result["next_hedge_cash"] = hedge
        result["hedge_worsening"] = hedge-observation["taker_hedge_cash"]
        result["next_conditional_net"] = 2*observation["quantity"]-observation["range_cash"]-hedge
    return result


def coefficient_limit(prices):
    """Maximum 0.0001-step fee coefficient preserving a $2 floor for this 1-unit ask vector."""
    lo, hi = 0, 10000
    while lo < hi:
        mid = (lo+hi+1)//2
        total = sum(p+fee("K",[(p,D(1))],D(mid)/10000,D(1)) for p in prices)
        if total <= 2:
            lo = mid
        else:
            hi = mid-1
    return D(lo)/10000 if sum(prices)<=2 else None


def study(path):
    events, series, markets, _, _, books, *_ = load_sample(path)
    frames = defaultdict(dict)
    rates = {}
    for (cycle,t), book in books.items():
        family = t.split("-",1)[0]
        if family in {"KXBTC","KXBTCD"}:
            frames[cycle][t] = book
            rates[t] = fees_for(series[family], events[book["event"]])
    all_rows, selected, fee_case = [], [], []
    sizes = sorted({1,10,*(cash_size(b) for b in BALANCES)})
    for cycle, group in sorted(frames.items()):
        routes = []
        for name, legs, _ in bitcoin_ranges(group, markets, series):
            if name != "bounding_thresholds_and_range":
                continue
            low, upper, bracket = (markets[t] for t,s in legs)
            if (number(low["floor_strike"])+CENT != number(bracket["floor_strike"]) or
                    number(upper["floor_strike"]) != number(bracket["cap_strike"])):
                continue
            routes.append((legs, stamp(bracket["close_time"])))
        for size in sizes:
            candidates = []
            for legs, close in routes:
                obs = assess(group, legs, size, rates, close)
                if obs is None:
                    continue
                all_rows.append(obs)
                if obs["conditional_net"] > 0:
                    candidates.append((obs,legs,close))
                all_taker = [buy(group, leg, 1, rates) for leg in legs] if size==1 else []
                if all_taker and all(all_taker) and sum(x[0] for x in all_taker)<2:
                    prices = [number(group[t][s][0][0]) for t,s in legs]
                    if any(price != cost[0] for price,cost in zip(prices,all_taker)):
                        continue  # coefficient_limit assumes a single price per leg
                    fees = [cost[1] for cost in all_taker]
                    limit = coefficient_limit(prices)
                    for i,(t,s) in enumerate(legs):
                        passive = buy(group,(t,s),1,rates,True)
                        improvement = prices[i]-passive[0] if passive else None
                        reduction = fees[i]-passive[1] if passive else None
                        fee_case.append(dict(cycle=cycle,ticker=t,side=s,taker_ask=prices[i],taker_fee=fees[i],
                            posted_bid=passive[0] if passive else None,maker_fee=passive[1] if passive else None,
                            price_improvement=improvement,fee_reduction=reduction,
                            one_passive_net=2-sum(prices)-sum(fees)+improvement+reduction if passive else None,
                            all_taker_break_even_coefficient=limit))
            if candidates:
                obs,legs,close = min(candidates,key=lambda r:(-r[0]["conditional_net"],r[0]["tickers"]))
                selected.append({**obs, **next_markout(obs,frames.get(cycle+1,{}),legs,rates,close)})
    summaries = []
    for size in sizes:
        obs = [r for r in all_rows if r["quantity"]==size]
        picks = [r for r in selected if r["quantity"]==size]
        marks = [r for r in picks if r["next_state"]=="repriced"]
        summaries.append(dict(quantity=size,baskets_observed=len(obs),distinct_routes=len({r["tickers"] for r in obs}),
              conditional_positive=sum(r["conditional_net"]>0 for r in obs),
              all_maker_complete=sum(r["all_passive_net"] is not None for r in obs),
              all_maker_positive=sum((r["all_passive_net"] or 0)>0 for r in obs),
              all_taker_positive=sum((r["all_taker_net"] or 0)>0 for r in obs),
              selected_sweeps=len(picks),next_hedges_seen=len(marks),
              next_conditional_positive=sum(r["next_conditional_net"]>0 for r in marks),
              best_conditional_net=max((r["conditional_net"] for r in obs),default=None),
              median_queue=median(r["range_bid_queue"] for r in picks) if picks else None,
              later_ask_observed=sum(r["next_range_ask_touch"] is not None for r in picks),
              next_range_touches=sum(r["next_range_ask_touch"] or 0 for r in picks),
              hedge_worsened=sum(r["hedge_worsening"]>0 for r in marks),
              max_hedge_worsening=max((r["hedge_worsening"] for r in marks),default=None)))
    capital = []
    for b in BALANCES:
        qty=cash_size(b)
        signals=[r for r in selected if r["quantity"]==qty]
        best=max(signals,key=lambda r:r["conditional_net"],default=None)
        capital.append(dict(balance=b,cash_budget=D(b)/10,qty=qty,reserve=D("3.06")*qty,
                            conditional_positive_sweeps=len(signals),
                            best_conditional_net=best["conditional_net"] if best else None,
                            best_conditional_return_on_balance=best["conditional_net"]/b if best else None,
                            max_single_leg_loss_if_stranded=max((r["range_cash"] for r in signals),default=None),
                            financial_fills_observed=0,invested_in_replay=0))
    return {"all_baskets.csv":all_rows,"selected.csv":selected,"summary.csv":summaries,
            "balances.csv":capital,"published_inversion.csv":fee_case}


def write_packet(tables, out):
    out.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(out,"w") as archive:
        for name,rows in tables.items():
            if not rows:
                raise ValueError("Fixed historical tape unexpectedly produced no rows in "+name)
            data=io.StringIO(newline="")
            w=csv.DictWriter(data,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
            archive.writestr(ZipInfo(name,(2026,11,30,0,0,0)),data.getvalue().encode("utf-8"),
                             compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=Path("phase3-evidence.zip"))
    p.add_argument("--out",type=Path,default=Path("exports/maker-evidence.zip"))
    args=p.parse_args()
    with TemporaryDirectory() as tmp, ZipFile(args.source) as z:
        member="focused/evidence.jsonl.gz"
        sums=dict(line.split("  ")[::-1] for line in z.read("SHA256SUMS.txt").decode().splitlines())
        body=z.read(member)
        if hashlib.sha256(body).hexdigest()!=sums[member]:
            raise ValueError("Tape checksum mismatch")
        tape=Path(tmp)/"focused.gz"
        tape.write_bytes(body)
        result=study(tape)
        write_packet(result,args.out)
        for r in result["summary.csv"]:
            print(r)
