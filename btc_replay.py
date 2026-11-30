"""Causal, read-only replay of Kalshi Bitcoin threshold and range snapshots."""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_DOWN, ROUND_FLOOR, ROUND_CEILING
from heapq import merge
from itertools import combinations, groupby
import json
from pathlib import Path
import random
import re

from discovery_analysis import bitcoin_ranges, load_sample
from feeds import kalshi_rate, number, stamp
from paper import sweep

DAY = 86400000
START = stamp("2026-11-30T00:15:00Z")
END = START + 7 * DAY
HOLDOUT = START + 5 * DAY
WINDOW = 3000
GAP = 10000
BALANCES = (100, 500, 1000, 5000, 10000)
STRATEGIES = ("bounding_thresholds_and_range", "nested")
BTC_TERMS = "https://assets.kalshi.com/contract_terms/BTC.pdf"
RULE_HASH = "7bba1b819bd027e69755c76ed082e1004eb9466e170c1ae38996cf7d52e322a6"
BASE_RULE = "If the simple average of the sixty seconds of CF Benchmarks' Bitcoin Real-Time Index (BRTI)"
THRESHOLD = re.compile(r" is above (\d+(?:\.\d+)?) at ")
CENT = D(".01")
CARRY = D(".05")


def phase3_frames(path):
    events, series, markets, _, _, books, *_ = load_sample(path)
    groups = defaultdict(dict)
    for (cycle,t), b in books.items():
        if t.partition("-")[0] in {"KXBTC","KXBTCD"}:
            groups[cycle,stamp(markets[t]["close_time"])][t] = b
    for (_,expiry), group in sorted(groups.items()):
        sent = min(b["sent"] for b in group.values())
        yield dict(cycle=sent, expiry=expiry, sent=sent, received=max(b["received"] for b in group.values()),
                   markets={t:markets[t] for t in group}, events=events, series=series, books=group,
                   complete=True, reason="", mode="legacy")


def pooled(paths):
    from btc_campaign import iter_frames
    streams = [iter_frames(p) for p in paths]
    for _, repeated in groupby(merge(*streams, key=lambda f:f["cycle"]), key=lambda f:f["cycle"]):
        first = next(repeated)
        if any(f != first for f in repeated):
            raise ValueError("conflicting captures in one UTC slot; select one source")
        yield first


def routes(frame):
    markets, series, events = frame["markets"], frame["series"], frame["events"]
    if series.get("KXBTCD",{}).get("contract_terms_url") != BTC_TERMS:
        return
    eligible, ladders = {}, defaultdict(list)
    for t in frame["books"]:
        m = markets[t]
        if (m.get("ticker")!=t or m.get("market_type")!="binary" or m.get("notional_value_dollars") is None
                or number(m["notional_value_dollars"])!=1 or stamp(m["close_time"])!=frame["expiry"]
                or m.get("status")!="active"):
            continue
        family = t.partition("-")[0]
        if family not in {"KXBTC","KXBTCD"} or not m.get("rules_secondary"):
            continue
        ev = events.get(m["event_ticker"],{})
        if ev.get("series_ticker") != family or series.get(family,{}).get("contract_terms_url") != BTC_TERMS:
            continue
        eligible[t] = m
        rule = m.get("rules_primary","")
        clause = THRESHOLD.search(rule)
        if (family == "KXBTCD" and ev.get("collateral_return_type") == "DIRECNET"
                and m.get("strike_type") == "greater" and rule.startswith(BASE_RULE)
                and clause and number(clause[1]) == number(m["floor_strike"])):
            key = m["event_ticker"], rule[:clause.start()], rule[clause.end():], m["rules_secondary"]
            ladders[key].append((number(clause[1]),t))
    for rr in bitcoin_ranges(eligible, markets, series):
        if rr[0] == STRATEGIES[0]:
            yield rr
    for strikes in ladders.values():
        for (low,a),(high,b) in combinations(sorted(strikes),2):
            if low < high:
                yield "nested", ((a,"yes"),(b,"no")), 1


def transport_ok(book, now):
    if book["status"] != "active" or not (now-WINDOW <= book["sent"] <= book["received"] <= now):
        return False
    cache_age = (book.get("http") or {}).get("Age")
    if cache_age is not None and not 0 <= number(cache_age)*1000 + now-book["received"] <= WINDOW:
        return False
    return not (book["yes"] and book["no"] and number(book["yes"][0][0])+number(book["no"][0][0]) < 1)


def carry(cost, now, expiry):
    return cost*CARRY*D(max(0,expiry+DAY-now))/D(365*DAY)


def signature(frame, ticker):
    m = frame["markets"][ticker]
    s = frame["series"][ticker.partition("-")[0]]
    e = frame["events"][m["event_ticker"]]
    return (m["close_time"],m["rules_primary"],m["rules_secondary"],m.get("strike_type"),
            m.get("floor_strike"),m.get("cap_strike"),s.get("contract_terms_url"),
            m.get("ticker"),m.get("event_ticker"),m.get("market_type"),m.get("notional_value_dollars"),
            e.get("collateral_return_type"),e.get("mutually_exclusive"),e.get("settlement_sources"),kalshi_rate(s,e))


def cash_change(walk,rate,buy,precision=D(".0001")):
    """Signed cash change at each price level, without unobserved rounding rebates."""
    total=D(0)
    for px,qty in walk:
        charge=(qty*px*(1-px)*rate).quantize(D(".000001"),rounding=ROUND_CEILING)
        total+=((-px if buy else px)*qty-charge).quantize(precision,rounding=ROUND_FLOOR)
    return total


@dataclass(frozen=True)
class Quote:
    legs: tuple
    rates: tuple
    limits: tuple
    qty: int
    floor: int
    cost: D
    trade_fee: D
    gross: D
    net: D
    signatures: tuple


def screen(frame, now):
    out = {s:{"tested":0,"complete":0,"gross":None,"net":None,"gross_route":None,"net_route":None,
              "positive":[],"observed":set()} for s in STRATEGIES}
    if not frame["complete"] or now >= frame["expiry"]:
        return out
    books, markets = frame["books"], frame["markets"]
    rates = {t:kalshi_rate(frame["series"][t.partition("-")[0]], frame["events"][m["event_ticker"]])
             for t,m in markets.items() if t in books}
    usable = {t for t,b in books.items() if rates[t] is not None and transport_ok(b,now)}
    cache = {}
    for strategy,legs,floor in routes(frame):
        group = out[strategy]
        group["tested"] += 1
        if not all(t in usable for t,_ in legs):
            continue
        group["observed"].add(legs)
        if not all(books[t][side] for t,side in legs):
            continue
        top = sum(number(books[t][s][0][0]) for t,s in legs)
        # If best prices already meet/exceed the floor, higher sizes cannot have a positive margin.
        quantities = range(1,11) if top < floor else (1,)
        for qty in quantities:
            fills = []
            for t,s in legs:
                key = (t,s,qty)
                if key not in cache:
                    n, price, levels = sweep(books[t][s],qty)
                    cache[key] = (price,-cash_change(levels,number(rates[t]),True)-price,
                                  levels[-1][0]) if n == qty else None
                if cache[key] is None:
                    break
                fills.append(cache[key])
            if len(fills) < len(legs):
                break
            if qty == 1:
                group["complete"] += 1
            cost = sum(v[0] for v in fills)
            trade_fee = sum(v[1] for v in fills)
            gross = floor*qty-cost
            net = gross-trade_fee-carry(cost+trade_fee,now,frame["expiry"])
            for key, value in (("gross", gross/qty),("net", net/qty)):
                if group[key] is None or value > group[key]:
                    group[key],group[key+"_route"] = value,legs
            if net > 0:
                group["positive"].append(Quote(legs,tuple(number(rates[t]) for t,_ in legs),
                    tuple(v[2] for v in fills),qty,floor,cost,trade_fee,gross,net,
                    tuple(signature(frame,t) for t,_ in legs)))
    for group in out.values():
        group["positive"].sort(key=lambda q:(-q.net,q.legs,q.qty))
    return out


@dataclass(frozen=True)
class Scenario:
    name: str
    lag: int
    depth: D = D(1)
    bump: D = D(0)
    drop: int | None = None
    precision: D = D(".0001")


SCENARIOS = (Scenario("base100",100),Scenario("base500",500),Scenario("base1000",1000),
             Scenario("stress1000",1000,D(".5"),CENT),Scenario("cent1000",1000,D(".5"),CENT,None,CENT),
             Scenario("stress500",500,D(".5"),CENT),Scenario("lost_first",500,D(".5"),CENT,0),
             Scenario("lost_last",500,D(".5"),CENT,-1))


def changed_depth(depth, scenario):
    # Both entries and sales are limited to 0.01-contract granularity.
    for px, qty in depth:
        size = (number(qty)*scenario.depth).quantize(CENT,rounding=ROUND_DOWN)
        if size:
            p = number(px)
            # For a sale we walk the complementary offer. Raising that offer worsens the bid.
            yield min(D(1),p+scenario.bump),size


def reservation(q, scenario):
    return sum(q.qty*(min(D(1),p+scenario.bump)+rate/4+scenario.precision/CENT)
               for p,rate in zip(q.limits,q.rates))


class Ledger:
    def __init__(self, balance, scenario):
        self.balance = self.cash = D(balance)
        self.scenario = scenario
        self.used = set()
        self.pending = {}
        self.journal = []
        self.peak_committed = self.drawdown = D(0)
        self.equity_high = D(balance)
        self.floor_value = D(0)
        self.uncertain = 0
        self.unresolved_entry_reserve = D(0)

    def propose(self, expiry, now, candidates):
        if expiry in self.used or self.uncertain:
            return
        for q in candidates:
            reserve = reservation(q,self.scenario)
            if reserve > self.cash:
                continue
            self.used.add(expiry)
            self.cash -= reserve
            self.peak_committed = max(self.peak_committed,self.balance-self.cash)
            self.pending[expiry] = dict(q=q, stage="entry", decision=now, due=now+self.scenario.lag,
                reserved=reserve, fills=[], spent=D(0), expiry=expiry)
            break

    def observe(self, frame, now):
        for expiry,p in list(self.pending.items()):
            deadline = min(p["due"]-self.scenario.lag+GAP, expiry-1)
            if now > deadline:
                self.finish(p,now,"unobserved_"+p["stage"])
                continue
            if frame["expiry"] != expiry:
                continue
            books, q = frame["books"],p["q"]
            if not frame["complete"]:
                # First failed observation in the decision window can hide fills.
                if now >= p["due"]:
                    self.finish(p,now,"unobserved_"+p["stage"])
                continue
            if any(t not in books for t,_ in q.legs):
                if now >= p["due"]:
                    self.finish(p,now,"unobserved_"+p["stage"])
                continue
            if min(books[t]["sent"] for t,_ in q.legs) < p["due"]:
                continue
            if (not all(transport_ok(books[t],now) for t,_ in q.legs) or
                tuple(signature(frame,t) for t,_ in q.legs) != q.signatures):
                self.finish(p,now,"unobserved_"+p["stage"])
                continue
            if p["stage"] == "unwind":
                self.unwind(p,books,now)
                continue
            filled = []
            for i,((t,s),limit,rate) in enumerate(zip(q.legs,q.limits,q.rates)):
                drop = self.scenario.drop is not None and i == self.scenario.drop % len(q.legs)
                depth = [] if drop else changed_depth(books[t][s],self.scenario)
                n,price,walk = sweep(depth,q.qty,min(D(1),limit+self.scenario.bump))
                filled.append((n,-cash_change(walk,rate,True,self.scenario.precision)))
            p["fills"] = filled
            p["entry"] = now
            p["spent"] = sum(cost for _,cost in filled)
            if p["spent"] > p["reserved"]:
                raise ValueError("simulated spend exceeded reserved limit")
            self.cash += p["reserved"]-p["spent"]
            p["reserved"] = D(0)
            if all(n == q.qty for n,_ in filled):
                self.finish(p,now,"full")
            elif any(n for n,_ in filled):
                p.update(stage="unwind",due=now+self.scenario.lag)
                self.mark()
            else:
                self.finish(p,now,"no_fill")
        self.mark()

    def unwind(self,p,books,now):
        proceeds = D(0)
        unsold = D(0)
        for ((t,s),rate,(qty,_)) in zip(p["q"].legs,p["q"].rates,p["fills"]):
            opposite = "yes" if s == "no" else "no"
            n, _, walk = sweep(changed_depth(books[t][opposite],self.scenario),qty)
            proceeds += max(D(0),cash_change([(1-p,z) for p,z in walk],rate,False,self.scenario.precision))
            unsold += qty-n
        self.cash += proceeds
        p.update(proceeds=proceeds, unsold=unsold)
        self.finish(p,now,"partial_residual" if unsold else "partial_closed")

    def finish(self,p,now,status):
        self.pending.pop(p["expiry"])
        missing_entry = status == "unobserved_entry"
        unknown_reserve = p["reserved"] if missing_entry else D(0)
        self.unresolved_entry_reserve += unknown_reserve
        self.cash += p["reserved"]-unknown_reserve
        floor = D(p["q"].floor*p["q"].qty) if status == "full" else D(0)
        self.floor_value += floor
        proceeds = p.get("proceeds",D(0))
        if missing_entry or status == "unobserved_unwind":
            self.uncertain += 1
        if missing_entry:
            projected = holding = None
        else:
            still_open = status in {"full","partial_residual","unobserved_unwind"}
            hold_ms = max(0,(p["expiry"]+DAY if still_open else now)-p.get("entry",now))
            holding = p["spent"]*CARRY*hold_ms/(365*DAY)
            projected = floor+proceeds-p["spent"]-holding
        rec = dict(expiry_ms=p["expiry"],decision_ms=p["decision"],entry_proxy_ms=p.get("entry"),
            actual_entry_lag_ms=p["entry"]-p["decision"] if "entry" in p else None,
            last_proxy_ms=now, status=status, route="|".join(t+":"+s for t,s in p["q"].legs),
            requested_per_leg=p["q"].qty, fills="|".join(str(n) for n,_ in p["fills"]),
            cash_spent=None if missing_entry else p["spent"], unresolved_entry_reserve=unknown_reserve,
            proposed_net=p["q"].net, cash_unwound=proceeds, unsold_qty=p.get("unsold"),
            conditional_floor=floor, carry_assumed=holding, conditional_net=projected,
            realized_proxy_net=(proceeds-p["spent"] if status in {"partial_closed","no_fill"} else None))
        self.journal.append(rec)
        self.mark()

    def mark(self):
        value = self.cash + sum(p["reserved"] for p in self.pending.values()) + self.floor_value
        self.equity_high = max(self.equity_high,value)
        self.drawdown = max(self.drawdown,self.equity_high-value)


def cluster_ci(values):
    if len(values) < 10 or len(set(values)) == 1:
        return None,None
    rng = random.Random(20261130)
    samples = sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(2000))
    return samples[49],samples[1949]


def csvout(out, name, fields, rows):
    with (out/name).open("w", encoding="utf-8",newline="") as f:
        w = csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def replay(frames,out,legacy=False,fixture=False,asof=None):
    out.mkdir(parents=True,exist_ok=True)
    asof = int(datetime.now(timezone.utc).timestamp()*1000) if asof is None else asof
    accounts, snapshots, active, episodes = {}, {}, {}, []
    counts = Counter()
    off_schedule = 0
    prev = {}
    last = -1
    def finish_episode(k, closed):
        ep=active.pop(k)
        ep.pop("route_key")
        ep["observed_close_ms"]=closed
        episodes.append(ep)
    for f in frames:
        expiry = f["expiry"]
        # Discovery failures and interrupted slots can have no HTTP response at all.
        # Their nominal slot can censor coverage but never prices a simulated order.
        now = f["received"] if f["received"] is not None else max(last,f["cycle"])
        if f["complete"] and f["received"] is None:
            raise ValueError("complete frame has no response timestamp")
        mode=f["mode"]
        if legacy and mode!="legacy" or fixture and mode!="synthetic" or (
            not fixture and not legacy and mode not in {"scheduled","opportunistic"}):
            raise ValueError("input provenance disagrees with selected replay mode")
        forward=not legacy and not fixture
        if forward and not START<=f["cycle"]<END:
            continue
        if forward and (f["cycle"] >= HOLDOUT or expiry >= HOLDOUT) and asof < END:
            continue
        if forward and mode=="scheduled" and (expiry%3600000 or f["cycle"]%5000 or
                                                not 0<expiry-f["cycle"]<=480000):
            off_schedule += 1
            continue
        if not legacy and f["complete"] and f.get("rule_sha256")!=RULE_HASH:
            raise ValueError("BTC product fingerprint missing or changed; re-review required")
        if now < last:
            raise ValueError("receipt chronology reversed")
        last=now
        split="legacy" if legacy else "synthetic" if fixture else ("holdout" if expiry>=HOLDOUT else "development")
        if mode=="opportunistic":
            split="opportunistic_"+split
        if forward and (expiry>=END or now>=END or now>asof):
            continue
        counts[split]+=1
        observed=screen(f,now)
        for strategy,group in observed.items():
            key=split,strategy,expiry
            ag=snapshots.setdefault(key,dict(frames=0,valid_frames=0,routes_tested=0,routes_complete=0,
                gross_positive_frames=0,net_positive_frames=0,best_gross_per_unit=None,best_net_per_unit=None))
            ag["frames"]+=1
            ag["routes_tested"]+=group["tested"]
            ag["routes_complete"]+=group["complete"]
            ag["valid_frames"]+=int(group["complete"]>0)
            gap=now-prev.get(key,now)>GAP
            prev[key]=now
            for metric in ("gross","net"):
                margin=group[metric]
                col="best_"+metric+"_per_unit"
                if margin is not None:
                    ag[col]=margin if ag[col] is None else max(ag[col],margin)
                ek=(*key,metric)
                if ek in active and (gap or not f["complete"] or active[ek]["route_key"] not in group["observed"]):
                    active[ek]["censored"]=True
                if margin is not None and margin>0:
                    ag[metric+"_positive_frames"]+=1
                    route=group[metric+"_route"]
                    if ek not in active:
                        active[ek]=dict(split=split,strategy=strategy,expiry_ms=expiry,metric=metric,
                            first_seen_ms=now,last_seen_ms=now,max_margin_per_unit=margin,sightings=0,
                            route_key=route, first_route="|".join(t+":"+s for t,s in route),censored=False)
                    ep=active[ek]
                    ep["last_seen_ms"]=now
                    ep["sightings"]+=1
                    ep["max_margin_per_unit"]=max(ep["max_margin_per_unit"],margin)
                elif ek in active and active[ek]["route_key"] in group["observed"] and not group["positive"]:
                    finish_episode(ek,now)
            for balance in BALANCES:
                for scenario in SCENARIOS:
                    acc=accounts.setdefault((split,strategy,balance,scenario.name),None)
                    if acc is None:
                        acc=accounts[split,strategy,balance,scenario.name]=Ledger(balance,scenario)
                    acc.observe(f,now)
                    if group["positive"]:
                        acc.propose(expiry,now,group["positive"])
    for k in list(active):
        active[k]["censored"]=True
        finish_episode(k,None)
    for acc in accounts.values():
        for p in list(acc.pending.values()):
            acc.finish(p,last,"unobserved_"+p["stage"])
    quality=[dict(split=k[0],strategy=k[1],expiry_ms=k[2],**r) for k,r in sorted(snapshots.items())]
    summary, executions = [], []
    for (split,strategy,balance,scenario), acc in sorted(accounts.items()):
        runs=[r for r in quality if r["split"]==split and r["strategy"]==strategy and r["valid_frames"]]
        values={r["expiry_ms"]:D(0) for r in runs}
        for j in acc.journal:
            if j["conditional_net"] is not None:
                values[j["expiry_ms"]]+=j["conditional_net"]
            executions.append(dict(split=split,strategy=strategy,balance=balance,scenario=scenario,**j))
        lo,hi=cluster_ci(list(values.values())) if not acc.uncertain else (None,None)
        summ=sum(values.values(),D(0)) if not acc.uncertain else None
        rows=Counter(j["status"] for j in acc.journal)
        incomplete=[j for j in acc.journal if j["status"].startswith("partial") or j["status"]=="unobserved_unwind"]
        summary.append(dict(split=split,strategy=strategy,balance=balance,scenario=scenario,
            expiries_with_quotes=len(values),attempts=len(acc.journal),full=rows["full"],
            partial=sum(rows[k] for k in ("partial_residual","partial_closed","unobserved_unwind")),
            no_fill=rows["no_fill"],unpriced=acc.uncertain,peak_cash_committed=acc.peak_committed,
            peak_utilization=acc.peak_committed/balance,cash_remaining=acc.cash,
            peak_incomplete_cash_spent=max((j["cash_spent"] for j in incomplete),default=D(0)),
            incomplete_cash_loss_upper=sum((max(D(0),j["cash_spent"]-j["cash_unwound"]) for j in incomplete),D(0)),
            conditional_net=summ,conditional_return=summ/balance if summ is not None else None,
            cash_realized_proxy=sum((j["realized_proxy_net"] or D(0) for j in acc.journal),D(0)),
            unresolved_entry_reserve=acc.unresolved_entry_reserve,
            marked_drawdown=acc.drawdown,positive_expiries=sum(v>0 for v in values.values()),
            mean_net_per_expiry_lo95=lo,mean_net_per_expiry_hi95=hi))
    sf="split strategy balance scenario expiries_with_quotes attempts full partial no_fill unpriced peak_cash_committed peak_utilization cash_remaining unresolved_entry_reserve peak_incomplete_cash_spent incomplete_cash_loss_upper conditional_net conditional_return cash_realized_proxy marked_drawdown positive_expiries mean_net_per_expiry_lo95 mean_net_per_expiry_hi95".split()
    ef="split strategy balance scenario expiry_ms decision_ms entry_proxy_ms actual_entry_lag_ms last_proxy_ms status route requested_per_leg fills cash_spent unresolved_entry_reserve proposed_net cash_unwound unsold_qty conditional_floor carry_assumed conditional_net realized_proxy_net".split()
    of="split strategy expiry_ms metric first_seen_ms last_seen_ms max_margin_per_unit sightings first_route censored observed_close_ms".split()
    qf="split strategy expiry_ms frames valid_frames routes_tested routes_complete gross_positive_frames net_positive_frames best_gross_per_unit best_net_per_unit".split()
    for name,fields,rows in (("btc_metrics.csv",sf,summary),("btc_attempts.csv",ef,executions),
                             ("btc_episodes.csv",of,episodes),("btc_expiries.csv",qf,quality)):
        csvout(out,name,fields,rows)
    run=dict(frames=dict(counts),rejected_off_schedule=off_schedule,latency_source="public REST later-observation proxies",source_freshness="unknown",
             holdout_sealed=asof<END and not legacy and not fixture,inputs="phase3 historical diagnostic" if legacy else "synthetic commissioning" if fixture else "forward BTC campaign",
             campaign_start_ms=START,campaign_end_ms=END)
    primary_expiries={r["expiry_ms"] for r in quality if r["strategy"]==STRATEGIES[0] and
                      r["split"] in {"development","holdout"} and r["valid_frames"]}
    primary_days={(x-START)//DAY for x in primary_expiries}
    run["distinct_primary_expiries"]=len(primary_expiries)
    run["distinct_primary_days"]=len(primary_days)
    run["adequate_campaign_coverage"]=(len(primary_expiries)>=30 and len(primary_days)>=7 and asof>=END)
    # Each balance is a sensitivity for one fixed identical route, never independent evidence.
    adequate=[m for m in summary if m["split"]=="holdout" and m["strategy"]==STRATEGIES[0] and
              m["scenario"]=="stress1000" and m["expiries_with_quotes"]>=10 and m["unpriced"]==0 and
              m["positive_expiries"]>=3 and (m["mean_net_per_expiry_lo95"] or 0)>0]
    run["conditional_research_gate_balances"]=[m["balance"] for m in adequate] if run["adequate_campaign_coverage"] else []
    (out/"btc_replay.json").write_text(json.dumps(run,indent=2)+"\n",encoding="utf-8")
    return run


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    src=cli.add_mutually_exclusive_group(required=True)
    src.add_argument("--db",action="append",type=Path,help="repeat for disjoint or identical portable SQLite shards")
    src.add_argument("--phase3",type=Path,help="historical focused evidence.jsonl.gz; always its own split")
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--fixture",action="store_true",help="accept only synthetic SQLite commissioning frames")
    cli.add_argument("--campaign-start",default="2026-11-30T00:15:00Z")
    args=cli.parse_args()
    if stamp(args.campaign_start)!=START:
        cli.error("start differs from the frozen campaign")
    if args.phase3 and args.fixture:
        cli.error("choose one provenance")
    data=phase3_frames(args.phase3) if args.phase3 else pooled(args.db)
    print(json.dumps(replay(data,args.out,legacy=bool(args.phase3),fixture=args.fixture)))
