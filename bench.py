"""Benchmark observed REST timings and deterministic in-process decision paths."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import platform
import sys
from time import perf_counter_ns

from feeds import complement, levels
from nba import connect, export_csv, pairs, tape
from paper import CASES, Paper, match
from streamfeed import KalshiBook
from study import distribution


def benchmark(db,out,rounds=500):
    samples=defaultdict(list)
    rows0=None
    for cycle,rows in tape(db):
        if not rows0 and list(pairs([m for m,b in rows])):
            rows0=rows
        for m,b in rows:
            v=m["venue"]
            h=b.get("http",{})
            samples["live",v+" HTTP request to body","ms"].append(h.get("rtt_ms",b["received"]-b["sent"]))
            if "decode_ms" in h:
                samples["live",v+" JSON decode","ms"].append(h["decode_ms"])
            if "processing_ms" in b:
                samples["live",v+" book normalization","ms"].append(b["processing_ms"])
    for write,cpu,rss in db.execute("SELECT write_ms,cpu_pct,rss_mib FROM batches WHERE ready IS NOT NULL"):
        for k,x,u in (("SQLite durable game write",write,"ms"),("process CPU, one core",cpu,"%"),("resident memory",rss,"MiB")):
            if x is not None:
                samples["live",k,u].append(x)
    for compute,req,receipt in db.execute("SELECT compute_ms,request_to_decision_ms,receipt_to_decision_ms FROM probes"):
        for k,x in (("guarded simulator evaluation",compute),("first request to decision",req),("last receipt to decision",receipt)):
            samples["live",k,"ms"].append(x)
    if rows0:
        markets=[m for m,b in rows0]
        pm,k=next(pairs(markets))
        kb=next(b for m,b in rows0 if m["venue"]=="K" and m["market"]==k["market"])
        raw=kb["raw"]["orderbook_fp"]
        no_bids=raw["no_dollars"] or []
        yes_bids=raw["yes_dollars"] or []
        before=lambda:(complement(levels(no_bids)),complement(levels(yes_bids)))
        after=lambda:(complement(no_bids),complement(yes_bids))
        if before()!=after():
            raise ValueError("depth equivalence failed")
        frame={"type":"orderbook_snapshot","sid":1,"seq":1,"msg":{
            "market_ticker":k["market"],"yes_dollars_fp":yes_bids,"no_dollars_fp":no_bids}}
        favorable={"yes":[[".40","2"],[".41","8"]],"no":[[".64","10"]],"sent":100,"received":101,
                   "valid":True,"raw":{},"exchange":None}
        synthetic=[dict(m,terms=["controlled benchmark"],rule_hash="bench",rate=".07",start=1000000) for m in (pm,k)]
        synthetic[1].update(yes=pm["no"],no=pm["yes"])
        review=dict(markets=[m["market"] for m in synthetic],hashes=["bench","bench"],evidence="benchmark",
                    abnormal={c:[[1,0],[0,1]] for c in CASES},reviewed_ms=0,expires_ms=1000000)
        reason,payouts=match(*synthetic,[review],101)
        assert reason=="reviewed"
        model=Paper()
        def full_signal():
            engine=Paper()
            engine.observe(synthetic,[favorable,favorable],101,[review])
            if not engine.pending:
                raise ValueError("favorable control did not reach a paper decision")
        cases=[("fixture matching",lambda:list(pairs(markets))),
               ("rule review",lambda:match(*synthetic,[review],101)),
               ("favorable arbitrage sizing",lambda:model.quotes(synthetic,[favorable]*2,["yes","yes"],payouts)),
               ("favorable paper decision",full_signal),
               ("Kalshi normalize before",before),("Kalshi normalize after",after),
               ("Kalshi WS snapshot reconstruction",lambda:KalshiBook().update(frame))]
        if yes_bids:
            delta={"type":"orderbook_delta","sid":1,"seq":2,"msg":{"market_ticker":k["market"],"side":"yes",
                       "price_dollars":yes_bids[0][0],"delta_fp":".01"}}
            def time_delta():
                book=KalshiBook()
                book.update(frame)
                t=perf_counter_ns()
                book.update(delta)
                return (perf_counter_ns()-t)/1e6
            samples["replay","Kalshi WS single delta reconstruction","ms"]=[time_delta() for _ in range(rounds)]
        for i in range(rounds+5):
            for name,fn in (cases if i%2==0 else reversed(cases)):
                start=perf_counter_ns()
                fn()
                elapsed=(perf_counter_ns()-start)/1e6
                if i>=5:
                    samples["replay",name,"ms"].append(elapsed)
    results=[dict(mode=mode,metric=metric,unit=unit,**distribution(values)) for (mode,metric,unit),values in sorted(samples.items())]
    root=Path(out)
    root.mkdir(exist_ok=True,parents=True)
    export_csv(root/"benchmarks.csv","mode metric unit n p50 p95 p99".split(),results)
    print(json.dumps(dict(replay_host=platform.system(),python=sys.version.split()[0],rounds=rounds,results=results)))
    return results


async def handshake(out):
    from websockets.asyncio.client import connect as ws_connect
    from streamfeed import URL
    rows=[]
    for venue,url in URL.items():
        start=perf_counter_ns()
        try:
            async with ws_connect(url,open_timeout=10,close_timeout=2):
                status,detail=101,"connected without subscribing"
        except Exception as exc:
            status=getattr(getattr(exc,"response",None),"status_code",None)
            detail=type(exc).__name__
        rows.append(dict(venue=venue,http_status=status,result=detail,elapsed_ms=(perf_counter_ns()-start)/1e6))
    export_csv(Path(out)/"handshakes.csv","venue http_status result elapsed_ms".split(),rows)
    print(json.dumps(rows))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",required=True)
    cli.add_argument("--out",default="exports")
    cli.add_argument("--rounds",type=int,default=500)
    cli.add_argument("--handshake",action="store_true",help="test public production socket reachability once without credentials or subscriptions")
    args=cli.parse_args()
    if args.rounds<1:
        cli.error("rounds must be positive")
    with closing(connect(args.db)) as db:
        db.execute("BEGIN")
        benchmark(db,args.out,args.rounds)
    if args.handshake:
        import asyncio
        asyncio.run(handshake(args.out))
