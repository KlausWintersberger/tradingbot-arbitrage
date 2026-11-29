"""Summarize research coverage, public feed quality and game-level price-gap runs."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from feeds import digest, number, stamp
from nba import connect, current_groups, export_csv, pairs, tape
from paper import MAX_AGE, fee, fresh, match, sweep
from streamfeed import stream_tape


def distribution(values):
    ordered=sorted(float(x) for x in values if x is not None)
    def percentile(p):
        h=(len(ordered)-1)*p
        lo=int(h)
        return ordered[lo]+(ordered[min(lo+1,len(ordered)-1)]-ordered[lo])*(h-lo)
    return dict(n=len(ordered),**{name:percentile(p) if ordered else None for name,p in (("p50",.5),("p95",.95),("p99",.99))})


def study(db,out,transport="rest",reviews=()):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    series=defaultdict(list)
    feeds=defaultdict(Counter)
    fixtures=defaultdict(lambda:dict(pm=set(),kalshi=set(),checked=set(),accepted=set(),reasons=set(),observations=0))
    last={}
    open_gaps={}
    episodes=[]
    risk={}
    best_rebated=None
    count_overlap=count_fresh=0
    if transport=="rest":
        observations=tape(db)
    else:
        observations=stream_tape(db)

    for cycle,rows in observations:
        by_id={(m["venue"],m["market"]):b for m,b in rows}
        for m,b in rows:
            venue=m["venue"]
            key=(venue,m["market"])
            cur=(b["received"],b["exchange"],digest([b["yes"],b["no"]]))
            previous=last.get(key)
            if transport=="stream" and cur==previous:
                continue
            c=feeds[venue]
            c["books"]+=1
            c["valid"]+=int(b["valid"])
            c["decision_fresh_at_receipt"]+=int(fresh(b,b["received"]))
            http=b.get("http",{})
            if transport=="rest":
                series[venue,"http_rtt_ms"].append(http.get("rtt_ms",b["received"]-b["sent"]))
                if http.get("Age") is not None:
                    series[venue,"http_header_age_seconds"].append(float(http["Age"]))
                else:
                    c["age_header_unknown"]+=1
            if b["exchange"]:
                series[venue,"exchange_age_ms"].append(b["received"]-stamp(b["exchange"]))
            else:
                c["missing_exchange_time"]+=1
            if previous:
                c["repeat_depth" if previous[2]==cur[2] else "changed_depth"]+=1
                if previous[1] is not None and previous[1]==cur[1]:
                    c["repeat_exchange_time"]+=1
                    if previous[2]!=cur[2]:
                        c["changed_depth_same_timestamp"]+=1
            check=b.get("quote_check")
            if check:
                c["quote_checks"]+=1
                c["quote_matches"]+=int(check["match"])
                if "received" in check:
                    series[venue,"crosscheck_delay_ms"].append(check["received"]-b["received"])
            last[key]=cur
        for fixture,group in current_groups([m for m,b in rows]).items():
            teams,start=fixture
            f=fixtures[fixture]
            f["observations"]+=1
            for m in group:
                f["pm" if m["venue"]=="PM" else "kalshi"].add(m["market"])
            routes=defaultdict(list)
            for pm,k in pairs(group):
                b1,b2=[by_id[v,m["market"]] for v,m in (("PM",pm),("K",k))]
                now=max(b1["received"],b2["received"])
                pair=pm["market"],k["market"]
                reason,_=match(pm,k,reviews,now)
                f["reasons"].add(reason)
                f["checked"].add(pair)
                if reason=="reviewed":
                    f["accepted"].add(pair)
                count_overlap+=1
                jointly_fresh=all(fresh(b,now) for b in (b1,b2))
                count_fresh+=int(jointly_fresh)
                for s in ("yes","no"):
                    other="no" if pm[s]==k["yes"] else "yes"
                    walks=[sweep(book,1) for book in (b1[s],b2[other])]
                    if now>=start or max(now-b["received"] for b in (b1,b2))>MAX_AGE or any(n<1 for n,_,_ in walks):
                        continue
                    cost=sum(w[1] for w in walks)
                    fees=None if pm["rate"] is None or k["rate"] is None else sum(
                        fee(m["venue"],w[2],number(m["rate"]),Decimal(1)) for m,w in zip((pm,k),walks))
                    if fees is not None:
                        rebate=None
                        if stamp("2026-11-21T05:01:00Z")<=now<stamp("2027-01-01T05:00:00Z") and number(pm["rate"])==Decimal(".0695"):
                            rebate=Decimal(".70")*fee("PM",walks[0][2],number(pm["rate"]),Decimal(1))
                        risk_key=(pm["market"],k["market"],s)
                        outlay=cost+fees
                        if rebate is not None:
                            value=1-outlay+rebate
                            best_rebated=value if best_rebated is None else max(value,best_rebated)
                        if risk_key not in risk or outlay<risk[risk_key]["outlay"]:
                            risk[risk_key]=dict(pm=risk_key[0],kalshi=risk_key[1],pm_side=s,k_side=other,at_ms=now,
                                cost=cost,fees=fees,outlay=outlay,normal_net=1-outlay,independent_floor_net=-outlay,
                                pm_rebate_estimate=rebate,normal_net_after_rebate=1-outlay+rebate if rebate is not None else None,
                                joint_fresh=jointly_fresh,settlement=reason)
                    routes[pm[s]].append((cost,fees,now,pair,jointly_fresh,k["yes"]))
            for team,offers in routes.items():
                key=(fixture,team)
                under=[o for o in offers if o[0]<1]
                if under:
                    cost,fees,ms,ids,is_fresh,_=min(under,key=lambda o:o[0])
                    if key not in open_gaps:
                        rec=dict(teams="-".join(teams),start=start,pm_team=team,first_ms=ms,last_ms=ms,
                                 sightings=0,first_cost=cost,first_fees=fees,first_pm=ids[0],first_kalshi=ids[1],
                                 cash_at_risk_if_zero_payout=cost+fees if fees is not None else None,
                                 fresh_sightings=0,last_gap_ms=0,closed=False)
                        open_gaps[key]=rec
                        episodes.append(rec)
                    rec=open_gaps[key]
                    rec["last_gap_ms"]=max(rec["last_gap_ms"],ms-rec["last_ms"])
                    rec["last_ms"]=max(ms,rec["last_ms"])
                    rec["sightings"]+=1
                    rec["fresh_sightings"]+=int(any(o[4] for o in under))
                elif key in open_gaps and len({o[5] for o in offers})==2:
                    open_gaps.pop(key)["closed"]=True

    def write(name,fields,records):
        export_csv(out/(name+".csv"),fields.split(),records)
    games=[]
    for (teams,start),f in sorted(fixtures.items(),key=lambda x:x[0][1]):
        games.append(dict(teams="-".join(teams),start=start,pm_listings=len(f["pm"]),kalshi_listings=len(f["kalshi"]),
            pairs=len(f["checked"]),reviewed_pairs=len(f["accepted"]),assessment_groups=f["observations"],
            reasons=sorted(f["reasons"])))
    write("games","teams start pm_listings kalshi_listings pairs reviewed_pairs assessment_groups reasons",games)
    write("exposure","pm kalshi pm_side k_side at_ms cost fees outlay normal_net independent_floor_net pm_rebate_estimate normal_net_after_rebate joint_fresh settlement",risk.values())
    for e in episodes:
        e["span_ms"]=e["last_ms"]-e["first_ms"]
    write("gap_runs","teams start pm_team first_ms last_ms span_ms last_gap_ms sightings first_pm first_kalshi first_cost first_fees cash_at_risk_if_zero_payout fresh_sightings closed",episodes)
    series["both","gap_observed_span_ms"]=[e["span_ms"] for e in episodes]
    write("distributions","venue variable n p50 p95 p99",
          (dict(venue=v,variable=k,**distribution(x)) for (v,k),x in sorted(series.items())))
    columns="venue books valid decision_fresh_at_receipt missing_exchange_time age_header_unknown repeat_depth changed_depth repeat_exchange_time changed_depth_same_timestamp quote_checks quote_matches"
    write("feed_quality",columns,({k:(v if k=="venue" else c[k]) for k in columns.split()} for v,c in sorted(feeds.items())))
    checked=sum(g["pairs"] for g in games)
    accepted=sum(g["reviewed_pairs"] for g in games)
    summary=dict(distinct_games=len(games),matched_games=sum(g["pairs"]>0 for g in games),distinct_pairs=checked,
         ever_reviewed=accepted,rejected_all_observations=checked-accepted,
         rejection_rate=(checked-accepted)/checked if checked else None,overlap_assessments=count_overlap,
         jointly_fresh_assessments=count_fresh,gap_runs=len(episodes),gap_sightings=sum(e["sightings"] for e in episodes),
         best_normal_net_after_rebate=best_rebated)
    write("coverage"," ".join(summary),[summary])
    return summary


if __name__=="__main__":
    import json
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",required=True)
    cli.add_argument("--out",default="exports")
    cli.add_argument("--transport",choices=("rest","stream"),default="rest")
    cli.add_argument("--reviews")
    args=cli.parse_args()
    reviews=json.loads(Path(args.reviews).read_text()) if args.reviews else []
    with closing(connect(args.db)) as db:
        db.execute("BEGIN")
        print(json.dumps(study(db,args.out,args.transport,reviews),default=str))
