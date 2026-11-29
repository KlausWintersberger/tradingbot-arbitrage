"""NBA pregame collector, CSV exporter and reproducible paper simulator."""
import argparse
import csv
import json
import logging
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import groupby, product
from pathlib import Path

from feeds import PM, KA, PublicFeed, clock, digest, packed, pm_discover, kalshi_discover, snapshot, number, compare_quote
from paper import Paper, MAX_AGE

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;
CREATE TABLE IF NOT EXISTS instruments (
 key TEXT PRIMARY KEY, venue TEXT NOT NULL, market TEXT NOT NULL, definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS books (
 id INTEGER PRIMARY KEY, cycle INTEGER NOT NULL, ref TEXT NOT NULL REFERENCES instruments(key),
 sent INTEGER NOT NULL, received INTEGER NOT NULL, body TEXT NOT NULL, UNIQUE(cycle,ref));
CREATE INDEX IF NOT EXISTS replay ON books(cycle,received,id);
CREATE TABLE IF NOT EXISTS issues (ms INTEGER, stage TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS resolutions (pm TEXT, kalshi TEXT, observed_ms INTEGER,
 pm_yes TEXT, k_yes TEXT, evidence TEXT, PRIMARY KEY(pm,kalshi));
"""
def connect(path):
    db=sqlite3.connect(path,timeout=5)
    db.executescript(SCHEMA)
    return db

def issue(db,stage,msg):
    logging.warning("%s: %s",stage,msg)
    db.execute("INSERT INTO issues VALUES(?,?,?)",(clock(),stage,str(msg)))
    db.commit()

def save(db,cycle,m,b):
    key=digest(m)
    with db:
        db.execute("INSERT OR IGNORE INTO instruments VALUES(?,?,?,?)",(key,m["venue"],m["market"],packed(m)))
        db.execute("INSERT OR IGNORE INTO books(cycle,ref,sent,received,body) VALUES(?,?,?,?,?)",
                   (cycle,key,b["sent"],b["received"],packed(b)))

def current_groups(markets):
    groups={}
    for m in markets:
        k=(tuple(sorted([m["yes"],m["no"]])),m["start"])
        groups.setdefault(k,[]).append(m)
    return groups

def pairs(markets):
    for group in current_groups(markets).values():
        pm=[m for m in group if m["venue"]=="PM"]
        ks=[m for m in group if m["venue"]=="K"]
        if len(pm)==1 and len({m["event"] for m in ks})==1 and len({m["yes"] for m in ks})==len(ks):
            for k in ks:
                yield pm[0],k

def collect(db,args):
    feeds=[PublicFeed(PM),PublicFeed(KA)]
    discover=[pm_discover,kalshi_discover]
    universe=[[],[]]
    refresh=[0,0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        n=0
        while not args.cycles or n<args.cycles:
            now=clock()
            jobs={i:pool.submit(discover[i],feeds[i],now,now+args.hours*3600000)
                  for i in range(2) if now>=refresh[i]}
            for i,job in jobs.items():
                try:
                    universe[i]=job.result()
                    refresh[i]=clock()+30000
                except (OSError,KeyError,ValueError,TypeError,ArithmeticError) as exc:
                    universe[i]=[]
                    refresh[i]=clock()+5000
                    issue(db,"discovery "+str(i),exc)
            markets=universe[0]+universe[1]
            eligible=[m for m in markets if m["start"]>clock()]
            # Only the nearest N game identities; record both venues even without a match.
            grouped=current_groups(eligible)
            selected=sorted(grouped,key=lambda k:(k[1],k[0]))[:args.games]
            cycle=clock()
            counts={"PM":0,"K":0}
            for key in selected:
                group=grouped[key]
                def pull(venue,feed):
                    result=[]
                    for m in group:
                        if m["venue"]==venue and clock()<m["start"]:
                            try:
                                book=snapshot(feed,m)
                                if args.verify and n==0:
                                    book["quote_check"]=compare_quote(feed,m,book)
                                    logging.info("quote_check %s %s",m["market"],book["quote_check"])
                                result.append((m,book,None))
                            except (OSError,KeyError,ValueError,TypeError,ArithmeticError) as exc:
                                result.append((m,None,str(exc)))
                    return result
                futures=[pool.submit(pull,v,f) for v,f in zip(("PM","K"),feeds)]
                for future in futures:
                    for m,b,error in future.result():
                        if error:
                            issue(db,m["market"],error)
                        else:
                            save(db,cycle,m,b)
                            counts[m["venue"]]+=1
            logging.info("cycle=%s books=%s matched_contract_pairs=%s",cycle,counts,len(list(pairs(eligible))))
            if args.require_both and (min(counts.values())==0 or not list(pairs([m for k in selected for m in grouped[k]]))):
                raise RuntimeError("live smoke test lacks two venues and a matched pregame fixture")
            n+=1
            if not args.cycles or n<args.cycles:
                time.sleep(args.interval)

def export_csv(path,columns,rows):
    with path.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=columns,extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:packed(v) if isinstance(v,(list,dict)) else v for k,v in row.items()})

def tape(db):
    for cycle, rows in groupby(db.execute("""SELECT cycle,definition,body FROM books
        JOIN instruments ON key=ref ORDER BY cycle,received,id"""),lambda r:r[0]):
        yield cycle,[(json.loads(m),json.loads(b)) for _,m,b in rows]

SIGNAL="pm kalshi pm_side k_side first_ms last_ms eligible reason qty top_sum cost fees slippage gross normal_net net roi payout limits rates".split()
FILLS="pm kalshi pm_side k_side decision_ms observed_ms requested pm_qty k_qty pm_cost k_cost pm_fee k_fee pm_fill_ms k_fill_ms unhedged status settled_ms holding_ms pnl".split()

def replay(db,models,reviews):
    resolutions=iter(db.execute("SELECT pm,kalshi,observed_ms,pm_yes,k_yes FROM resolutions ORDER BY observed_ms"))
    settlement=next(resolutions,None)
    for _,rows in tape(db):
        books={(m["venue"],m["market"]):b for m,b in rows}
        markets=[m for m,_ in rows]
        ordered=[]
        for a,b in pairs(markets):
            quotes=[books[(m["venue"],m["market"])] for m in (a,b)]
            now=max(q["received"] for q in quotes)
            ordered.append((now,a,b,quotes))
        for now,a,b,quotes in sorted(ordered,key=lambda item:item[0]):
            while settlement and settlement[2]<=now:
                for model in models:
                    model.settle(settlement[:2],settlement[3:],settlement[2])
                settlement=next(resolutions,None)
            for model in models:
                model.observe((a,b),quotes,now,reviews)
        # Missing counterparty snapshots cannot create a signal. They may fill one leg.
        end=max(b["received"] for _,b in rows)
        for model in models:
            for game,p in list(model.pending.items()):
                model.fill(game,[books.get((v,k)) for v,k in zip(("PM","K"),p["pair"])],end)
            model.expire(end)
    while settlement:
        for model in models:
            model.settle(settlement[:2],settlement[3:],settlement[2])
        settlement=next(resolutions,None)

def export(db,args):
    root=Path(args.out)
    root.mkdir(exist_ok=True,parents=True)
    reviews=json.loads(Path(args.reviews).read_text(encoding="utf-8")) if args.reviews else []
    models=[Paper(cap,lat,fee,args.quantity) for cap,lat,fee in (
        product([args.capital,number(args.capital)*2],[args.latency,args.latency+1000],["1","1.5"])
        if args.grid else [(args.capital,args.latency,"1")])]
    db.execute("BEGIN")  # All exports and scenarios use exactly one SQLite read snapshot.
    replay(db,models,reviews)
    def instruments():
        for ref,data in db.execute("SELECT key,definition FROM instruments ORDER BY key"):
            yield dict(ref=ref,**json.loads(data))
    export_csv(root/"instruments.csv","ref venue market event game yes no start status terms rule_hash rate volume raw".split(),instruments())
    select="SELECT id,cycle,ref,body FROM books ORDER BY id"
    def snapshots():
        for i,cycle,ref,raw in db.execute(select):
            yield dict(id=i,cycle=cycle,ref=ref,**json.loads(raw))
    export_csv(root/"books.csv","id cycle ref sent received exchange age valid status volume quote_check raw".split(),snapshots())
    def depth():
        for b in snapshots():
            for side in ("yes","no"):
                for price,qty in b[side]:
                    yield dict(book_id=b["id"],side=side,price=price,qty=qty)
    export_csv(root/"depth.csv","book_id side price qty".split(),depth())
    def decisions():
        from paper import match
        for cycle,rows in tape(db):
            found=set()
            for a,b in pairs([m for m,_ in rows]):
                now=max(q["received"] for _,q in rows)
                reason,_=match(a,b,reviews,now)
                found.update([a["market"],b["market"]])
                yield dict(cycle=cycle,pm=a["market"],kalshi=b["market"],reason=reason)
            for m,_ in rows:
                if m["market"] not in found:
                    yield dict(cycle=cycle,reason="no unique same-team same-start fixture",
                               **{"pm" if m["venue"]=="PM" else "kalshi":m["market"]})
    export_csv(root/"matches.csv",["cycle","pm","kalshi","reason"],decisions())
    base=models[0]
    export_csv(root/"signals.csv",SIGNAL,base.signals)
    export_csv(root/"executions.csv",FILLS,base.executions)
    metrics=[m.metrics() for m in models]
    export_csv(root/"metrics.csv",list(metrics[0]),metrics)
    export_csv(root/"issues.csv",["ms","stage","detail"],(dict(zip(("ms","stage","detail"),r)) for r in db.execute("SELECT * FROM issues")))
    db.rollback()
    print(packed(metrics[0]))

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",default="nba.sqlite")
    sub=cli.add_subparsers(dest="cmd",required=True)
    c=sub.add_parser("collect")
    c.add_argument("--interval",type=float,default=1)
    c.add_argument("--cycles",type=int,default=0)
    c.add_argument("--games",type=int,default=2)
    c.add_argument("--hours",type=int,default=48)
    c.add_argument("--require-both",action="store_true")
    c.add_argument("--verify",action="store_true",help="cross-check first sweep against independent public quote endpoints")
    a=sub.add_parser("analyze")
    a.add_argument("--out",default="exports")
    a.add_argument("--reviews")
    a.add_argument("--capital",default="100")
    a.add_argument("--latency",type=int,default=500)
    a.add_argument("--quantity",type=int,default=10)
    a.add_argument("--grid",action="store_true")
    sub.add_parser("status")
    s=sub.add_parser("settle",help="Record verified final YES values for a paper position")
    for key in ["pm","kalshi","pm_yes","k_yes","evidence"]:
        s.add_argument(key)
    args=cli.parse_args()
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s",level=logging.INFO)
    with closing(connect(args.db)) as db:
        if args.cmd=="collect":
            if args.interval<0 or args.cycles<0 or min(args.games,args.hours)<1:
                cli.error("invalid collection limits")
            collect(db,args)
        elif args.cmd=="analyze":
            export(db,args)
        elif args.cmd=="settle":
            if not args.evidence.strip() or any(not 0<=number(x)<=1 for x in [args.pm_yes,args.k_yes]):
                cli.error("supply both final YES payouts in [0,1] and evidence")
            starts=[row[0] for row in db.execute("SELECT json_extract(definition,'$.start') FROM instruments WHERE market IN (?,?) GROUP BY venue",(args.pm,args.kalshi))]
            if len(starts)!=2 or clock()<=max(starts):
                cli.error("both contracts must be recorded and past scheduled start")
            with db:
                db.execute("INSERT INTO resolutions VALUES(?,?,?,?,?,?)",(args.pm,args.kalshi,clock(),args.pm_yes,args.k_yes,args.evidence))
        else:
            for row in db.execute("""SELECT venue, COUNT(*), MAX(received) FROM books
                 JOIN instruments ON ref=key GROUP BY venue"""):
                print(row[0],row[1],"snapshots; last receipt age in seconds",round((clock()-row[2])/1000,1))
            print("Recorded collection errors:",db.execute("SELECT COUNT(*) FROM issues").fetchone()[0])

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Collection stopped.")
