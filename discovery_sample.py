"""Bounded public GET-only market-discovery sample. Run from the repository root."""
import argparse
import gzip
from pathlib import Path
import time
from urllib.parse import quote, urlencode

from feeds import KA, PM, PublicFeed, clock, packed, stamp

# Product families reviewed before requesting depth. A changed template remains inventory only.
FAMILIES = {"KXCPI": "CPI", "KXFED": "FED", "KXFEDDECISION": "FEDDECISION",
            "KXECONSTATCPIYOY": "ECONSTAT", "KXHIGHNY": "GLOBALTEMPERATURE",
            "KXBTCD": "BTC", "KXBTC": "BTC", "KXHIGHPHIL": "GLOBALTEMPERATURE"}
INITIAL = ("KXCPI","KXFED","KXFEDDECISION","KXECONSTATCPIYOY","KXHIGHNY")
FOLLOWUP = ("KXCPI","KXBTCD","KXBTC","KXHIGHPHIL","KXPHILHIGH")
QUERIES = ("Federal Reserve", "Fed decision", "inflation", "CPI", "temperature", "Bitcoin",
           "presidential election", "GDP", "unemployment", "Oscars", "oil")


def sample(path, cycles, interval, followup=False):
    pm, k = PublicFeed(PM), PublicFeed(KA)
    with gzip.open(path, "xt", encoding="utf-8") as tape:
        def get(feed, kind, route, meta=None, **params):
            record = dict(kind=kind, venue="PM" if feed is pm else "K", route=route, params=params,
                          meta=meta or {}, sent=clock())
            try:
                data, sent, received, _ = feed.get(route, **params)
                record.update(data=data, sent=sent, received=received, http=feed.last_http)
            except (OSError, ValueError) as exc:
                record.update(received=clock(), error=str(exc))
                print("unavailable",kind, str(exc), flush=True)
            tape.write(packed(record)+"\n")
            tape.flush()
            return record.get("data", {})

        candidates = {}
        targeted = []
        pm_seen = set()
        for offset in range(0, 50 if followup else 1000, 50):
            page = get(pm,"inventory","/v1/events",limit=50,offset=offset,active="true",closed="false")
            events = page.get("events",[])
            new = {e.get("id") for e in events}-pm_seen
            pm_seen.update(new)
            if len(events)<50 or not new:
                break
        for query in (("CPI",) if followup else QUERIES):
            events=get(pm,"search","/v1/search",query=query,limit=20).get("events",[])
            for e in events:
                for m in e.get("markets") or []:
                    if m.get("status")=="MARKET_STATUS_OPEN" and m.get("active") and not m.get("closed"):
                        product=(m.get("contractTermsUrl") or "").rsplit("/",1)[-1].upper()
                        if product in {"CPIC.PDF","RDC.PDF"} and (not followup or "-uscpi-" in m["slug"] and "-mom-" in m["slug"]):
                            if m["slug"] not in targeted:
                                targeted.append(m["slug"])
        # Record one standard binary as a control when targeted open macro books are unavailable.
        if not targeted:
            events=get(pm,"control_inventory","/v1/events",limit=50,active="true",closed="false").get("events",[])
            targeted = [m["slug"] for e in events for m in (e.get("markets") or [])
                        if m.get("status")=="MARKET_STATUS_OPEN" and m.get("active") and not m.get("closed")
                        and "nba" not in m.get("slug","")][:1]

        series_data=get(k,"category_inventory","/series")
        print("Kalshi series catalog",len(series_data.get("series",[])), "PM catalog",len(pm_seen),flush=True)
        for series in (FOLLOWUP if followup else INITIAL):
            template=FAMILIES.get(series)
            info=get(k,"series","/series/"+series).get("series",{})
            page=get(k,"events","/events",series_ticker=series,status="open",with_nested_markets="true",limit=200)
            groups=[]
            for event in page.get("events",[]):
                if event.get("series_ticker")!=series:
                    continue
                active=[m for m in event.get("markets",[]) if m.get("status")=="active"
                        and m.get("close_time") and stamp(m["close_time"])>clock()+(900000 if followup else 0)]
                if active:
                    groups.append((min(stamp(m["close_time"]) for m in active),event["event_ticker"],active))
            if not template or (info.get("contract_terms_url") or "").rsplit("/",1)[-1].upper()!=template+".PDF":
                print(series,"unreviewed template",info.get("contract_terms_url"),flush=True)
                continue
            if groups:
                _,event,markets=min(groups,key=lambda g:(g[0],g[1]))
                # Hold fixed within the recording. Most liquid 24 by reported volume if capped.
                markets=sorted(markets,key=lambda m:(-float(m.get("volume_fp") or 0),m["ticker"]))[:24]
                candidates[event]=sorted(m["ticker"] for m in markets)
                print(series,event,len(markets),flush=True)
        if not candidates:
            raise RuntimeError("no reviewed Kalshi listings available")
        batch=True
        for i in range(cycles):
            for event,tickers in candidates.items():
                # Sample headline CPI near its corresponding Kalshi batch in followup mode.
                if followup and event.startswith("KXCPI-"):
                    for t in targeted[:8]:
                        get(pm,"book","/v1/markets/"+quote(t,safe="")+"/book",dict(cycle=i,ticker=t))
                if batch:
                    route="/markets/orderbooks?"+urlencode([("tickers",t) for t in tickers])
                    page=get(k,"batch",route,dict(event=event,cycle=i))
                    returned={m.get("ticker") for m in page.get("orderbooks",[])}
                    if returned==set(tickers):
                        continue
                    batch=False
                for t in tickers:
                    get(k,"single","/markets/"+quote(t,safe="")+"/orderbook",dict(event=event,cycle=i,ticker=t),depth=0)
            for t in ([] if followup and any(e.startswith("KXCPI-") for e in candidates) else targeted[:8]):
                get(pm,"book","/v1/markets/"+quote(t,safe="")+"/book",dict(cycle=i,ticker=t))
            print("completed sweep",i+1,"PM instruments",targeted[:8],flush=True)
            if i+1<cycles:
                time.sleep(interval)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--cycles",type=int,default=12)
    cli.add_argument("--interval",type=float,default=3)
    cli.add_argument("--followup",action="store_true",help="sample Bitcoin, Philadelphia and matched headline CPI listings")
    args=cli.parse_args()
    if not 1<=args.cycles<=100 or args.interval<0:
        cli.error("use 1–100 sweeps and a nonnegative interval")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    sample(args.out,args.cycles,args.interval,args.followup)
