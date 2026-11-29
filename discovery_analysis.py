"""Offline, descriptive feasibility analysis of a discovery_sample.py recording."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal as D, ROUND_CEILING
import gzip
from itertools import combinations
import json
from pathlib import Path
import re

from discovery_sample import FAMILIES
from feeds import complement, kalshi_rate, levels, number, pm_api_fee, stamp
from paper import fee, sweep


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def load_sample(path):
    events, series, markets, pm_markets, pm_events = {}, {}, {}, {}, {}
    books, inventory, routes, issues = {}, Counter(), [], []
    with gzip.open(path,"rt",encoding="utf-8") as tape:
        for line in tape:
            row=json.loads(line)
            kind, data, meta=row["kind"], row.get("data",{}), row["meta"]
            if "error" in row:
                issues.append((kind,row["route"],row["error"]))
                continue
            if kind=="category_inventory":
                inventory.update(s.get("category") or "(unclassified)" for s in data.get("series",[]))
            if kind=="series":
                s=data["series"]
                series[s["ticker"]]=s
            if kind in {"inventory","search","control_inventory"}:
                for e in data.get("events",[]):
                    pm_events[e["id"]]=e
                    for m in e.get("markets") or []:
                        pm_markets[m["slug"]]=m
                routes.append(dict(kind=kind,query=row["params"].get("query"),offset=row["params"].get("offset"),
                                   events=len(data.get("events",[]))))
            if kind=="events":
                for e in data.get("events",[]):
                    events[e["event_ticker"]]=e
                    markets.update((m["ticker"],m) for m in e.get("markets",[]))
            if kind not in {"batch","single","book"}:
                continue
            if kind=="batch":
                prices=[(b["ticker"],b["orderbook_fp"]) for b in data["orderbooks"]]
            elif kind=="single":
                prices=[(meta["ticker"],data["orderbook_fp"])]
            else:
                prices=[(meta["ticker"],data["marketData"])]
            for ticker,raw in prices:
                if kind=="book":
                    if raw["marketSlug"]!=ticker:
                        raise ValueError("PM slug mismatch")
                    if any(x["px"]["currency"]!="USD" for x in raw.get("offers",[])+raw.get("bids",[])):
                        raise ValueError("unexpected quote currency")
                    yes=levels((x["px"]["value"],x["qty"]) for x in raw.get("offers",[]))
                    no=complement((x["px"]["value"],x["qty"]) for x in raw.get("bids",[]))
                    status=raw.get("state")
                    exchange=raw.get("transactTime")
                else:
                    yes=complement(raw["no_dollars"] or [])
                    no=complement(raw["yes_dollars"] or [])
                    if markets[ticker]["event_ticker"]!=meta["event"]:
                        raise ValueError("book event mismatch")
                    status=markets[ticker]["status"]
                    exchange=None
                key=(meta["cycle"],ticker)
                # A partial batch can precede the fallback single reads. Retain the latter.
                books[key]=dict(ticker=ticker,event=meta.get("event"),venue=row["venue"],cycle=key[0],
                                yes=yes,no=no,received=row["received"],sent=row["sent"],http=row["http"],
                                exchange=exchange,status=status)
    return events,series,markets,pm_markets,pm_events,books,inventory,routes,issues


def portfolios(series, members, event):
    tickers=sorted(members)
    if series in {"KXCPI","KXFED","KXBTCD"} and event.get("collateral_return_type")=="DIRECNET":
        for comparator in ("greater","greater_or_equal"):
            strikes=sorted((number(m["floor_strike"]),t) for t,m in members.items()
                           if m.get("strike_type")==comparator and m.get("floor_strike") is not None)
            for (lo,a),(hi,b) in combinations(strikes,2):
                if lo<hi:
                    yield "nested",((a,"yes"),(b,"no")),1
    if event.get("mutually_exclusive") is True and len(tickers)>1:
        for a,b in combinations(tickers,2):
            yield "exclusive_pair",((a,"no"),(b,"no")),1
        if len(tickers)>2:
            yield "exclusive_basket",tuple((t,"no") for t in tickers),len(tickers)-1
        # Sum of all YES offers is descriptive only. Exclusivity does not establish exhaustion.
        active={m["ticker"] for m in event["markets"] if m["status"]=="active"}
        if set(tickers)==active:
            yield "yes_basket_conditional",tuple((t,"yes") for t in tickers),1


def cost_of(legs, books, rates, qty, stress=False, cent_precision=False):
    total=fees=D(0)
    for ticker,side in legs:
        book=books[ticker]
        if rates[ticker] is None:
            return None
        depth=book[side]
        if stress:
            depth=[(min(D(1),number(p)+D(".01")),number(size)/2) for p,size in depth]
        filled,cost,fills=sweep(depth,qty)
        if filled!=qty:
            return None
        leg_fee=fee(book["venue"],fills,number(rates[ticker]),D("1.5" if stress else "1"))
        if cent_precision and book["venue"]=="K":
            leg_fee=(cost+leg_fee).quantize(D(".01"),rounding=ROUND_CEILING)-cost
        fees+=leg_fee
        total+=cost
    return total,fees


def best_no_subset(group,rates,qty):
    """At most one YES. Incremental worst-case value of adding NO = qty - its all-in cost."""
    legs=[]
    for t in sorted(group):
        cost=cost_of([(t,"no")],group,rates,qty)
        if cost and sum(cost)<qty:
            legs.append((t,"no"))
    return tuple(legs)


def pm_strike(m):
    rule=m.get("description") or ""
    matches=list(re.finditer(r"\bis above (-?\d+(?:\.\d+)?)%",rule,flags=re.I))
    if len(matches)==1 and m.get("contractTermsUrl","").endswith("/CPIC.pdf"):
        x=matches[0]
        return number(x.group(1)), rule[:x.start(1)]+"{strike}"+rule[x.end(1):]
    return None


def pm_routes(group,market):
    by_rule=defaultdict(list)
    for t in sorted(group):
        sides=market[t].get("marketSides") or []
        if len(sides)!=2 or {(s.get("long"),s.get("description")) for s in sides}!={(True,"Yes"),(False,"No")}:
            continue
        yield "same_binary",((t,"yes"),(t,"no")),1
        strike=pm_strike(market[t])
        if strike:
            by_rule[strike[1]].append((strike[0],t))
    for strikes in by_rule.values():
        for (lo,a),(hi,b) in combinations(sorted(strikes),2):
            if lo<hi:
                yield "nested",((a,"yes"),(b,"no")),1
    if set(group)=={"rdc-usfed-fomc-2026-12-09-"+x for x in ("cut25","cut50","nochng","hike25","hike50")}:
        tickers=sorted(group)
        for a,b in combinations(tickers,2):
            yield "exclusive_pair",((a,"no"),(b,"no")),1
        yield "exclusive_basket",tuple((t,"no") for t in tickers),len(tickers)-1
        yield "yes_basket_conditional",tuple((t,"yes") for t in tickers),1


def diagnostic_pairs(group,market):
    # Explicitly date- and product-pinned ordinary-outcome comparisons. Never approved matches.
    fed={"cut25":"C25","cut50":"C26","nochng":"H0","hike25":"H25","hike50":"H26"}
    for t in group:
        k=None
        if t.startswith("rdc-usfed-fomc-2026-12-09-"):
            code=fed.get(t.rsplit("-",1)[1])
            if code:
                k="KXFEDDECISION-26DEC-"+code
        if t.startswith("cpic-uscpi-nov-mom-2026-12-10-") and pm_strike(market[t]):
            strike=pm_strike(market[t])[0]
            k=next((u for u in group if u.startswith("KXCPI-26NOV-T") and
                    number(u.split("-T",1)[-1])==strike),None)
        if k in group:
            for side,other in (("yes","no"),("no","yes")):
                yield "cross_terms_rejected",((t,side),(k,other)),1


def bitcoin_ranges(group,markets,series):
    """Implication and disjointness in two BTC families with identical observations."""
    if not all(series.get(f,{}).get("contract_terms_url")=="https://assets.kalshi.com/contract_terms/BTC.pdf"
               for f in ("KXBTC","KXBTCD")):
        return
    groups=defaultdict(lambda: ([],[]))
    for ticker in group:
        family=ticker.split("-",1)[0]
        if family not in {"KXBTC","KXBTCD"}:
            continue
        m=markets[ticker]
        rule=m["rules_primary"]
        if not rule.startswith("If the simple average of the sixty seconds of CF Benchmarks' Bitcoin Real-Time Index (BRTI)"):
            continue
        clause=re.search(r" is (above (\d+(?:\.\d+)?)|between (\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)) at ",rule)
        if not clause:
            continue
        key=(m["close_time"],m["event_ticker"].split("-",1)[1],rule[:clause.start()],rule[clause.end():],m["rules_secondary"])
        thresholds,bins=groups[key]
        if family=="KXBTCD" and m["strike_type"]=="greater" and clause[2] and number(clause[2])==number(m["floor_strike"]):
            thresholds.append((number(clause[2]),ticker))
        if family=="KXBTC" and m["strike_type"]=="between" and clause[3] and (
                number(clause[3]),number(clause[4]))==(number(m["floor_strike"]),number(m["cap_strike"])):
            bins.append((number(clause[3]),number(clause[4]),ticker))
    for thresholds,bins in groups.values():
        for floor,cap,r in bins:
            lower=sorted((v,t) for v,t in thresholds if v<floor)
            upper=sorted((v,t) for v,t in thresholds if v>=cap)
            for _,t in lower:
                yield "range_implies_threshold",((t,"yes"),(r,"no")),1
            for _,t in upper:
                yield "range_disjoint_threshold",((t,"no"),(r,"no")),1
            if lower and upper:
                yield "bounding_thresholds_and_range",((lower[-1][1],"yes"),(upper[0][1],"no"),(r,"no")),2


def analyze(source,out):
    out.mkdir(parents=True,exist_ok=True)
    events,series,markets,pm,pm_events,books,inventory,queries,issues=load_sample(source)
    observed=defaultdict(dict)
    parents={m["slug"]:e["slug"] for e in pm_events.values() for m in e.get("markets") or []}
    cross=defaultdict(dict)
    quality=[]
    for (cycle,t),b in books.items():
        observed[cycle,b["event"] or "PM:"+parents[t]][t]=b
        cross[cycle][t]=b
        spread=number(b["yes"][0][0])+number(b["no"][0][0])-1 if b["yes"] and b["no"] else None
        quality.append(dict(cycle=cycle,ticker=t,venue=b["venue"],sent=b["sent"],received=b["received"],
            rtt_ms=b["http"]["rtt_ms"],source_age_ms=b["received"]-stamp(b["exchange"]) if b["exchange"] else None,
            cache_age_s=b["http"].get("Age"),spread=spread,yes_levels=len(b["yes"]),no_levels=len(b["no"]),
            yes_top_qty=b["yes"][0][1] if b["yes"] else None,no_top_qty=b["no"][0][1] if b["no"] else None))
    results=[]
    for cycle,group in cross.items():
        observed[cycle,"cross"]=group
        if any(t.startswith("KXBTCD-") for t in group):
            observed[cycle,"bitcoin"]=group
    for (cycle,event_id),group in sorted(observed.items()):
        expiry_by_t={t:stamp(markets[t]["close_time"] if b["venue"]=="K" else pm[t]["endDate"])
                     for t,b in group.items()}
        rates={t:(pm_api_fee(b["received"]) if b["venue"]=="PM" else
                  kalshi_rate(series[events[b["event"]]["series_ticker"]],events[b["event"]])) for t,b in group.items()}
        exclusive=False
        if event_id=="bitcoin":
            family="K_BTC_BRIDGE"
            routes=bitcoin_ranges(group,markets,series)
        elif event_id=="cross":
            family="CROSS"
            routes=diagnostic_pairs(group,pm)
        elif event_id.startswith("PM:"):
            family="PM_"+next(iter(group)).split("-",1)[0].upper()
            routes=pm_routes(group,pm)
            exclusive=family=="PM_RDC" and len(group)==5 and event_id=="PM:usfed-fomc-2026-12-09"
        else:
            event=events[event_id]
            family=event["series_ticker"]
            if series[family]["contract_terms_url"].rsplit("/",1)[-1].upper()!=FAMILIES[family]+".PDF":
                continue
            routes=portfolios(family,{t:markets[t] for t in group},event)
            exclusive=event.get("mutually_exclusive") is True
        cases=[(name,legs,payout,(1,10)) for name,legs,payout in routes]
        if exclusive:
            for qty in (1,10):
                legs=best_no_subset(group,rates,qty)
                if len(legs)>=2:
                    cases.append(("best_quoted_no_subset",legs,len(legs)-1,(qty,)))
        for strategy,legs,payout,quantities in cases:
            latest=max(group[t]["received"] for t,s in legs)
            span=latest-min(group[t]["sent"] for t,s in legs)
            expiry=max(expiry_by_t[t] for t,s in legs)
            if any(b["status"] not in {"active","MARKET_STATE_OPEN"} or
                   (b["yes"] and b["no"] and number(b["yes"][0][0])+number(b["no"][0][0])<1)
                   for b in (group[t] for t,s in legs)) or latest>=min(expiry_by_t[t] for t,s in legs):
                continue
            top=min((number(group[t][s][0][1]) if group[t][s] else D(0)) for t,s in legs)
            cap=min(sum((number(size) for _,size in group[t][s]),D(0)) for t,s in legs)
            for qty in quantities:
                base=cost_of(legs,group,rates,qty)
                stress=cost_of(legs,group,rates,qty,True)
                cent=cost_of(legs,group,rates,qty,cent_precision=True) if base else None
                principal=sum(base) if base else None
                leg_costs=[cost_of([(t,s)],group,rates,qty) for t,s in legs] if base else []
                pm_fees=sum((x[1] for (t,_),x in zip(legs,leg_costs) if group[t]["venue"]=="PM"),D(0))
                pm_source=[latest-stamp(group[t]["exchange"]) for t,s in legs if group[t]["exchange"]]
                days=max(D(0),D(expiry-latest)/86400000)+1 if expiry else None
                carry=principal*D(".05")*days/365 if days is not None and base else None
                results.append(dict(series=family,event=event_id,strategy=strategy,cycle=cycle,
                    legs="|".join(t+":"+s for t,s in legs),qty=qty,last_receipt_ms=latest,window_ms=span,
                    top_capacity=top,full_depth_capacity=cap,assumed_payout=qty*payout,
                    price=base[0] if base else None,fees=base[1] if base else None,gross=qty*payout-base[0] if base else None,
                    principal=principal,net=qty*payout-principal if base else None,
                    net_with_pm_rebate=qty*payout-principal+pm_fees*D(".70") if base else None,
                    net_cent_precision=qty*payout-sum(cent) if cent else None,
                    worst_single_fill_loss=max((sum(x) for x in leg_costs),default=None),
                    pm_oldest_source_ms=max(pm_source,default=None),
                    relation=("rejected" if strategy=="cross_terms_rejected" else "exhaustion_unverified" if strategy=="yes_basket_conditional" else "conditional_on_joint_rules"),
                    stress_net=qty*payout-sum(stress) if stress else None,days_assumed=days,
                    annual_5pct_carry=carry,net_after_carry=qty*payout-principal-carry if carry is not None else None))
    for name,rows in (("books",quality),("portfolios",results),("pm_queries",queries)):
        if not rows:
            raise ValueError("missing expected evidence: "+name)
        write_csv(out/(name+".csv"),list(rows[0]),rows)
    groups=defaultdict(list)
    for row in results:
        groups[row["series"],row["strategy"],row["qty"]].append(row)
    summary_rows=[]
    for (family,strategy,qty),rows in sorted(groups.items()):
        filled=[r for r in rows if r["net"] is not None and r["window_ms"]<=3000]
        summary_rows.append(dict(series=family,strategy=strategy,qty=qty,observations=len(rows),
            distinct_routes=len({r["legs"] for r in rows}),complete_within_3s=len(filled),
            positive_net=sum(r["net"]>0 for r in filled),
            positive_with_rebate=sum(r["net_with_pm_rebate"]>0 for r in filled),
            best_gross=max((r["gross"] for r in filled),default=None),
            best_net=max((r["net"] for r in filled),default=None),
            best_after_carry=max((r["net_after_carry"] for r in filled),default=None),
            best_with_rebate=max((r["net_with_pm_rebate"] for r in filled),default=None),
            best_stress=max((r["stress_net"] for r in filled if r["stress_net"] is not None),default=None)))
    write_csv(out/"summary.csv",list(summary_rows[0]),summary_rows)
    seen={b["ticker"] for b in books.values()}
    catalog=[dict(venue="K",market=t,event=m["event_ticker"],title=m.get("yes_sub_title"),volume=m.get("volume_fp"),
                  open_interest=m.get("open_interest_fp"),definition=series[events[m["event_ticker"]]["series_ticker"]]["contract_terms_url"],
                  collateral_type=events[m["event_ticker"]].get("collateral_return_type"),exclusive=events[m["event_ticker"]].get("mutually_exclusive"),
                  rules=m["rules_primary"],secondary=m.get("rules_secondary")) for t,m in markets.items() if t in seen]
    for t in sorted(seen.intersection(pm)):
        m=pm[t]
        catalog.append(dict(venue="PM",market=t,event=parents[t],title=m.get("question"),volume=m.get("volume"),
                            open_interest=None,definition=m.get("contractTermsUrl"),collateral_type=None,exclusive=None,
                            rules=m.get("description"),secondary=None))
    write_csv(out/"listings.csv",list(catalog[0]),catalog)
    summary=dict(kalshi_series_by_category=inventory,pm_distinct_events_including_search=len(pm_events),
                 pm_distinct_market_slugs_including_search=len(pm),pm_events_by_category=Counter(str(e.get("category")) for e in pm_events.values()),issues=issues)
    (out/"inventory.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    analyze(args.source,args.out)
